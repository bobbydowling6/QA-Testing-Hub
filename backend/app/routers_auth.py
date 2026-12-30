from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from .db import get_db
from .security import (
    create_access_token,
    get_current_user,
    hash_password,
    invite_code_matches,
    require_admin,
    verify_password,
)

router = APIRouter(prefix="/api", tags=["auth"])


class LoginReq(BaseModel):
    email: str = Field(min_length=3, max_length=200)
    password: str = Field(min_length=1, max_length=72)


class RegisterReq(BaseModel):
    full_name: str = Field(min_length=1, max_length=200)
    email: str = Field(min_length=3, max_length=200)
    password: str = Field(min_length=8, max_length=72)
    role: str = "user"
    admin_invite_code: str = ""


def _user_by_email(cur, email: str):
    cur.execute(
        """
        SELECT u.id, u.email, u.full_name, u.password_hash, u.is_active, r.name AS role
        FROM users u
        JOIN roles r ON r.id = u.role_id
        WHERE lower(u.email) = lower(%s)
        """,
        (email.strip(),),
    )
    return cur.fetchone()


@router.post("/auth/login")
def login(req: LoginReq):
    with get_db() as conn, conn.cursor() as cur:
        user = _user_by_email(cur, req.email)
    if not user or not user["is_active"] or not verify_password(req.password, user["password_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    return {
        "access_token": create_access_token(user["id"], user["email"], user["role"]),
        "token_type": "bearer",
    }


@router.post("/auth/register", status_code=201)
def register(req: RegisterReq):
    role = req.role if req.role in ("admin", "user") else "user"
    email = req.email.strip().lower()
    with get_db() as conn, conn.cursor() as cur:
        if role == "admin":
            cur.execute(
                """
                SELECT COUNT(*) AS n
                FROM users u
                JOIN roles r ON r.id = u.role_id
                WHERE r.name = 'admin'
                """
            )
            if cur.fetchone()["n"] > 0 and not invite_code_matches(req.admin_invite_code):
                raise HTTPException(status_code=403, detail="Valid admin invite code required")
        if _user_by_email(cur, email):
            raise HTTPException(status_code=409, detail="An account with that email already exists")
        cur.execute("SELECT id FROM roles WHERE name = %s", (role,))
        role_row = cur.fetchone()
        if not role_row:
            raise HTTPException(status_code=500, detail="Role is not configured")
        cur.execute(
            """
            INSERT INTO users (email, full_name, password_hash, role_id)
            VALUES (%s, %s, %s, %s)
            RETURNING id
            """,
            (email, req.full_name.strip(), hash_password(req.password), role_row["id"]),
        )
        user_id = cur.fetchone()["id"]
    return {
        "access_token": create_access_token(user_id, email, role),
        "token_type": "bearer",
    }


@router.get("/auth/me")
def me(user: dict = Depends(get_current_user)):
    return user


@router.get("/admin/users")
def list_users(_: dict = Depends(require_admin)):
    with get_db() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT u.id, u.full_name, u.email, r.name AS role, u.created_at
            FROM users u
            JOIN roles r ON r.id = u.role_id
            ORDER BY u.id
            """
        )
        return cur.fetchall()


@router.get("/projects")
def list_projects(user: dict = Depends(get_current_user)):
    with get_db() as conn, conn.cursor() as cur:
        if user["role"] == "admin":
            cur.execute("SELECT id, name, description, owner_id, created_at FROM projects ORDER BY id")
        else:
            cur.execute(
                """
                SELECT id, name, description, owner_id, created_at
                FROM projects
                WHERE owner_id = %s
                ORDER BY id
                """,
                (user["id"],),
            )
        return cur.fetchall()
