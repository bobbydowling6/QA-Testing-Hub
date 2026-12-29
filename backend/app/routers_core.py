from typing import Literal
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from .db import get_db
from .infosec_seed import ensure_project_infosec_checks
from .security import assert_project_access, get_current_user
from .services import (
    compute_release_readiness,
    generate_ai_test_cases,
    parse_automation_report,
    run_load_test,
    sync_github_pst,
)

router = APIRouter(prefix="/api", tags=["features"])


class AIGenerateReq(BaseModel):
    requirements: str = Field(min_length=15, max_length=20000)
    count: int = Field(default=6, ge=1, le=20)


class LoadTestReq(BaseModel):
    target_url: str = Field(min_length=8, max_length=500)
    http_method: Literal["GET", "POST", "PUT", "DELETE", "HEAD"] = "GET"
    virtual_users: int = Field(ge=1, le=250)
    duration_seconds: int = Field(default=10, ge=1, le=120)
    headers: dict[str, str] = {}
    body: dict | None = None
    max_error_rate_pct: float = Field(default=1.0, ge=0.0, le=100.0)
    max_p95_ms: float = Field(default=1000.0, ge=1.0)


class InfoSecUpdateReq(BaseModel):
    status: Literal["pending", "pass", "fail", "na"]
    evidence: str = ""


@router.post("/projects/{project_id}/ai/generate")
async def ai_generate(project_id: int, req: AIGenerateReq, user: dict = Depends(get_current_user)):
    with get_db() as conn, conn.cursor() as cur:
        assert_project_access(cur, project_id, user)
    return {"drafts": await generate_ai_test_cases(req.requirements, req.count)}


@router.get("/projects/{project_id}/load-tests")
def list_load_tests(project_id: int, user: dict = Depends(get_current_user)):
    with get_db() as conn, conn.cursor() as cur:
        assert_project_access(cur, project_id, user)
        cur.execute("SELECT * FROM load_tests WHERE project_id=%s ORDER BY created_at DESC LIMIT 30", (project_id,))
        return cur.fetchall()


@router.post("/projects/{project_id}/load-tests", status_code=201)
async def execute_load_test(project_id: int, req: LoadTestReq, user: dict = Depends(get_current_user)):
    with get_db() as conn, conn.cursor() as cur:
        assert_project_access(cur, project_id, user)
    metrics = await run_load_test(
        req.target_url, req.http_method, req.virtual_users, req.duration_seconds,
        req.headers, req.body, req.max_error_rate_pct, req.max_p95_ms,
    )
    import json
    with get_db() as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO load_tests (
                project_id, target_url, http_method, virtual_users, duration_seconds,
                max_error_rate_pct, max_p95_ms, total_requests, success_count, failure_count,
                rps, error_rate_pct, min_ms, avg_ms, p50_ms, p95_ms, p99_ms, max_ms,
                status_codes, passed, created_by
            ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s)
            RETURNING *
            """,
            (
                project_id, req.target_url, req.http_method, req.virtual_users, req.duration_seconds,
                req.max_error_rate_pct, req.max_p95_ms, metrics["total_requests"], metrics["success_count"],
                metrics["failure_count"], metrics["rps"], metrics["error_rate_pct"], metrics["min_ms"],
                metrics["avg_ms"], metrics["p50_ms"], metrics["p95_ms"], metrics["p99_ms"], metrics["max_ms"],
                json.dumps(metrics["status_codes"]), metrics["passed"], user["id"],
            ),
        )
        return cur.fetchone()


@router.get("/projects/{project_id}/pst")
def list_pst(project_id: int, user: dict = Depends(get_current_user)):
    with get_db() as conn, conn.cursor() as cur:
        assert_project_access(cur, project_id, user)
        cur.execute(
            "SELECT * FROM github_issues WHERE project_id=%s AND issue_type='pst' ORDER BY state DESC, synced_at DESC",
            (project_id,),
        )
        return cur.fetchall()


@router.post("/projects/{project_id}/pst/sync")
async def sync_pst(project_id: int, user: dict = Depends(get_current_user)):
    with get_db() as conn, conn.cursor() as cur:
        project = assert_project_access(cur, project_id, user)
    issues = await sync_github_pst(project["github_repo"], project["pst_label"], project["github_project_node_id"])
    with get_db() as conn, conn.cursor() as cur:
        for i in issues:
            cur.execute(
                """
                INSERT INTO github_issues (
                    project_id, issue_number, title, body, state, issue_type, severity,
                    labels, assignee, project_status, html_url, synced_at
                ) VALUES (%s,%s,%s,%s,%s,'pst',%s,%s,%s,%s,%s,NOW())
                ON CONFLICT (project_id, issue_number) DO UPDATE SET
                    title=EXCLUDED.title, body=EXCLUDED.body, state=EXCLUDED.state,
                    issue_type='pst', severity=EXCLUDED.severity, labels=EXCLUDED.labels,
                    assignee=EXCLUDED.assignee, project_status=EXCLUDED.project_status,
                    html_url=EXCLUDED.html_url, synced_at=NOW()
                """,
                (
                    project_id, i["issue_number"], i["title"], i["body"], i["state"],
                    i["severity"], i["labels"], i["assignee"], i["project_status"], i["html_url"],
                ),
            )
    return {"synced_count": len(issues)}


@router.get("/projects/{project_id}/automation")
def list_automation(project_id: int, user: dict = Depends(get_current_user)):
    with get_db() as conn, conn.cursor() as cur:
        assert_project_access(cur, project_id, user)
        cur.execute("SELECT * FROM automation_runs WHERE project_id=%s ORDER BY imported_at DESC LIMIT 50", (project_id,))
        return cur.fetchall()


@router.post("/projects/{project_id}/automation/ingest", status_code=201)
async def ingest_automation(
    project_id: int,
    framework: Literal["playwright", "selenium", "cypress", "junit"] = Form(...),
    run_name: str = Form(...),
    file: UploadFile = File(...),
    user: dict = Depends(get_current_user),
):
    with get_db() as conn, conn.cursor() as cur:
        assert_project_access(cur, project_id, user)
    raw = await file.read()
    if len(raw) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Report file exceeds 10 MB limit")
    items = parse_automation_report(framework, raw)
    total = len(items)
    passed = sum(1 for x in items if x["status"] == "passed")
    failed = sum(1 for x in items if x["status"] == "failed")
    skipped = sum(1 for x in items if x["status"] == "skipped")
    dur = sum(x["duration_ms"] for x in items)
    rate = round((passed / total) * 100.0, 2) if total else 0.0
    with get_db() as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO automation_runs
                (project_id, framework, run_name, total_tests, passed_tests, failed_tests, skipped_tests, duration_ms, pass_rate_pct, imported_by)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *
            """,
            (project_id, framework, run_name.strip(), total, passed, failed, skipped, dur, rate, user["id"]),
        )
        run = cur.fetchone()
        for it in items:
            cur.execute(
                """
                INSERT INTO automation_results (automation_run_id, suite_name, test_name, status, duration_ms, error_message)
                VALUES (%s,%s,%s,%s,%s,%s)
                """,
                (run["id"], it["suite_name"], it["test_name"], it["status"], it["duration_ms"], it["error_message"]),
            )
        return run


