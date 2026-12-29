import asyncio
import json
import math
import re
import time
from collections import Counter
from urllib.parse import urlparse
import httpx
from defusedxml import ElementTree as ET
from fastapi import HTTPException
from .config import settings


def _gh_headers() -> dict:
    if not settings.github_token:
        raise HTTPException(status_code=400, detail="GITHUB_TOKEN is not configured in .env")
    return {
        "Authorization": f"Bearer {settings.github_token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def _infer_severity(labels: list[str]) -> str:
    low = {l.lower() for l in labels}
    if low & {"sev:0", "sev0", "p0", "critical", "blocker"}:
        return "critical"
    if low & {"sev:1", "sev1", "p1", "high", "urgent"}:
        return "high"
    if low & {"sev:3", "sev3", "p3", "low", "minor"}:
        return "low"
    return "medium"


async def add_issue_to_github_project(client: httpx.AsyncClient, project_node_id: str, issue_node_id: str) -> None:
    if not project_node_id or not issue_node_id:
        return
    query = """
    mutation($projectId: ID!, $contentId: ID!) {
      addProjectV2ItemById(input: {projectId: $projectId, contentId: $contentId}) {
        item { id }
      }
    }
    """
    await client.post(
        "https://api.github.com/graphql",
        headers=_gh_headers(),
        json={"query": query, "variables": {"projectId": project_node_id, "contentId": issue_node_id}},
    )


async def fetch_project_v2_statuses(client: httpx.AsyncClient, project_node_id: str) -> dict[int, str]:
    if not project_node_id:
        return {}
    query = """
    query($id: ID!) {
      node(id: $id) {
        ... on ProjectV2 {
          items(first: 100) {
            nodes {
              fieldValueByName(name: "Status") {
                ... on ProjectV2ItemFieldSingleSelectValue { name }
              }
              content { ... on Issue { number } }
            }
          }
        }
      }
    }
    """
    resp = await client.post(
        "https://api.github.com/graphql",
        headers=_gh_headers(),
        json={"query": query, "variables": {"id": project_node_id}},
    )
    if resp.status_code != 200:
        return {}
    statuses: dict[int, str] = {}
    nodes = (((resp.json().get("data") or {}).get("node") or {}).get("items") or {}).get("nodes") or []
    for n in nodes:
        num = (n.get("content") or {}).get("number")
        st = (n.get("fieldValueByName") or {}).get("name")
        if num and st:
            statuses[int(num)] = st
    return statuses


async def create_github_issue(repo: str, title: str, body: str, labels: list[str], project_node_id: str = "") -> dict:
    if not repo or "/" not in repo:
        raise HTTPException(status_code=400, detail="Set GitHub repo (owner/repo) on this project first")
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post(
            f"https://api.github.com/repos/{repo}/issues",
            headers=_gh_headers(),
            json={"title": title, "body": body, "labels": labels},
        )
        if resp.status_code >= 300:
            raise HTTPException(status_code=502, detail=f"GitHub API error {resp.status_code}: {resp.text[:300]}")
        data = resp.json()
        if project_node_id:
            await add_issue_to_github_project(client, project_node_id, data.get("node_id", ""))
        return data


async def sync_github_pst(repo: str, pst_label: str, project_node_id: str = "") -> list[dict]:
    if not repo or "/" not in repo:
        raise HTTPException(status_code=400, detail="Set GitHub repo (owner/repo) on this project first")
    params = {"state": "all", "per_page": 100}
    if pst_label:
        params["labels"] = pst_label
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.get(
            f"https://api.github.com/repos/{repo}/issues",
            headers=_gh_headers(),
            params=params,
        )
        if resp.status_code >= 300:
            raise HTTPException(status_code=502, detail=f"GitHub API error {resp.status_code}: {resp.text[:300]}")
        project_statuses = await fetch_project_v2_statuses(client, project_node_id)

    issues = []
    for item in resp.json():
        if "pull_request" in item:
            continue
        labels = [l["name"] for l in item.get("labels", [])]
        num = item["number"]
        issues.append({
            "issue_number": num,
            "title": item["title"],
            "body": item.get("body") or "",
            "state": item["state"],
            "severity": _infer_severity(labels),
            "labels": labels,
            "assignee": (item.get("assignee") or {}).get("login") or "",
            "project_status": project_statuses.get(num, ""),
            "html_url": item["html_url"],
        })
    return issues


async def generate_ai_test_cases(requirements_text: str, count: int) -> list[dict]:
    if not settings.ai_api_key:
        raise HTTPException(status_code=400, detail="AI_API_KEY is not configured in .env")
    system_prompt = (
        "You are a senior QA engineer. Given a BRD or user stories, output ONLY a JSON array "
        f"of {count} high-value test cases (positive, negative, and edge cases). "
        "Each object must have keys: title, description, preconditions, steps, expected_result, "
        "priority (critical|high|medium|low). Do not wrap in commentary."
    )
    url = settings.ai_api_base_url.rstrip("/") + "/chat/completions"
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(
            url,
            headers={"Authorization": f"Bearer {settings.ai_api_key}", "Content-Type": "application/json"},
            json={
                "model": settings.ai_model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": requirements_text},
                ],
                "temperature": 0.2,
            },
        )
    if resp.status_code >= 300:
        raise HTTPException(status_code=502, detail=f"AI API error {resp.status_code}: {resp.text[:300]}")
    content = resp.json()["choices"][0]["message"]["content"].strip()
    content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content, flags=re.DOTALL)
    try:
        drafts = json.loads(content)
        if not isinstance(drafts, list):
            raise ValueError("Expected JSON array")
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to parse AI JSON output: {exc}")
    normalized = []
    for d in drafts:
        prio = str(d.get("priority", "medium")).lower()
        normalized.append({
            "title": str(d.get("title", "Untitled test case"))[:200],
            "description": str(d.get("description", "")),
            "preconditions": str(d.get("preconditions", "")),
            "steps": str(d.get("steps", "")),
            "expected_result": str(d.get("expected_result", "")),
            "priority": prio if prio in {"critical", "high", "medium", "low"} else "medium",
        })
    return normalized


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f, c = math.floor(k), math.ceil(k)
    if f == c:
        return sorted_vals[int(k)]
    return sorted_vals[f] * (c - k) + sorted_vals[c] * (k - f)


