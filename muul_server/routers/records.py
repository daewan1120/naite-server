# muul_server/routers/records.py
# 기록 저장 API (목업 전용). 앱 RecordRepository와 1:1
# 출시본에서는 안 씀 (기록은 기기 안에). MUUL_ENABLE_RECORDS=0 이면 등록 안 됨
import json
import sqlite3
from typing import Optional

from fastapi import APIRouter, Depends, Query, Response

from ..auth import current_device
from ..db import CUSTOM_ACTION_START
from ..deps import get_conn
from ..errors import bad_request, not_found
from ..schemas import (
    DAY_KEY, ActionCreate, ActionOut, ActionPatch, BuryIn, CrisisIn, DayMarkOut, DayOut, EmotionCorrect,
    EmotionOut, MoodCreate, MoodLink, MoodOut, NoteCreate, NoteOut, SafetyCreate, SafetyOut, ShownIn,
    StepCreate, StepOut, StepPatch,
)

router = APIRouter(prefix="/v1", tags=["기록 (목업 전용)"])

BURIED_NOTE = -1
THREE_DAYS_MS = 3 * 24 * 60 * 60 * 1000
ALL_TIMES = "morning,day,evening,night"

Conn = sqlite3.Connection
DayQ = Query(default=None, pattern=DAY_KEY, description="yyyy-MM-dd")


# 행 → 응답

def action_out(r: sqlite3.Row) -> ActionOut:
    return ActionOut(
        id=r["id"],
        text=r["text"],
        level=r["level"],
        minutes=r["minutes"],
        category=r["category"],
        times=[t for t in r["times"].split(",") if t],
        place=r["place"],
        custom=r["owner_device_id"] is not None,
        favorite=bool(r["favorite"] or 0),
        hidden=bool(r["hidden"] or 0),
    )


def mood_out(r: sqlite3.Row) -> MoodOut:
    return MoodOut(
        id=r["id"],
        day_key=r["day_key"],
        created_at=r["created_at"],
        mood=r["mood"],
        step_id=r["step_id"],
        phase=r["phase"],
    )


def step_out(r: sqlite3.Row) -> StepOut:
    return StepOut(
        id=r["id"],
        created_at=r["created_at"],
        day_key=r["day_key"],
        action_id=r["action_id"],
        action_text=r["action_text"],
        category=r["category"],
        mood_before=r["mood_before"],
        mood_after=r["mood_after"],
        completed=bool(r["completed"]),
        duration_sec=r["duration_sec"],
    )


def note_out(r: sqlite3.Row) -> NoteOut:
    # 감정 결과 (있을 때만)
    emotion = None
    if r["emotions"] is not None:
        emotion = EmotionOut(
            emotions=json.loads(r["emotions"]),
            crisis=bool(r["crisis"]),
            first_person_ratio=r["first_person_ratio"],
            absolutist_ratio=r["absolutist_ratio"],
            user_corrected=r["user_corrected"],
        )

    return NoteOut(
        id=r["id"],
        day_key=r["day_key"],
        created_at=r["created_at"],
        text=r["text"],
        kind=r["kind"],
        step_id=r["step_id"],
        emotion=emotion,
    )


def mark_out(day_key: str, r: Optional[sqlite3.Row]) -> DayMarkOut:
    # 표시 없는 날
    if r is None:
        return DayMarkOut(day_key=day_key, buried_count=0, crisis_note_id=None, watered=False)

    return DayMarkOut(
        day_key=day_key,
        buried_count=r["buried_count"],
        crisis_note_id=r["crisis_note_id"],
        watered=bool(r["watered"]),
    )


# 공통 조회

ACTION_SELECT = """SELECT a.*, da.favorite, da.hidden FROM actions a
    LEFT JOIN device_actions da ON da.action_id = a.id AND da.device_id = :device
    WHERE (a.owner_device_id IS NULL OR a.owner_device_id = :device)"""

