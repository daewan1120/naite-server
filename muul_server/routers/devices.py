# muul_server/routers/devices.py
import sqlite3

from fastapi import APIRouter, Depends, Response

from ..auth import current_device, register
from ..deps import get_conn
from ..schemas import DeviceOut

router = APIRouter(prefix="/v1/devices", tags=["기기"])


@router.post("", response_model=DeviceOut, status_code=201, summary="익명 기기 등록 (인증 없음)")
def create_device(conn: sqlite3.Connection = Depends(get_conn)):
    device_id, token = register(conn)
    return DeviceOut(device_id=device_id, token=token)


@router.delete("/me", status_code=204, summary="이 기기의 모든 기록과 공유 데이터 삭제")
def delete_me(
    device: str = Depends(current_device),
    conn: sqlite3.Connection = Depends(get_conn),
):
    # 기기 삭제 (나머지는 ON DELETE CASCADE)
    conn.execute("DELETE FROM devices WHERE id = ?", (device,))
    return Response(status_code=204)
