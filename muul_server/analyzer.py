# muul_server/analyzer.py
# LLM 중계 목업 (글 내용 안 보고 글마다 정해진 감정 이름)
# 나중에 실제 LLM으로 교체. 위기 감지는 개발 중 X-Mock-Crisis 헤더로 켠다
import hashlib

NAMES = ["지침", "외로움", "답답함", "불안", "안도", "고마움", "허전함", "차분함"]


def analyze(text: str, force_crisis: bool = False) -> dict:
    # 글 해시
    h = int(hashlib.sha256(text.encode("utf-8")).hexdigest()[:8], 16)

    # 감정 1~2개 고르기
    emotions = [NAMES[h % len(NAMES)]]
    second = NAMES[(h // 7) % len(NAMES)]
    if (h // 3) % 2 == 0 and second != emotions[0]:
        emotions.append(second)

    return {
        "emotions": emotions,
        "crisis": force_crisis,
        "first_person_ratio": None,
        "absolutist_ratio": None,
    }