NOTE_SELECT = """SELECT n.*, e.emotions, e.crisis, e.first_person_ratio, e.absolutist_ratio, e.user_corrected
    FROM notes n LEFT JOIN emotion_results e ON e.note_id = n.id WHERE n.device_id = :device"""


def get_action_row(conn: Conn, device: str, action_id: int) -> sqlite3.Row:
    r = conn.execute(ACTION_SELECT + " AND a.id = :id", {"device": device, "id": action_id}).fetchone()
    if r is None:
        raise not_found("행동을 찾을 수 없어요")

    return r


# 내 기기 것만
def require_owned(conn: Conn, table: str, device: str, row_id: int, what: str) -> sqlite3.Row:
    r = conn.execute(f"SELECT * FROM {table} WHERE id = ? AND device_id = ?", (row_id, device)).fetchone()
    if r is None:
        raise not_found(f"{what}을(를) 찾을 수 없어요")

    return r


def ensure_mark(conn: Conn, device: str, day_key: str) -> None:
    conn.execute("INSERT OR IGNORE INTO day_marks (device_id, day_key) VALUES (?, ?)", (device, day_key))


def get_mark(conn: Conn, device: str, day_key: str) -> DayMarkOut:
    r = conn.execute("SELECT * FROM day_marks WHERE device_id = ? AND day_key = ?", (device, day_key)).fetchone()
    return mark_out(day_key, r)


# 위기 글 지정 (같은 날 처음 한 번만)
def set_crisis_once(conn: Conn, device: str, day_key: str, note_id: int) -> None:
    ensure_mark(conn, device, day_key)
    conn.execute(
        "UPDATE day_marks SET crisis_note_id = ? WHERE device_id = ? AND day_key = ? "
        "AND crisis_note_id IS NULL",
        (note_id, device, day_key),
    )


# 날짜 조건 (하루 / 시작 / 끝)
def range_clause(column: str, day: Optional[str], start: Optional[str], end: Optional[str], params: dict) -> str:
    sql = ""
    if day:
        sql += f" AND {column} = :day"
        params["day"] = day
    if start:
        sql += f" AND {column} >= :start"
        params["start"] = start
    if end:
        sql += f" AND {column} <= :end"
        params["end"] = end

    return sql


# 행동 목록

@router.get("/actions", response_model=list[ActionOut], response_model_by_alias=True, summary="actions()")
def list_actions(
    device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
):
    rows = conn.execute(ACTION_SELECT + " ORDER BY a.id", {"device": device}).fetchall()
    return [action_out(r) for r in rows]


@router.get("/actions/{action_id}", response_model=ActionOut, summary="action(id)")
def get_action(
    action_id: int,
    device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
):
    return action_out(get_action_row(conn, device, action_id))


@router.post("/actions", response_model=ActionOut, status_code=201, summary="addCustomAction(text)")
def add_custom_action(
    body: ActionCreate,
    device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
):
    # 다음 id (직접 쓴 행동은 10000번부터)
    nxt = conn.execute(
        "SELECT COALESCE(MAX(id), ?) + 1 FROM actions WHERE id >= ?",
        (CUSTOM_ACTION_START - 1, CUSTOM_ACTION_START),
    ).fetchone()[0]

    # 저장
    conn.execute(
        """INSERT INTO actions (id, owner_device_id, text, level, minutes, category, times, place)
           VALUES (?, ?, ?, 1, 5, 'custom', ?, 'any')""",
        (nxt, device, body.text.strip(), ALL_TIMES),
    )

    return action_out(get_action_row(conn, device, nxt))


@router.patch("/actions/{action_id}", response_model=ActionOut, summary="setFavorite / setHidden")
def patch_action(
    action_id: int,
    body: ActionPatch,
    device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
):
    # 행동 확인
    get_action_row(conn, device, action_id)
    conn.execute("INSERT OR IGNORE INTO device_actions (device_id, action_id) VALUES (?, ?)", (device, action_id))

    # 즐겨찾기
    if body.favorite is not None:
        conn.execute(
            "UPDATE device_actions SET favorite = ? WHERE device_id = ? AND action_id = ?",
            (int(body.favorite), device, action_id),
        )

    # 숨기기
    if body.hidden is not None:
        conn.execute(
            "UPDATE device_actions SET hidden = ? WHERE device_id = ? AND action_id = ?",
            (int(body.hidden), device, action_id),
        )

    return action_out(get_action_row(conn, device, action_id))


