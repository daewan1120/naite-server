# tests/test_forest_llm.py
from conftest import new_device

DAY = "2026-12-01"


# 공유 켜고 그날 나무 올리기
def share(client, headers, mood, steps=None, step_count=1, day=DAY):
    client.put("/v1/forest/me", json={"receiveWater": True}, headers=headers)

    body = {
        "mood": mood,
        "stepCount": step_count,
        "bright": True,
        "steps": steps or [],
    }
    r = client.put(f"/v1/forest/me/days/{day}", json=body, headers=headers)
    assert r.status_code == 204, r.text


def test_llm_analyze_mock(client, auth):
    # 보통 글
    r = client.post("/v1/llm/analyze", json={"text": "오늘은 좀 지쳤다"}, headers=auth).json()
    assert r["source"] == "mock" and r["crisis"] is False and 1 <= len(r["emotions"]) <= 2

    # 개발용 위기 헤더
    r = client.post("/v1/llm/analyze", json={"text": "x"}, headers={**auth, "X-Mock-Crisis": "1"}).json()
    assert r["crisis"] is True

    # 인증 없음
    assert client.post("/v1/llm/analyze", json={"text": "x"}).status_code == 401


def test_sharing_on_off(client, auth):
    # 처음엔 꺼져 있음
    assert client.get("/v1/forest/me", headers=auth).json() == {"sharing": False, "receiveWater": False}

    # 꺼져 있으면 못 올림
    r = client.put(f"/v1/forest/me/days/{DAY}", json={"mood": 2, "stepCount": 1}, headers=auth)
    assert r.status_code == 409

    # 켜기
    share(client, auth, 2)
    assert client.get("/v1/forest/me", headers=auth).json()["sharing"] is True

    # 끄기
    assert client.delete("/v1/forest/me", headers=auth).status_code == 204
    assert client.get("/v1/forest/me", headers=auth).json()["sharing"] is False


def test_custom_actions_are_not_shared(client, auth):
    client.put("/v1/forest/me", json={}, headers=auth)

    # 직접 쓴 행동 id는 거절
    body = {
        "mood": 2,
        "stepCount": 1,
        "steps": [{"actionId": 99999, "moodBefore": 2}],
    }
    r = client.put(f"/v1/forest/me/days/{DAY}", json=body, headers=auth)
    assert r.status_code == 400


def test_groups_exclude_me_and_hide_dates(client, auth):
    # 나 + 다른 사람 하나
    share(client, auth, 1)
    other = new_device(client)
    share(client, other, 2, step_count=2)

    # 묶음에는 다른 사람만
    g = client.get(f"/v1/forest/groups?day={DAY}&mood=3", headers=auth).json()
    assert len(g["heavyToday"]) == 1 and len(g["grewToday"]) == 1 and len(g["similar"]) == 1

    # 나무 모양만 (날짜 없음)
    tree = g["heavyToday"][0]
    assert set(tree) == {"shareId", "rings"}
    assert tree["rings"] == [{"mood": 2, "thickness": 4.0, "bright": True}]


def test_water_rules(client, auth, settings):
    receiver = new_device(client)
    share(client, receiver, 2)
    sid = client.get(f"/v1/forest/groups?day={DAY}", headers=auth).json()["heavyToday"][0]["shareId"]

    # 같은 나무 하루 한 번
    assert client.post(f"/v1/forest/trees/{sid}/water", json={"dayKey": DAY}, headers=auth).status_code == 200
    r = client.post(f"/v1/forest/trees/{sid}/water", json={"dayKey": DAY}, headers=auth)
    assert r.status_code == 409

    # 받은 쪽 그날 흙이 촉촉
    assert client.get(f"/v1/day-marks/{DAY}", headers=receiver).json()["watered"] is True

    # 내 나무에는 못 줌
    assert client.post(f"/v1/forest/trees/{sid}/water", json={"dayKey": DAY}, headers=receiver).status_code == 400

    # 하루 전체 제한 (테스트 설정 3번)
    for _ in range(2):
        d = new_device(client)
        share(client, d, 3)

    sids = [
        t["shareId"]
        for t in client.get(f"/v1/forest/groups?day={DAY}", headers=auth).json()["grewToday"]
        if t["shareId"] != sid
    ]
    for s in sids:
        assert client.post(f"/v1/forest/trees/{s}/water", json={"dayKey": DAY}, headers=auth).status_code == 200

    # 4번째 나무는 429
    extra = new_device(client)
    share(client, extra, 3)
    all_ids = {t["shareId"] for t in client.get(f"/v1/forest/groups?day={DAY}", headers=auth).json()["grewToday"]}
    new_sid = (all_ids - set(sids) - {sid}).pop()
    assert client.post(f"/v1/forest/trees/{new_sid}/water", json={"dayKey": DAY}, headers=auth).status_code == 429


def test_water_off(client, auth):
    # 물 받기 끈 나무
    receiver = new_device(client)
    share(client, receiver, 2)
    client.put("/v1/forest/me", json={"receiveWater": False}, headers=receiver)

    sid = client.get(f"/v1/forest/groups?day={DAY}", headers=auth).json()["heavyToday"][0]["shareId"]
    assert client.post(f"/v1/forest/trees/{sid}/water", json={"dayKey": DAY}, headers=auth).status_code == 403


def test_helpful_needs_min_people(client, auth):
    lighter = [{"actionId": 1, "moodBefore": 2, "moodAfter": 3}]

    # 1명뿐 (테스트 최소 2명)
    share(client, auth, 2, steps=lighter)
    assert client.get("/v1/forest/helpful", headers=auth).json() == []

    # 2명 되면 나옴 (숫자 없음)
    other = new_device(client)
    share(client, other, 1, steps=lighter + [{"actionId": 2, "moodBefore": 4, "moodAfter": 5}])
    helpful = client.get("/v1/forest/helpful", headers=auth).json()
    assert helpful == [{"actionId": 1, "text": "커튼 열기", "category": "light"}]