async def run_load_test(
    target_url: str,
    http_method: str,
    virtual_users: int,
    duration_seconds: int,
    headers: dict | None,
    body: dict | None,
    max_error_rate_pct: float,
    max_p95_ms: float,
) -> dict:
    parsed = urlparse(target_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise HTTPException(status_code=400, detail="Target URL must be a valid http:// or https:// URL")

    latencies: list[float] = []
    codes: Counter = Counter()
    success_count = 0
    failure_count = 0
    limits = httpx.Limits(max_connections=virtual_users, max_keepalive_connections=virtual_users)
    started = time.perf_counter()
    deadline = started + duration_seconds

    async with httpx.AsyncClient(limits=limits, timeout=10.0) as client:
        async def worker():
            nonlocal success_count, failure_count
            while time.perf_counter() < deadline:
                t0 = time.perf_counter()
                try:
                    kwargs = {"headers": headers or {}}
                    if http_method.upper() in {"POST", "PUT", "PATCH"} and body is not None:
                        kwargs["json"] = body
                    resp = await client.request(http_method.upper(), target_url, **kwargs)
                    ms = (time.perf_counter() - t0) * 1000.0
                    latencies.append(ms)
                    codes[str(resp.status_code)] += 1
                    if 200 <= resp.status_code < 400:
                        success_count += 1
                    else:
                        failure_count += 1
                except Exception:
                    latencies.append((time.perf_counter() - t0) * 1000.0)
                    codes["ERR"] += 1
                    failure_count += 1

        await asyncio.gather(*(worker() for _ in range(virtual_users)))

    elapsed = max(time.perf_counter() - started, 0.001)
    total = success_count + failure_count
    latencies.sort()
    err_rate = round((failure_count / total) * 100.0, 2) if total else 100.0
    p95 = round(_percentile(latencies, 95), 2)
    passed = total > 0 and err_rate <= max_error_rate_pct and p95 <= max_p95_ms
    return {
        "total_requests": total,
        "success_count": success_count,
        "failure_count": failure_count,
        "rps": round(total / elapsed, 2),
        "error_rate_pct": err_rate,
        "min_ms": round(latencies[0], 2) if latencies else 0.0,
        "avg_ms": round(sum(latencies) / total, 2) if total else 0.0,
        "p50_ms": round(_percentile(latencies, 50), 2),
        "p95_ms": p95,
        "p99_ms": round(_percentile(latencies, 99), 2),
        "max_ms": round(latencies[-1], 2) if latencies else 0.0,
        "status_codes": dict(codes),
        "passed": passed,
    }


def _parse_junit_xml(raw: bytes) -> list[dict]:
    root = ET.fromstring(raw)
    items = []
    for tc in root.iter("testcase"):
        suite_name = tc.attrib.get("classname", "")
        name = tc.attrib.get("name", "unnamed")
        dur_ms = int(float(tc.attrib.get("time", 0) or 0) * 1000)
        fail = tc.find("failure")
        err = tc.find("error")
        skip = tc.find("skipped")
        if fail is not None or err is not None:
            node = fail if fail is not None else err
            msg = (node.attrib.get("message", "") + " " + (node.text or "")).strip()[:1000]
            status = "failed"
        elif skip is not None:
            msg, status = "", "skipped"
        else:
            msg, status = "", "passed"
        items.append({"suite_name": suite_name, "test_name": name, "status": status, "duration_ms": dur_ms, "error_message": msg})
    return items


def _parse_playwright_json(data: dict) -> list[dict]:
    items = []
    def walk(suite: dict, prefix: str = ""):
        title = f"{prefix}{suite.get('title', '')}".strip()
        for spec in suite.get("specs", []):
            for t in spec.get("tests", []):
                results = t.get("results", [])
                last = results[-1] if results else {}
                raw_st = (last.get("status") or t.get("status") or "skipped").lower()
                st = "passed" if raw_st in {"passed", "expected"} else ("skipped" if raw_st == "skipped" else "failed")
                err = ((last.get("error") or {}).get("message") or "")[:1000]
                items.append({
                    "suite_name": title,
                    "test_name": spec.get("title", "unnamed"),
                    "status": st,
                    "duration_ms": int(last.get("duration") or 0),
                    "error_message": err,
                })
        for child in suite.get("suites", []):
            walk(child, f"{title} / " if title else "")
    for s in data.get("suites", []):
        walk(s)
    return items


def _parse_cypress_or_selenium_json(data: dict | list) -> list[dict]:
    items = []
    if isinstance(data, dict) and "results" in data and isinstance(data["results"], list) and data["results"] and "suites" in data["results"][0]:
        # Mochawesome / Cypress JSON
        def walk_cy(suites: list[dict]):
            for s in suites:
                sname = s.get("title", "")
                for t in s.get("tests", []):
                    st = "passed" if t.get("pass") else ("skipped" if t.get("skipped") or t.get("pending") else "failed")
                    err = ((t.get("err") or {}).get("message") or "")[:1000]
                    items.append({"suite_name": sname, "test_name": t.get("title", "unnamed"), "status": st, "duration_ms": int(t.get("duration") or 0), "error_message": err})
                walk_cy(s.get("suites", []))
        for r in data["results"]:
            walk_cy(r.get("suites", []))
        return items
    # Generic flat JSON list (Selenium/custom exporters)
    records = data if isinstance(data, list) else (data.get("tests") or data.get("results") or [])
    for r in records:
        raw_st = str(r.get("status", "skipped")).lower()
        st = "passed" if raw_st in {"pass", "passed", "ok"} else ("skipped" if raw_st in {"skip", "skipped"} else "failed")
        items.append({
            "suite_name": str(r.get("suite_name") or r.get("suite") or ""),
            "test_name": str(r.get("test_name") or r.get("name") or "unnamed"),
            "status": st,
            "duration_ms": int(r.get("duration_ms") or float(r.get("duration") or 0) * 1000),
            "error_message": str(r.get("error_message") or r.get("error") or "")[:1000],
        })
    return items


def parse_automation_report(framework: str, raw: bytes) -> list[dict]:
    stripped = raw.lstrip()
    try:
        if stripped.startswith(b"<"):
            return _parse_junit_xml(raw)
        data = json.loads(raw.decode("utf-8"))
        if framework == "playwright" and isinstance(data, dict) and "suites" in data:
            return _parse_playwright_json(data)
        return _parse_cypress_or_selenium_json(data)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not parse {framework} report: {exc}")


def compute_release_readiness(cur, project_id: int) -> dict:
    blockers: list[str] = []
    warnings: list[str] = []
    signals: dict = {}

    # 1. Manual test suites (latest run per suite_type) — weight 25
    suite_stats = {}
    manual_score = 0.0
    weights = {"smoke": 10.0, "sanity": 7.0, "regression": 8.0}
    for stype, w in weights.items():
        cur.execute(
            """
            SELECT tr.id, tr.name,
                   COUNT(res.id) AS total,
                   COUNT(*) FILTER (WHERE res.status = 'pass') AS passed,
                   COUNT(*) FILTER (WHERE res.status = 'fail') AS failed,
                   COUNT(*) FILTER (WHERE res.status = 'pending') AS pending
            FROM test_runs tr
            JOIN test_suites ts ON ts.id = tr.suite_id
            LEFT JOIN test_results res ON res.run_id = tr.id
            WHERE tr.project_id = %s AND ts.suite_type = %s
            GROUP BY tr.id, tr.name
            ORDER BY tr.started_at DESC
            LIMIT 1
            """,
            (project_id, stype),
        )
        row = cur.fetchone()
        if not row or row["total"] == 0:
            suite_stats[stype] = {"status": "missing", "pass_rate": 0.0, "failed": 0, "total": 0}
            if stype == "smoke":
                blockers.append("No smoke test run recorded.")
            else:
                warnings.append(f"No {stype} test run recorded yet.")
        else:
            rate = round((row["passed"] / row["total"]) * 100.0, 1)
            suite_stats[stype] = {"status": "ok" if row["failed"] == 0 else "failed", "pass_rate": rate, "failed": row["failed"], "pending": row["pending"], "total": row["total"], "run_name": row["name"]}
            manual_score += w * (rate / 100.0)
            if stype == "smoke" and row["failed"] > 0:
                blockers.append(f"Smoke run '{row['name']}' has {row['failed']} failed test(s).")
            elif row["failed"] > 0:
                warnings.append(f"{stype.title()} run '{row['name']}' has {row['failed']} failed test(s).")
            if row["pending"] > 0:
                warnings.append(f"{stype.title()} run '{row['name']}' has {row['pending']} pending test(s).")
    signals["manual_tests"] = suite_stats

    # 2. Load testing — weight 20
    cur.execute("SELECT * FROM load_tests WHERE project_id = %s ORDER BY created_at DESC LIMIT 1", (project_id,))
    lt = cur.fetchone()
    if not lt:
        lt_score = 0.0
        warnings.append("No load test executed yet.")
        signals["load_test"] = {"status": "missing"}
    else:
        lt_score = 20.0 if lt["passed"] else 0.0
        signals["load_test"] = {
            "status": "pass" if lt["passed"] else "fail",
            "virtual_users": lt["virtual_users"],
            "p95_ms": float(lt["p95_ms"]),
            "error_rate_pct": float(lt["error_rate_pct"]),
            "rps": float(lt["rps"]),
        }
        if not lt["passed"]:
            blockers.append(f"Latest load test FAILED ({lt['virtual_users']} VUs, p95={lt['p95_ms']}ms, err={lt['error_rate_pct']}%).")
    # 3. Open PST (Production Support Tickets) — weight 15
    cur.execute(
        """
        SELECT
            COUNT(*) FILTER (WHERE state = 'open') AS open_total,
            COUNT(*) FILTER (WHERE state = 'open' AND severity = 'critical') AS open_critical,
            COUNT(*) FILTER (WHERE state = 'open' AND severity = 'high') AS open_high
        FROM github_issues
        WHERE project_id = %s AND issue_type = 'pst'
        """,
        (project_id,),
    )
    pst = cur.fetchone()
    pst_score = max(0.0, 15.0 - pst["open_critical"] * 15.0 - pst["open_high"] * 5.0 - (pst["open_total"] - pst["open_critical"] - pst["open_high"]) * 1.5)
    signals["pst"] = dict(pst)
    if pst["open_critical"] > 0:
        blockers.append(f"{pst['open_critical']} open critical production ticket(s) (PST).")
    elif pst["open_high"] > 0:
        warnings.append(f"{pst['open_high']} open high-severity production ticket(s) (PST).")

    # 4. Automation (latest run per framework) — weight 20
    cur.execute(
        """
        SELECT DISTINCT ON (framework) framework, run_name, total_tests, passed_tests, failed_tests, pass_rate_pct
        FROM automation_runs
        WHERE project_id = %s
        ORDER BY framework, imported_at DESC
        """,
        (project_id,),
    )
    auto_rows = cur.fetchall()
    if not auto_rows:
        auto_score = 0.0
        warnings.append("No automation results ingested (Playwright/Selenium/Cypress/JUnit).")
        signals["automation"] = {"status": "missing", "frameworks": []}
    else:
        avg_rate = sum(float(r["pass_rate_pct"]) for r in auto_rows) / len(auto_rows)
        auto_score = 20.0 * (avg_rate / 100.0)
        signals["automation"] = {
            "status": "pass" if avg_rate >= settings.auto_min_pass_rate else "fail",
            "avg_pass_rate": round(avg_rate, 1),
            "frameworks": [dict(r, pass_rate_pct=float(r["pass_rate_pct"])) for r in auto_rows],
        }
        if avg_rate < settings.auto_min_pass_rate:
            blockers.append(f"Automation avg pass rate is {avg_rate:.1f}% (minimum required: {settings.auto_min_pass_rate}%).")

    # 5. InfoSec (37 checks) — weight 20
    cur.execute(
        """
        SELECT
            COUNT(*) AS total,
            COUNT(*) FILTER (WHERE pic.status IN ('pass', 'na')) AS completed,
            COUNT(*) FILTER (WHERE pic.status = 'fail') AS failed,
            COUNT(*) FILTER (WHERE pic.status = 'pending') AS pending,
            COUNT(*) FILTER (WHERE pic.status = 'fail' AND t.severity IN ('critical', 'high')) AS sev_failed
        FROM project_infosec_checks pic
        JOIN infosec_check_templates t ON t.id = pic.template_id
        WHERE pic.project_id = %s
        """,
        (project_id,),
    )
    sec = cur.fetchone()
    total_sec = sec["total"] or 37
    comp_pct = round((sec["completed"] / total_sec) * 100.0, 1)
    sec_score = 20.0 * (comp_pct / 100.0) if sec["failed"] == 0 else max(0.0, 20.0 * (comp_pct / 100.0) - sec["failed"] * 4.0)
    signals["infosec"] = {
        "total": total_sec,
        "completed": sec["completed"],
        "failed": sec["failed"],
        "pending": sec["pending"],
        "completion_pct": comp_pct,
    }
    if sec["sev_failed"] > 0:
        blockers.append(f"{sec['sev_failed']} critical/high InfoSec check(s) marked FAIL.")
    elif sec["failed"] > 0:
        warnings.append(f"{sec['failed']} InfoSec check(s) marked FAIL.")
    if sec["pending"] > 0:
        warnings.append(f"{sec['pending']} of {total_sec} InfoSec check(s) still pending.")

    score = round(min(100.0, max(0.0, manual_score + lt_score + pst_score + auto_score + sec_score)), 1)
    if blockers:
        verdict = "NO-GO"
        summary = f"Release is NOT ready. Resolve {len(blockers)} blocker(s) before shipping."
    elif warnings or score < 90:
        verdict = "CONDITIONAL GO"
        summary = f"No hard blockers, but {len(warnings)} risk signal(s) need PM sign-off (score {score}/100)."
    else:
        verdict = "GO"
        summary = f"All quality, performance, PST, automation, and InfoSec gates are green ({score}/100)."

    return {"verdict": verdict, "score": score, "summary": summary, "blockers": blockers, "warnings": warnings, "signals": signals}