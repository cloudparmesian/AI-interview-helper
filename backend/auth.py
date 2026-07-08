import hashlib
import secrets
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from db import db_session, row_to_dict, utc_now

router = APIRouter(prefix="/auth", tags=["Auth"])


class UserRegister(BaseModel):
    username: str = Field(..., min_length=2)
    password: str = Field(..., min_length=6)
    email: str | None = None


class UserLogin(BaseModel):
    username: str
    password: str


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000)
    return f"{salt}${digest.hex()}"


def verify_password(password: str, password_hash: str) -> bool:
    try:
        salt, digest = password_hash.split("$", 1)
    except ValueError:
        return False
    expected = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000)
    return secrets.compare_digest(expected.hex(), digest)


def get_session_user(request: Request) -> dict[str, Any] | None:
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    with db_session() as conn:
        row = conn.execute("SELECT id, username, email FROM users WHERE id = ?", (user_id,)).fetchone()
    return row_to_dict(row)


def require_user(request: Request) -> dict[str, Any]:
    user = get_session_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="请先登录")
    return user


@router.post("/register")
def register(user: UserRegister, request: Request):
    password_hash = hash_password(user.password)
    try:
        with db_session() as conn:
            cursor = conn.execute(
                """
                INSERT INTO users (username, email, password_hash, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (user.username.strip(), (user.email or "").strip() or None, password_hash, utc_now()),
            )
            user_id = cursor.lastrowid
    except Exception:
        return {"success": False, "message": "用户名已存在", "error": "用户名已存在"}

    request.session["user_id"] = user_id
    request.session["username"] = user.username.strip()
    return {"success": True, "message": "注册成功", "user_id": user_id, "username": user.username.strip()}


@router.post("/login")
def login(user: UserLogin, request: Request):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (user.username.strip(),)).fetchone()

    if not row or not verify_password(user.password, row["password_hash"]):
        return {"success": False, "message": "用户名或密码错误", "error": "用户名或密码错误"}

    request.session["user_id"] = row["id"]
    request.session["username"] = row["username"]
    return {
        "success": True,
        "user_id": row["id"],
        "username": row["username"],
    }


@router.post("/logout")
def logout(request: Request):
    request.session.clear()
    return {"success": True}


@router.get("/me")
def get_current_user(request: Request):
    user = get_session_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="未登录")
    return user
