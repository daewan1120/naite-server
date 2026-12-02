# muul_server/config.py
import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # naite-server/
REPO = ROOT.parent  # naite/


def _flag(name: str, default: bool) -> bool:
    # 환경변수 없으면 기본값
    v = os.environ.get(name)
    if v is None:
        return default

    return v.strip().lower() in ("1", "true", "yes", "on")


# 환경변수로 바꾸는 설정
@dataclass
class Settings:
    # DB 파일
    db_path: str = field(default_factory=lambda: os.environ.get(
        "MUUL_DB_PATH",
        str(ROOT / "data" / "muul.db"),
    ))

    # 행동 시드 파일 (앱 assets 것 그대로)
    seed_path: str = field(default_factory=lambda: os.environ.get(
        "MUUL_SEED_PATH",
        str(REPO / "naite-app" / "app" / "src" / "main" / "assets" / "actions_seed.json"),
    ))

    # 기록 저장 API (목업 전용, 출시본에서는 끔)
    enable_records: bool = field(default_factory=lambda: _flag("MUUL_ENABLE_RECORDS", True))

    # 함께 숲 "도움이 됐던 한 걸음" 최소 사람 수
    min_people: int = field(default_factory=lambda: int(os.environ.get("MUUL_MIN_PEOPLE", "20")))

    # 물 주기 하루 최대
    water_daily_limit: int = field(default_factory=lambda: int(os.environ.get("MUUL_WATER_DAILY_LIMIT", "20")))
