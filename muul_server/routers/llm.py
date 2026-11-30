# muul_server/routers/llm.py
# LLM 중계 (목업). 글 저장 안 함, 로그에 본문 안 남김
from typing import Optional

from fastapi import APIRouter, Depends, Header

from .. import analyzer
from ..auth import current_device
from ..schemas import AnalyzeIn, AnalyzeOut

router = APIRouter(prefix="/v1/llm", tags=["LLM 중계 (목업)"])


@router.post(
    "/analyze",
    response_model=AnalyzeOut,
    summary="글 감정·위기 분석. 개발용 헤더 X-Mock-Crisis: 1 이면 crisis=true",
)
def analyze(
    body: AnalyzeIn,
    _device: str = Depends(current_device),
    x_mock_crisis: Optional[str] = Header(default=None),
):
    # 감정 분석
    result = analyzer.analyze(body.text, force_crisis=x_mock_crisis in ("1", "true"))

    return AnalyzeOut(**result, source="mock")
