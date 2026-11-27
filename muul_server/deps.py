# muul_server/deps.py
import sqlite3
from typing import Iterator

from fastapi import Request

from .config import Settings


# 요청마다 DB 연결
def get_conn(request: Request) -> Iterator[sqlite3.Connection]:
    yield from request.app.state.db.session()


# 설정
def get_settings(request: Request) -> Settings:
    return request.app.state.settings