# 기분 무게

@router.post("/moods", response_model=MoodOut, status_code=201, summary="addMood(at, mood, phase)")
def add_mood(
    body: MoodCreate,
    device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
):
    # 한 걸음 확인
    if body.step_id is not None:
        require_owned(conn, "steps", device, body.step_id, "한 걸음")

    # 저장
    cur = conn.execute(
        """INSERT INTO mood_entries (device_id, day_key, created_at, mood, step_id, phase)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (device, body.day_key, body.created_at, body.mood, body.step_id, body.phase),
    )

    return mood_out(require_owned(conn, "mood_entries", device, cur.lastrowid, "기분 기록"))


@router.patch("/moods/{mood_id}", response_model=MoodOut, summary="linkMood(moodId, stepId, phase)")
def link_mood(
    mood_id: int,
    body: MoodLink,
    device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
):
    # 기분 기록 + 한 걸음 확인
    require_owned(conn, "mood_entries", device, mood_id, "기분 기록")
    require_owned(conn, "steps", device, body.step_id, "한 걸음")

    # 연결
    conn.execute("UPDATE mood_entries SET step_id = ?, phase = ? WHERE id = ?", (body.step_id, body.phase, mood_id))

    return mood_out(require_owned(conn, "mood_entries", device, mood_id, "기분 기록"))


@router.get("/moods", response_model=list[MoodOut], summary="moods(dayKey) 시간순")
def list_moods(
    day: Optional[str] = DayQ,
    start: Optional[str] = Query(None, alias="from", pattern=DAY_KEY),
    end: Optional[str] = Query(None, alias="to", pattern=DAY_KEY),
    device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
):
    params = {"device": device}
    sql = "SELECT * FROM mood_entries WHERE device_id = :device" + range_clause("day_key", day, start, end, params)

    rows = conn.execute(sql + " ORDER BY created_at, id", params).fetchall()
    return [mood_out(r) for r in rows]


# 한 걸음

@router.post("/steps", response_model=StepOut, status_code=201, summary="addStep(...)")
def add_step(
    body: StepCreate,
    device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
):
    # 행동 확인
    if body.action_id is not None:
        get_action_row(conn, device, body.action_id)

    # 저장
    cur = conn.execute(
        """INSERT INTO steps (device_id, created_at, day_key, action_id, action_text, category,
                              mood_before) VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (device, body.created_at, body.day_key, body.action_id, body.action_text, body.category, body.mood_before),
    )

    return step_out(require_owned(conn, "steps", device, cur.lastrowid, "한 걸음"))


@router.patch("/steps/{step_id}", response_model=StepOut, summary="updateStep(step)")
def patch_step(
    step_id: int,
    body: StepPatch,
    device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
):
    require_owned(conn, "steps", device, step_id, "한 걸음")

    # 보낸 값만 바꾸기
    fields = body.model_dump(exclude_unset=True)
    columns = {"mood_after": "mood_after", "completed": "completed", "duration_sec": "duration_sec"}
    for key, value in fields.items():
        if isinstance(value, bool):
            value = int(value)
        conn.execute(f"UPDATE steps SET {columns[key]} = ? WHERE id = ?", (value, step_id))

    return step_out(require_owned(conn, "steps", device, step_id, "한 걸음"))


@router.get("/steps", response_model=list[StepOut], summary="steps(dayKey) / allSteps()")
def list_steps(
    day: Optional[str] = DayQ,
    start: Optional[str] = Query(None, alias="from", pattern=DAY_KEY),
    end: Optional[str] = Query(None, alias="to", pattern=DAY_KEY),
    device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
):
    params = {"device": device}
    sql = "SELECT * FROM steps WHERE device_id = :device" + range_clause("day_key", day, start, end, params)

    rows = conn.execute(sql + " ORDER BY created_at, id", params).fetchall()
    return [step_out(r) for r in rows]


