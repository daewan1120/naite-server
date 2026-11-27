# muul_server/db.py
import json
import sqlite3
from pathlib import Path
from typing import Iterator

from .config import Settings

SCHEMA = Path(__file__).with_name("schema.sql")
CUSTOM_ACTION_START = 10_000


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=10, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


# 시드 행동 넣기 (이미 있으면 내용만 갱신)
def seed_actions(conn: sqlite3.Connection, seed_path: str) -> None:
    # 시드 파일 읽기
    data = json.loads(Path(seed_path).read_text(encoding="utf-8"))
    rows = [
        (a["id"], a["text"], a["level"], a["minutes"], a["category"], ",".join(a["times"]), a["place"])
        for a in data["actions"]
    ]

    # upsert
    conn.executemany(
        """INSERT INTO actions (id, owner_device_id, text, level, minutes, category, times, place)
           VALUES (?, NULL, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(id) DO UPDATE SET text=excluded.text, level=excluded.level, minutes=excluded.minutes,
               category=excluded.category, times=excluded.times, place=excluded.place""",
        rows,
    )


# 요청마다 연결을 새로 연다 (동시 쓰기는 SQLite 파일 잠금이 정리)
class Database:
    def __init__(self, settings: Settings):
        self.settings = settings

        # data 폴더 만들기
        Path(settings.db_path).parent.mkdir(parents=True, exist_ok=True)

        # 스키마 + 시드
        conn = connect(settings.db_path)
        try:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.executescript(SCHEMA.read_text(encoding="utf-8"))
            seed_actions(conn, settings.seed_path)
            conn.commit()
        finally:
            conn.close()

    def session(self) -> Iterator[sqlite3.Connection]:
        conn = connect(self.settings.db_path)
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
