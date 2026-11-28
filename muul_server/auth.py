# muul_server/auth.py
# 익명 기기 토큰 (서버는 토큰의 SHA-256만 저장)
import hashlib
import secrets
import sqlite3
import time
import uuid

from fastapi import Depends, Header

from .deps import get_conn
from .errors import ApiError


def now_ms() -> int:
    return int(time.time() * 1000)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def register(conn: sqlite3.Connection) -> tuple[str, str]:
    # 기기 id + 토큰 만들기
    device_id = str(uuid.uuid4())
    token = secrets.token_urlsafe(32)
    t = now_ms()

    # 해시만 저장
    conn.execute(
        "INSERT INTO devices (id, token_hash, created_at, last_seen_at) VALUES (?, ?, ?, ?)",
        (device_id, hash_token(token), t, t),
    )
    return device_id, token


def current_device(
    authorization: str | None = Header(default=None),
    conn: sqlite3.Connection = Depends(get_conn),
) -> str:
    # Bearer 헤더 확인
    if not authorization or not authorization.lower().startswith("bearer "):
        raise ApiError(401, "unauthorized", "Authorization: Bearer <token> 이 필요해요")

    # 토큰으로 기기 찾기
    token = authorization.split(" ", 1)[1].strip()
    row = conn.execute("SELECT id FROM devices WHERE token_hash = ?", (hash_token(token),)).fetchone()
    if row is None:
        raise ApiError(401, "unauthorized", "모르는 토큰이에요")

    # 마지막 접속 시간 갱신
    conn.execute("UPDATE devices SET last_seen_at = ? WHERE id = ?", (now_ms(), row["id"]))
    return row["id"]
