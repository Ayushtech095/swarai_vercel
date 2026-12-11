from datetime import UTC, date, datetime, timedelta

from app.core.database import SessionLocal
from app.models import Take
from app.services.progress import current_streak, local_dates, longest_streak, resolve_timezone, weak_notes
from tests.conftest import take_payload


def test_streak_rules():
    today = date(2026, 12, 11)
    days = {today - timedelta(days=i) for i in range(3)}
    assert current_streak(days, today) == 3
    # not practised yet today: yesterday's streak still counts
    assert current_streak(days - {today}, today) == 2
    assert current_streak({today - timedelta(days=2)}, today) == 0
    assert longest_streak({date(2026, 1, 1), date(2026, 1, 2), date(2026, 1, 5)}) == 2


def test_local_dates_use_users_timezone():
    # 20:00 UTC on the 10th is already the 11th in India
    ts = datetime(2026, 12, 10, 20, 0, tzinfo=UTC)
    assert local_dates([ts], resolve_timezone("Asia/Kolkata")) == {date(2026, 12, 11)}
    assert local_dates([ts], resolve_timezone("Not/AZone")) == {date(2026, 12, 10)}


def test_weak_notes_groups_by_scale_degree_across_octaves():
    rows = [
        (62, 60, "flat", -40.0),
        (74, 60, "missed", None),
        (62, 60, "ok", 5.0),
        (60, 60, "ok", 2.0),
        (64, 60, "skipped", None),
    ]
    result = weak_notes(rows)
    assert result[0]["sargam"] == "Re" and result[0]["attempts"] == 3
    assert result[0]["problem_rate"] == round(2 / 3, 3)
    assert all(r["degree"] != 4 for r in result)  # skipped notes ignored


def test_summary_history_and_weak_notes_endpoints(client, auth):
    flat_on_re = ["ok"] * 11 + ["flat", "flat", "ok"]  # notes 11-12 are Re
    for score in (55, 72, 64):
        client.post("/api/takes", json=take_payload(score=score, statuses=flat_on_re), headers=auth)

    # backdate one take to yesterday to make a 2-day streak
    with SessionLocal() as db:
        first = db.query(Take).order_by(Take.id).first()
        first.created_at = datetime.now(UTC) - timedelta(days=1)
        db.commit()

    summary = client.get("/api/progress/summary", headers=auth).json()
    assert summary["total_takes"] == 3
    assert summary["streak_days"] == 2 and summary["longest_streak"] == 2
    assert summary["personal_bests"] == [
        {"melody_slug": "twinkle", "melody_title": "Twinkle Twinkle Little Star", "best_score": 72.0, "takes": 3}
    ]

    history = client.get("/api/progress/history?melody=twinkle", headers=auth).json()
    assert [p["score"] for p in history] == [55, 72, 64]  # oldest first

    weak = client.get("/api/progress/weak-notes?melody=twinkle", headers=auth).json()
    assert weak["takes_analysed"] == 3
    assert weak["notes"][0]["sargam"] == "Re" and weak["notes"][0]["flat"] == 6


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}
