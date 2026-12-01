# tests/conftest.py
import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# main 불러올 때 만드는 기본 앱이 실제 data/muul.db 안 건드리게
os.environ.setdefault("MUUL_DB_PATH", str(Path(tempfile.gettempdir()) / "muul_import_test.db"))

from fastapi.testclient import TestClient  # noqa: E402

from muul_server.config import Settings  # noqa: E402
from muul_server.main import create_app  # noqa: E402


# 테스트마다 새 DB
@pytest.fixture
def settings(tmp_path):
    s = Settings()
    s.db_path = str(tmp_path / "test.db")
    s.min_people = 2
    s.water_daily_limit = 3
    return s


@pytest.fixture
def client(settings):
    return TestClient(create_app(settings))


# 기기 등록 → 인증 헤더
def new_device(client) -> dict:
    r = client.post("/v1/devices")
    assert r.status_code == 201
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture
def auth(client):
    return new_device(client)
