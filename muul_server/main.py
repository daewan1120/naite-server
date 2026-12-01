# muul_server/main.py
# 실행: python -m uvicorn muul_server.main:app --port 8080 (server 폴더에서)
from typing import Optional

from fastapi import FastAPI

from . import errors
from .config import Settings
from .db import Database
from .routers import devices, forest, llm, records


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    settings = settings or Settings()

    # 앱 만들기
    app = FastAPI(
        title="무울 목업 서버",
        version="0.1",
        description="설계: 설계/10_서버_DB설계.md. 기록 저장 API는 개발용이며 출시본에서는 쓰지 않는다.",
    )
    app.state.settings = settings
    app.state.db = Database(settings)
    errors.install(app)

    # 라우터 등록 (기록 API는 켰을 때만)
    app.include_router(devices.router)
    if settings.enable_records:
        app.include_router(records.router)
    app.include_router(llm.router)
    app.include_router(forest.router)

    # 상태 확인
    @app.get("/health", tags=["상태"])
    def health():
        return {"ok": True, "records": settings.enable_records}

    return app


app = create_app()