# 글

@router.post(
    "/notes",
    response_model=NoteOut,
    status_code=201,
    summary="addNote(...) — emotion.crisis면 그날 109 한 줄 자동 지정",
)
def add_note(
    body: NoteCreate,
    device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
):
    # 한 걸음 확인
    if body.step_id is not None:
        require_owned(conn, "steps", device, body.step_id, "한 걸음")

    # 글 저장
    cur = conn.execute(
        """INSERT INTO notes (device_id, day_key, created_at, text, kind, step_id)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (device, body.day_key, body.created_at, body.text, body.kind, body.step_id),
    )
    note_id = cur.lastrowid

    # 감정 결과 저장 + 위기면 그날 표시
    if body.emotion is not None:
        e = body.emotion
        conn.execute(
            """INSERT INTO emotion_results (note_id, emotions, crisis, first_person_ratio, absolutist_ratio)
               VALUES (?, ?, ?, ?, ?)""",
            (note_id, json.dumps(e.emotions, ensure_ascii=False), int(e.crisis), e.first_person_ratio,
             e.absolutist_ratio),
        )
        if e.crisis:
            set_crisis_once(conn, device, body.day_key, note_id)

    row = conn.execute(NOTE_SELECT + " AND n.id = :id", {"device": device, "id": note_id}).fetchone()
    return note_out(row)


@router.patch("/notes/{note_id}/emotion", response_model=NoteOut, summary="correctEmotion(noteId, corrected)")
def correct_emotion(
    note_id: int,
    body: EmotionCorrect,
    device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
):
    require_owned(conn, "notes", device, note_id, "글")

    # 사용자가 고친 감정 저장
    conn.execute("INSERT OR IGNORE INTO emotion_results (note_id, emotions) VALUES (?, '[]')", (note_id,))
    conn.execute("UPDATE emotion_results SET user_corrected = ? WHERE note_id = ?", (body.user_corrected, note_id))

    row = conn.execute(NOTE_SELECT + " AND n.id = :id", {"device": device, "id": note_id}).fetchone()
    return note_out(row)


@router.get("/notes", response_model=list[NoteOut], summary="notes(dayKey) 최신순 / allNotes()")
def list_notes(
    day: Optional[str] = DayQ,
    start: Optional[str] = Query(None, alias="from", pattern=DAY_KEY),
    end: Optional[str] = Query(None, alias="to", pattern=DAY_KEY),
    device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
):
    params = {"device": device}
    sql = NOTE_SELECT + range_clause("n.day_key", day, start, end, params)

    rows = conn.execute(sql + " ORDER BY n.created_at DESC, n.id DESC", params).fetchall()
    return [note_out(r) for r in rows]


# 하루

@router.get("/days/{day_key}", response_model=DayOut, summary="하루카드 한 번에")
def get_day(
    day_key: str,
    device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
):
    # 날짜 형식 확인
    if not _is_day_key(day_key):
        raise bad_request("dayKey는 yyyy-MM-dd 형식이어야 해요")

    # 그날 기분 / 한 걸음 / 글
    p = {"device": device, "day": day_key}
    moods = conn.execute(
        "SELECT * FROM mood_entries WHERE device_id = :device AND day_key = :day "
        "ORDER BY created_at, id",
        p,
    ).fetchall()
    steps = conn.execute(
        "SELECT * FROM steps WHERE device_id = :device AND day_key = :day "
        "ORDER BY created_at, id",
        p,
    ).fetchall()
    notes = conn.execute(
        NOTE_SELECT + " AND n.day_key = :day ORDER BY n.created_at DESC, n.id DESC",
        p,
    ).fetchall()

    return DayOut(
        day_key=day_key,
        moods=[mood_out(r) for r in moods],
        steps=[step_out(r) for r in steps],
        notes=[note_out(r) for r in notes],
        mark=get_mark(conn, device, day_key),
    )


@router.get("/days", response_model=list[str], summary="recordedDays() 기분이나 한 걸음이 있는 날")
def recorded_days(
    start: Optional[str] = Query(None, alias="from", pattern=DAY_KEY),
    end: Optional[str] = Query(None, alias="to", pattern=DAY_KEY),
    device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
):
    params = {"device": device}
    where = range_clause("day_key", None, start, end, params)

    # 기분 날 + 한 걸음 날 합치기
    sql = (
        f"SELECT day_key FROM mood_entries WHERE device_id = :device{where} "
        f"UNION SELECT day_key FROM steps WHERE device_id = :device{where} ORDER BY day_key"
    )

    return [r[0] for r in conn.execute(sql, params).fetchall()]


def _is_day_key(s: str) -> bool:
    import re
    return re.fullmatch(DAY_KEY.strip("^$"), s) is not None


# 날 표시

@router.get("/day-marks/{day_key}", response_model=DayMarkOut, summary="dayMark(dayKey)")
def day_mark(
    day_key: str,
    device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
):
    if not _is_day_key(day_key):
        raise bad_request("dayKey는 yyyy-MM-dd 형식이어야 해요")

    return get_mark(conn, device, day_key)


@router.post(
    "/day-marks/{day_key}/bury",
    response_model=DayMarkOut,
    summary="bury(dayKey) — 글은 받지 않는다. 위기 표현이 보였으면 crisis=true",
)
def bury(
    day_key: str,
    body: BuryIn,
    device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
):
    # 날짜 형식 확인
    if not _is_day_key(day_key):
        raise bad_request("dayKey는 yyyy-MM-dd 형식이어야 해요")

    # 묻은 횟수 +1
    ensure_mark(conn, device, day_key)
    conn.execute(
        "UPDATE day_marks SET buried_count = buried_count + 1 WHERE device_id = ? AND day_key = ?",
        (device, day_key),
    )

    # 위기면 그날 표시
    if body.crisis:
        set_crisis_once(conn, device, day_key, BURIED_NOTE)

    return get_mark(conn, device, day_key)


@router.put(
    "/day-marks/{day_key}/crisis",
    response_model=DayMarkOut,
    summary="setCrisisNote(dayKey, noteId) 처음 한 번만",
)
def set_crisis(
    day_key: str,
    body: CrisisIn,
    device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
):
    # 묻은 글이 아니면 그날 쓴 내 글인지 확인
    if body.note_id != BURIED_NOTE:
        note = require_owned(conn, "notes", device, body.note_id, "글")
        if note["day_key"] != day_key:
            raise bad_request("그날 쓴 글이 아니에요")

    set_crisis_once(conn, device, day_key, body.note_id)
    return get_mark(conn, device, day_key)


# 추천에서 보여준 행동

@router.put("/shown", status_code=204, summary="markShown(ids, at) — 3일 지난 것은 지운다")
def mark_shown(
    body: ShownIn,
    device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
):
    # 보여준 시간 저장
    conn.executemany(
        """INSERT INTO shown_log (device_id, action_id, shown_at) VALUES (?, ?, ?)
           ON CONFLICT(device_id, action_id) DO UPDATE SET shown_at = excluded.shown_at""",
        [(device, a, body.shown_at) for a in body.action_ids],
    )

    # 3일 지난 것 지우기
    conn.execute(
        "DELETE FROM shown_log WHERE device_id = ? AND shown_at < ?",
        (device, body.shown_at - THREE_DAYS_MS),
    )

    return Response(status_code=204)


@router.get("/shown", summary="lastShown() → [{actionId, shownAt}]")
def last_shown(
    device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
):
    rows = conn.execute(
        "SELECT action_id, shown_at FROM shown_log WHERE device_id = ? ORDER BY action_id",
        (device,),
    ).fetchall()

    return [{"actionId": r["action_id"], "shownAt": r["shown_at"]} for r in rows]


# 내 버팀목

@router.get("/safety-plan", response_model=list[SafetyOut], summary="safetyPlan()")
def safety_plan(
    device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
):
    rows = conn.execute(
        "SELECT * FROM safety_plan_items WHERE device_id = ? ORDER BY section, sort_order, id",
        (device,),
    ).fetchall()

    return [
        SafetyOut(
            id=r["id"],
            section=r["section"],
            text=r["text"],
            contact_uri=r["contact_uri"],
            sort_order=r["sort_order"],
        )
        for r in rows
    ]


@router.post("/safety-plan", response_model=SafetyOut, status_code=201, summary="addSafetyItem(section, text)")
def add_safety(
    body: SafetyCreate,
    device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
):
    # 칸 안에서 맨 뒤 순서
    order = conn.execute(
        "SELECT COALESCE(MAX(sort_order), -1) + 1 FROM safety_plan_items "
        "WHERE device_id = ? AND section = ?",
        (device, body.section),
    ).fetchone()[0]

    # 저장
    cur = conn.execute(
        """INSERT INTO safety_plan_items (device_id, section, text, contact_uri, sort_order)
           VALUES (?, ?, ?, ?, ?)""",
        (device, body.section, body.text, body.contact_uri, order),
    )
    r = require_owned(conn, "safety_plan_items", device, cur.lastrowid, "버팀목")

    return SafetyOut(
        id=r["id"],
        section=r["section"],
        text=r["text"],
        contact_uri=r["contact_uri"],
        sort_order=r["sort_order"],
    )


@router.delete("/safety-plan/{item_id}", status_code=204, summary="removeSafetyItem(id)")
def remove_safety(
    item_id: int,
    device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
):
    require_owned(conn, "safety_plan_items", device, item_id, "버팀목")
    conn.execute("DELETE FROM safety_plan_items WHERE id = ?", (item_id,))
    return Response(status_code=204)


# 내보내기

@router.get("/export", summary="내 기록 내보내기 (JSON 하나). 흙에 묻은 글은 원래 없으므로 들어가지 않는다")
def export(
    device: str = Depends(current_device),
    conn: Conn = Depends(get_conn),
):
    p = {"device": device}

    # 직접 쓴 행동 / 행동 표시 / 날 표시
    custom = conn.execute(ACTION_SELECT + " AND a.owner_device_id = :device ORDER BY a.id", p).fetchall()
    flags = conn.execute("SELECT action_id, favorite, hidden FROM device_actions WHERE device_id = :device", p)
    marks = conn.execute("SELECT * FROM day_marks WHERE device_id = :device ORDER BY day_key", p).fetchall()

    return {
        "format": "muul-export-v1",
        "customActions": [action_out(r).model_dump(by_alias=True) for r in custom],
        "actionFlags": [{"actionId": r[0], "favorite": bool(r[1]), "hidden": bool(r[2])} for r in flags],
        "moods": [
            mood_out(r).model_dump(by_alias=True)
            for r in conn.execute("SELECT * FROM mood_entries WHERE device_id = :device ORDER BY created_at", p)
        ],
        "steps": [
            step_out(r).model_dump(by_alias=True)
            for r in conn.execute("SELECT * FROM steps WHERE device_id = :device ORDER BY created_at", p)
        ],
        "notes": [
            note_out(r).model_dump(by_alias=True)
            for r in conn.execute(NOTE_SELECT + " ORDER BY n.created_at", p)
        ],
        "dayMarks": [mark_out(r["day_key"], r).model_dump(by_alias=True) for r in marks],
        "safetyPlan": [
            dict(
                id=r["id"],
                section=r["section"],
                text=r["text"],
                contactUri=r["contact_uri"],
                sortOrder=r["sort_order"],
            )
            for r in conn.execute(
                "SELECT * FROM safety_plan_items WHERE device_id = :device ORDER BY section, sort_order",
                p,
            )
        ],
    }
