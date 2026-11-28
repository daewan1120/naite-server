# muul_server/errors.py
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


# 오류 응답: {"error": {"code": ..., "message": ...}}
class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status = status
        self.code = code
        self.message = message


def not_found(what: str = "찾을 수 없어요") -> ApiError:
    return ApiError(404, "not_found", what)


def bad_request(message: str) -> ApiError:
    return ApiError(400, "bad_request", message)


def install(app: FastAPI) -> None:
    # ApiError → JSON
    @app.exception_handler(ApiError)
    async def _api_error(_: Request, e: ApiError):
        return JSONResponse(
            status_code=e.status,
            content={"error": {"code": e.code, "message": e.message}},
        )

    # 요청 검증 실패 → 첫 번째 오류만
    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, e: RequestValidationError):
        first = e.errors()[0] if e.errors() else {}
        loc = ".".join(str(x) for x in first.get("loc", []) if x != "body")
        msg = first.get("msg", "잘못된 값")

        return JSONResponse(
            status_code=422,
            content={"error": {"code": "invalid", "message": f"{loc}: {msg}"}},
        )
