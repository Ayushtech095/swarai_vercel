from tests.conftest import register, take_payload


def test_create_take_derives_counts_and_flags_first_pb(client, auth):
    statuses = ["ok"] * 12 + ["missed", "skipped"]
    r = client.post("/api/takes", json=take_payload(score=70, statuses=statuses), headers=auth)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["take"]["notes_total"] == 13  # skipped note not counted
    assert body["take"]["notes_heard"] == 12
    assert body["personal_best"] is False  # nothing to beat yet
    assert body["first_take_today"] is True
    assert body["streak_days"] == 1


def test_personal_best_only_within_same_context(client, auth):
    client.post("/api/takes", json=take_payload(score=70), headers=auth)
    lower = client.post("/api/takes", json=take_payload(score=65), headers=auth).json()
    higher = client.post("/api/takes", json=take_payload(score=88), headers=auth).json()
    assert lower["personal_best"] is False
    assert higher["personal_best"] is True and higher["previous_best"] == 70
    assert higher["first_take_today"] is False

    # a different instrument is a separate leaderboard of one
    violin = client.post(
        "/api/takes", headers=auth, json=take_payload(score=50, mode="instrument", instrument="violin")
    ).json()
    assert violin["previous_best"] is None


def test_validation(client, auth):
    bad_cases = [
        take_payload(mode="instrument"),  # instrument missing
        take_payload(score=101),
        take_payload(range_start=3),  # range_end missing
        take_payload(range_start=5, range_end=2),
        take_payload(melody="does-not-exist"),
    ]
    dup = take_payload()
    dup["notes"][1]["index"] = 0  # noqa: E702
    out_of_range = take_payload()
    out_of_range["notes"][0]["index"] = 40  # noqa: E702
    for payload in [*bad_cases, dup, out_of_range]:
        assert client.post("/api/takes", json=payload, headers=auth).status_code == 422


def test_users_cannot_see_each_others_takes(client, auth):
    take_id = client.post("/api/takes", json=take_payload(), headers=auth).json()["take"]["id"]
    other = register(client, email="other@example.com")
    assert client.get(f"/api/takes/{take_id}", headers=other).status_code == 404
    assert client.delete(f"/api/takes/{take_id}", headers=other).status_code == 404
    assert client.get("/api/takes", headers=other).json() == []


def test_get_list_delete(client, auth):
    ids = [client.post("/api/takes", json=take_payload(score=s), headers=auth).json()["take"]["id"] for s in (60, 70)]
    listed = client.get("/api/takes?melody=twinkle", headers=auth).json()
    assert [t["id"] for t in listed] == ids[::-1]  # newest first
    detail = client.get(f"/api/takes/{ids[0]}", headers=auth).json()
    assert len(detail["notes"]) == 14 and detail["notes"][0]["index"] == 0
    assert client.delete(f"/api/takes/{ids[0]}", headers=auth).status_code == 204
    assert client.get(f"/api/takes/{ids[0]}", headers=auth).status_code == 404
