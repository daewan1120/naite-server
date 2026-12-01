# muul_server/routers/forest.py
# 함께 숲 (목업). 공유 동의한 나무 모양 + 행동 집계만
# 보이는 것: 나이테 색·두께·결. 글, 행동 내용, 날짜, 숫자는 안 내보냄
import random
import sqlite3
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Query, Response

from ..auth import current_device, now_ms
from ..config import Settings
from ..deps import get_conn, get_settings
from ..errors import ApiError, bad_request, not_found
from ..schemas import (
    DAY_KEY, Camel, ForestDayIn, ForestGroupsOut, ForestMeIn, ForestMeOut, HelpfulOut, RingOut, TreeOut,
)

router = APIRouter(prefix="/v1/forest", tags=["함께 숲 (목업)"])
Conn = sqlite3.Connection
GROUP_SIZE = 12
RING_LIMIT = 30


# 한 걸음 수 → 테 두께 (앱 RingCalculator.thicknessFor 와 같음)
def thickness_for(step_count: int) -> float:
    if step_count <= 0:
        return 1.5

    return {1: 3.0, 2: 4.0}.get(step_count, 5.0)


def my_tree(conn: Conn, device: str) -> Optional[sqlite3.Row]:
    return conn.execute("SELECT * FROM forest_trees WHERE device_id = ?", (device,)).fetchone()


def tree_out(conn: Conn, share_id: str) -> TreeOut:
    # 최근 날부터 RING_LIMIT개
    rows = conn.execute(
        "SELECT mood, step_count, bright FROM forest_days WHERE share_id = ? "
        "ORDER BY day_key DESC LIMIT ?",
        (share_id, RING_LIMIT),
    ).fetchall()

    # 안쪽(오래된 날)부터 테 만들기
    rings = [
        RingOut(
            mood=r["mood"],
            thickness=thickness_for(r["step_count"]),
            bright=bool(r["bright"]),
        )
        for r in reversed(rows)
    ]

    return TreeOut(share_id=share_id, rings=rings)


# 내 공유 설정

@router.get("/me", response_model=ForestMeOut, summary="공유 상태")
def get_me(
    device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
):
    t = my_tree(conn, device)

    return ForestMeOut(
        sharing=t is not None,
        receive_water=bool(t["receive_water"]) if t else False,
    )


@router.put("/me", response_model=ForestMeOut, summary="공유 켜기 / 물 받기 설정 (별도 동의를 받은 뒤 부른다)")
def put_me(
    body: ForestMeIn,
    device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
):
    # 처음이면 나무 만들기, 있으면 물 받기만 바꾸기
    if my_tree(conn, device) is None:
        conn.execute(
            "INSERT INTO forest_trees (share_id, device_id, receive_water, created_at) VALUES (?, ?, ?, ?)",
            (str(uuid.uuid4()), device, int(body.receive_water), now_ms()),
        )
    else:
        conn.execute(
            "UPDATE forest_trees SET receive_water = ? WHERE device_id = ?",
            (int(body.receive_water), device),
        )

    return ForestMeOut(sharing=True, receive_water=body.receive_water)


@router.delete("/me", status_code=204, summary="공유 끄기 → 서버의 내 나무 데이터 삭제")
def delete_me(
    device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
):
    # 나무 삭제 (모양·집계·물 기록은 CASCADE)
    conn.execute("DELETE FROM forest_trees WHERE device_id = ?", (device,))
    return Response(status_code=204)


@router.put(
    "/me/days/{day_key}",
    status_code=204,
    summary="그날 나무 모양 올리기. 목록(1~185)에 있는 행동만 받는다",
)
def put_day(
    day_key: str,
    body: ForestDayIn,
    device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
):
    import re

    # 날짜 형식 확인
    if not re.fullmatch(DAY_KEY.strip("^$"), day_key):
        raise bad_request("dayKey는 yyyy-MM-dd 형식이어야 해요")

    # 공유 켜져 있는지
    t = my_tree(conn, device)
    if t is None:
        raise ApiError(409, "not_sharing", "함께 숲 공유가 꺼져 있어요")

    # 시드 행동만 받기 (직접 쓴 행동은 공유 안 함)
    for s in body.steps:
        seed = conn.execute(
            "SELECT 1 FROM actions WHERE id = ? AND owner_device_id IS NULL",
            (s.action_id,),
        ).fetchone()
        if seed is None:
            raise bad_request("직접 쓴 행동은 공유하지 않아요 (목록에 있는 행동만)")

    # 그날 나무 모양 저장
    share_id = t["share_id"]
    conn.execute(
        """INSERT INTO forest_days (share_id, day_key, mood, step_count, bright) VALUES (?, ?, ?, ?, ?)
           ON CONFLICT(share_id, day_key) DO UPDATE SET mood = excluded.mood,
               step_count = excluded.step_count, bright = excluded.bright""",
        (share_id, day_key, body.mood, body.step_count, int(body.bright)),
    )

    # 그날 한 걸음 다시 넣기
    conn.execute("DELETE FROM forest_steps WHERE share_id = ? AND day_key = ?", (share_id, day_key))
    conn.executemany(
        "INSERT INTO forest_steps (share_id, day_key, action_id, mood_before, mood_after) "
        "VALUES (?, ?, ?, ?, ?)",
        [(share_id, day_key, s.action_id, s.mood_before, s.mood_after) for s in body.steps],
    )

    return Response(status_code=204)