@router.get("/automation/{automation_run_id}/results")
def list_automation_results(automation_run_id: int, user: dict = Depends(get_current_user)):
    with get_db() as conn, conn.cursor() as cur:
        cur.execute("SELECT project_id FROM automation_runs WHERE id=%s", (automation_run_id,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Automation run not found")
        assert_project_access(cur, row["project_id"], user)
        cur.execute("SELECT * FROM automation_results WHERE automation_run_id=%s ORDER BY status, id", (automation_run_id,))
        return cur.fetchall()


@router.get("/projects/{project_id}/infosec")
def list_infosec(project_id: int, user: dict = Depends(get_current_user)):
    with get_db() as conn, conn.cursor() as cur:
        assert_project_access(cur, project_id, user)
        ensure_project_infosec_checks(cur, project_id)
        cur.execute(
            """
            SELECT pic.id, t.code, t.category, t.title, t.description, t.severity,
                   pic.status, pic.evidence, pic.updated_at
            FROM project_infosec_checks pic
            JOIN infosec_check_templates t ON t.id = pic.template_id
            WHERE pic.project_id = %s
            ORDER BY t.code
            """,
            (project_id,),
        )
        return cur.fetchall()


@router.put("/projects/{project_id}/infosec/{check_id}")
def update_infosec(project_id: int, check_id: int, req: InfoSecUpdateReq, user: dict = Depends(get_current_user)):
    with get_db() as conn, conn.cursor() as cur:
        assert_project_access(cur, project_id, user)
        cur.execute(
            """
            UPDATE project_infosec_checks
            SET status=%s, evidence=%s, updated_by=%s, updated_at=NOW()
            WHERE id=%s AND project_id=%s RETURNING *
            """,
            (req.status, req.evidence, user["id"], check_id, project_id),
        )
        updated = cur.fetchone()
        if not updated:
            raise HTTPException(status_code=404, detail="InfoSec check not found")
        return updated


@router.get("/projects/{project_id}/readiness")
def get_readiness(project_id: int, user: dict = Depends(get_current_user)):
    with get_db() as conn, conn.cursor() as cur:
        assert_project_access(cur, project_id, user)
        ensure_project_infosec_checks(cur, project_id)
        return compute_release_readiness(cur, project_id)