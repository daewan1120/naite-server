# tests/test_records.py
from conftest import new_device

DAY = "2026-12-01"
T = 1_796_000_000_000


def test_auth_required(client):
    # 헤더 없음
    r = client.get("/v1/actions")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "unauthorized"

    # 모르는 토큰
    assert client.get("/v1/actions", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_actions_seed_and_flags(client, auth):
    # 시드 행동
    actions = client.get("/v1/actions", headers=auth).json()
    assert len(actions) == 185
    a1 = actions[0]
    assert a1["id"] == 1 and a1["text"] == "커튼 열기" and set(a1["times"]) == {"morning", "day"}
    assert a1["favorite"] is False and a1["custom"] is False

    # 즐겨찾기 / 숨기기
    r = client.patch("/v1/actions/1", json={"favorite": True}, headers=auth)
    assert r.json()["favorite"] is True and r.json()["hidden"] is False
    r = client.patch("/v1/actions/1", json={"hidden": True}, headers=auth)
    assert r.json()["favorite"] is True and r.json()["hidden"] is True

    # 다른 기기에는 영향 없음
    other = new_device(client)
    assert client.get("/v1/actions/1", headers=other).json()["favorite"] is False


def test_custom_action_is_private(client, auth):
    # 직접 쓴 행동
    r = client.post("/v1/actions", json={"text": "고양이 쓰다듬기"}, headers=auth)
    assert r.status_code == 201
    a = r.json()
    assert a["id"] >= 10000 and a["custom"] is True and a["category"] == "custom"

    # 다른 기기에서는 안 보임
    other = new_device(client)
    assert client.get(f"/v1/actions/{a['id']}", headers=other).status_code == 404
    assert len(client.get("/v1/actions", headers=other).json()) == 185


def test_step_loop_and_day_card(client, auth):
    # 기분 기록
    mood = client.post("/v1/moods", json={"createdAt": T, "dayKey": DAY, "mood": 2}, headers=auth).json()
    assert mood["phase"] == "alone" and mood["stepId"] is None

    # 한 걸음 시작 + 기분 연결
    step_body = {
        "createdAt": T + 1000,
        "dayKey": DAY,
        "actionId": 153,
        "actionText": "숨 천천히 세 번 쉬기",
        "category": "mind",
        "moodBefore": 2,
    }
    step = client.post("/v1/steps", json=step_body, headers=auth).json()
    linked = client.patch(
        f"/v1/moods/{mood['id']}",
        json={"stepId": step["id"], "phase": "before"},
        headers=auth,
    ).json()
    assert linked["stepId"] == step["id"] and linked["phase"] == "before"

    # 한 걸음 끝
    done = client.patch(
        f"/v1/steps/{step['id']}",
        json={"moodAfter": 3, "completed": True, "durationSec": 40},
        headers=auth,
    ).json()
    assert done["moodAfter"] == 3 and done["completed"] is True and done["durationSec"] == 40

    # 끝난 뒤 기분
    after_body = {
        "createdAt": T + 60000,
        "dayKey": DAY,
        "mood": 3,
        "phase": "after",
        "stepId": step["id"],
    }
    client.post("/v1/moods", json=after_body, headers=auth)

    # 하루카드 (기분 시간순, 첫 번째가 테 색)
    day = client.get(f"/v1/days/{DAY}", headers=auth).json()
    assert [m["mood"] for m in day["moods"]] == [2, 3]
    assert len(day["steps"]) == 1 and day["mark"]["buriedCount"] == 0

    # 기록한 날 / 한 걸음 목록
    assert client.get("/v1/days", headers=auth).json() == [DAY]
    assert len(client.get("/v1/steps", headers=auth).json()) == 1
    assert client.get("/v1/steps?day=2026-11-30", headers=auth).json() == []


def test_cannot_touch_other_device_records(client, auth):
    # 내 한 걸음
    step_body = {
        "createdAt": T,
        "dayKey": DAY,
        "actionText": "직접 쓴 것",
        "category": "custom",
        "moodBefore": 3,
    }
    step = client.post("/v1/steps", json=step_body, headers=auth).json()

    # 다른 기기가 고치기
    other = new_device(client)
    assert client.patch(f"/v1/steps/{step['id']}", json={"moodAfter": 5}, headers=other).status_code == 404

    # 다른 기기가 자기 기분에 내 한 걸음 연결
    mood = client.post("/v1/moods", json={"createdAt": T, "dayKey": DAY, "mood": 3}, headers=other).json()
    r = client.patch(f"/v1/moods/{mood['id']}", json={"stepId": step["id"], "phase": "before"}, headers=other)
    assert r.status_code == 404


def test_validation(client, auth):
    # 잘못된 날짜 + 기분 범위
    r = client.post("/v1/moods", json={"createdAt": T, "dayKey": "2026/12/01", "mood": 7}, headers=auth)
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid"

    # 경로 날짜
    assert client.get("/v1/days/not-a-day", headers=auth).status_code == 400


def test_notes_crisis_once_per_day(client, auth):
    # 위기 글 두 개
    n1_body = {
        "createdAt": T,
        "dayKey": DAY,
        "text": "첫 글",
        "emotion": {"emotions": ["지침"], "crisis": True},
    }
    n2_body = {
        "createdAt": T + 1,
        "dayKey": DAY,
        "text": "둘째 글",
        "emotion": {"emotions": ["불안"], "crisis": True},
    }
    n1 = client.post("/v1/notes", json=n1_body, headers=auth).json()
    n2 = client.post("/v1/notes", json=n2_body, headers=auth).json()

    # 처음 한 번만
    mark = client.get(f"/v1/day-marks/{DAY}", headers=auth).json()
    assert mark["crisisNoteId"] == n1["id"]
    r = client.put(f"/v1/day-marks/{DAY}/crisis", json={"noteId": n2["id"]}, headers=auth)
    assert r.json()["crisisNoteId"] == n1["id"]

    # 최신순
    notes = client.get(f"/v1/notes?day={DAY}", headers=auth).json()
    assert [n["id"] for n in notes] == [n2["id"], n1["id"]]

    # 감정 고치기
    fixed = client.patch(f"/v1/notes/{n1['id']}/emotion", json={"userCorrected": "서운함"}, headers=auth).json()
    assert fixed["emotion"]["userCorrected"] == "서운함" and fixed["emotion"]["emotions"] == ["지침"]


def test_bury_does_not_store_text_and_marks_crisis(client, auth):
    # 위기 표시하며 묻기
    r = client.post(f"/v1/day-marks/{DAY}/bury", json={"crisis": True}, headers=auth).json()
    assert r["buriedCount"] == 1 and r["crisisNoteId"] == -1

    # 한 번 더
    r = client.post(f"/v1/day-marks/{DAY}/bury", json={}, headers=auth).json()
    assert r["buriedCount"] == 2

    # 글은 안 남음
    assert client.get(f"/v1/notes?day={DAY}", headers=auth).json() == []


def test_shown_log_prunes_after_three_days(client, auth):
    # 4일 뒤에 다시 보여주면 3일 지난 것은 지워짐
    client.put("/v1/shown", json={"actionIds": [1, 2], "shownAt": T}, headers=auth)
    client.put("/v1/shown", json={"actionIds": [3], "shownAt": T + 4 * 24 * 3600 * 1000}, headers=auth)

    shown = client.get("/v1/shown", headers=auth).json()
    assert [s["actionId"] for s in shown] == [3]


def test_safety_plan(client, auth):
    # 추가 (칸 안에서 순서대로)
    a = client.post("/v1/safety-plan", json={"section": 2, "text": "따뜻한 물로 샤워"}, headers=auth).json()
    b = client.post("/v1/safety-plan", json={"section": 2, "text": "노래 세 곡"}, headers=auth).json()
    client.post("/v1/safety-plan", json={"section": 1, "text": "밥을 거를 때"}, headers=auth)
    assert (a["sortOrder"], b["sortOrder"]) == (0, 1)

    # 칸 순서로 정렬
    plan = client.get("/v1/safety-plan", headers=auth).json()
    assert [p["section"] for p in plan] == [1, 2, 2]

    # 삭제
    assert client.delete(f"/v1/safety-plan/{a['id']}", headers=auth).status_code == 204
    assert len(client.get("/v1/safety-plan", headers=auth).json()) == 2

    # 없는 칸
    assert client.post("/v1/safety-plan", json={"section": 6, "text": "x"}, headers=auth).status_code == 422


def test_export_and_delete_device(client, auth):
    # 내보내기
    client.post("/v1/moods", json={"createdAt": T, "dayKey": DAY, "mood": 4}, headers=auth)
    client.post("/v1/notes", json={"createdAt": T, "dayKey": DAY, "text": "글"}, headers=auth)
    data = client.get("/v1/export", headers=auth).json()
    assert data["format"] == "muul-export-v1" and len(data["moods"]) == 1 and len(data["notes"]) == 1

    # 기기 삭제 → 토큰도 끝
    assert client.delete("/v1/devices/me", headers=auth).status_code == 204
    assert client.get("/v1/actions", headers=auth).status_code == 401


def test_records_can_be_disabled(settings):
    from fastapi.testclient import TestClient
    from muul_server.main import create_app

    # 기록 API 끄기
    settings.enable_records = False
    c = TestClient(create_app(settings))
    h = new_device(c)

    assert c.get("/v1/actions", headers=h).status_code == 404
    assert c.get("/health").json()["records"] is False
