import os

# Must be set before the app is imported. CI also runs the suite against Postgres via SWARAI_TEST_DATABASE_URL.
os.environ["SWARAI_DATABASE_URL"] = os.environ.get("SWARAI_TEST_DATABASE_URL") or "sqlite+pysqlite:///:memory:"
os.environ["SWARAI_ENVIRONMENT"] = "test"
os.environ["SWARAI_FRONTEND_DIR"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402

NOTE_COUNT_TWINKLE = 14


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:  # runs lifespan -> seeds melodies
        yield c
    Base.metadata.drop_all(engine)


def register(client, email="arpit@example.com", password="correct horse", name="Arpit"):
    r = client.post("/api/auth/register", json={"email": email, "password": password, "display_name": name})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def auth(client):
    return register(client)


def take_payload(score=80.0, statuses=None, melody="twinkle", **overrides):
    statuses = statuses or ["ok"] * NOTE_COUNT_TWINKLE
    twinkle = [60, 60, 67, 67, 69, 69, 67, 65, 65, 64, 64, 62, 62, 60]
    notes = [
        {
            "index": i,
            "target_midi": twinkle[i],
            "status": s,
            "cents": None if s in ("missed", "skipped") else (-35.0 if s == "flat" else 4.0),
            "ms": None if s in ("missed", "skipped", "held") else 20.0,
        }
        for i, s in enumerate(statuses)
    ]
    payload = {
        "melody_slug": melody,
        "mode": "voice",
        "level": "intermediate",
        "pitch_mode": "relative",
        "bpm": 84,
        "score": score,
        "pitch_error_cents": 12.5,
        "in_tune_ratio": 0.9,
        "timing_error_ms": 60.0,
        "notes": notes,
    }
    payload.update(overrides)
    return payload