# 둘러보기

@router.get("/groups", response_model=ForestGroupsOut, summary="묶음 3개. 무작위, 크기·인기 순 정렬 없음")
def groups(
    day: str = Query(pattern=DAY_KEY, description="앱 기준 오늘 (yyyy-MM-dd)"),
    mood: Optional[int] = Query(default=None, ge=1, le=5, description="나와 비슷한 무게 묶음용"),
    device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
):
    p = {"device": device, "day": day}
    others = "SELECT share_id FROM forest_trees WHERE device_id != :device"

    # 오늘 무거운 나무
    heavy = conn.execute(
        f"SELECT share_id FROM forest_days WHERE day_key = :day AND mood IN (1, 2) "
        f"AND share_id IN ({others})",
        p,
    ).fetchall()

    # 오늘 자란 나무
    grew = conn.execute(
        f"SELECT share_id FROM forest_days WHERE day_key = :day AND step_count > 0 "
        f"AND share_id IN ({others})",
        p,
    ).fetchall()

    # 나와 비슷한 무게 (각 나무 가장 최근 날 무게가 ±1 안)
    similar = []
    if mood is not None:
        similar = conn.execute(
            f"""SELECT d.share_id FROM forest_days d
            JOIN (SELECT share_id, MAX(day_key) AS last FROM forest_days GROUP BY share_id) m
              ON m.share_id = d.share_id AND m.last = d.day_key
            WHERE d.mood BETWEEN :lo AND :hi AND d.share_id IN ({others})""",
            {**p, "lo": mood - 1, "hi": mood + 1},
        ).fetchall()

    # 무작위로 섞어서 GROUP_SIZE개
    def pick(rows):
        ids = [r[0] for r in rows]
        random.shuffle(ids)
        return [tree_out(conn, s) for s in ids[:GROUP_SIZE]]

    return ForestGroupsOut(
        heavy_today=pick(heavy),
        similar=pick(similar),
        grew_today=pick(grew),
    )


class WaterIn(Camel):
    day_key: str


@router.post("/trees/{share_id}/water", summary="물 주기. 같은 나무 하루 1번(409), 하루 전체 제한(429)")
def water(
    share_id: str,
    body: WaterIn,
    device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
    settings: Settings = Depends(get_settings),
):
    import re

    # 날짜 형식 확인
    if not re.fullmatch(DAY_KEY.strip("^$"), body.day_key):
        raise bad_request("dayKey는 yyyy-MM-dd 형식이어야 해요")

    # 나무 확인
    tree = conn.execute("SELECT * FROM forest_trees WHERE share_id = ?", (share_id,)).fetchone()
    if tree is None:
        raise not_found("나무를 찾을 수 없어요")
    if tree["device_id"] == device:
        raise bad_request("내 나무에는 물을 줄 수 없어요")
    if not tree["receive_water"]:
        raise ApiError(403, "water_off", "물 받기를 꺼둔 나무예요")

    # 같은 나무 하루 1번
    done = conn.execute(
        "SELECT 1 FROM water_log WHERE giver_device_id = ? AND share_id = ? AND day_key = ?",
        (device, share_id, body.day_key),
    ).fetchone()
    if done:
        raise ApiError(409, "already_watered", "오늘은 이미 물을 줬어요")

    # 하루 전체 제한
    count = conn.execute(
        "SELECT COUNT(*) FROM water_log WHERE giver_device_id = ? AND day_key = ?",
        (device, body.day_key),
    ).fetchone()[0]
    if count >= settings.water_daily_limit:
        raise ApiError(429, "water_limit", "오늘은 물을 충분히 줬어요")

    # 물 준 기록
    conn.execute(
        "INSERT INTO water_log (giver_device_id, share_id, day_key, created_at) VALUES (?, ?, ?, ?)",
        (device, share_id, body.day_key, now_ms()),
    )

    # 받은 쪽은 그날 흙이 촉촉해진 흔적만 (횟수, 준 사람은 안 남김)
    conn.execute(
        "INSERT OR IGNORE INTO day_marks (device_id, day_key) VALUES (?, ?)",
        (tree["device_id"], body.day_key),
    )
    conn.execute(
        "UPDATE day_marks SET watered = 1 WHERE device_id = ? AND day_key = ?",
        (tree["device_id"], body.day_key),
    )

    return {"watered": True}


@router.get(
    "/helpful",
    response_model=list[HelpfulOut],
    summary="무거운 날 해본 뒤 가벼워진 사람이 많았던 한 걸음 (최소 인원 이상만, 숫자는 내보내지 않음)",
)
def helpful(
    _device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
    settings: Settings = Depends(get_settings),
):
    # 무거운 날(1~2) 해보고 가벼워진 사람 수로 집계
    rows = conn.execute(
        """SELECT a.id, a.text, a.category, COUNT(DISTINCT fs.share_id) AS people
        FROM forest_steps fs JOIN actions a ON a.id = fs.action_id
        WHERE fs.mood_before <= 2 AND fs.mood_after IS NOT NULL AND fs.mood_after > fs.mood_before
        GROUP BY a.id HAVING people >= ? ORDER BY people DESC, a.id LIMIT 10""",
        (settings.min_people,),
    ).fetchall()

    return [HelpfulOut(action_id=r["id"], text=r["text"], category=r["category"]) for r in rows]
