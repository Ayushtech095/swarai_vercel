"""Startup database preparation for hosts without a release step (e.g. Vercel Functions).

Docker runs `alembic upgrade head` before starting the server. A serverless deployment has no such step, so with
SWARAI_AUTO_MIGRATE=true the API applies migrations and seeds the built-in melodies itself when an instance starts.
Several instances can cold-start at once, so the work runs under a Postgres advisory lock: the first one migrates,
the others wait and then find nothing left to do.
"""

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.core.config import get_settings
from app.core.database import SessionLocal, make_engine
from app.services.seed import seed_melodies

log = logging.getLogger("swarai")

BACKEND_DIR = Path(__file__).resolve().parents[2]
MIGRATION_LOCK_ID = 7_351_204_118  # arbitrary, only has to be the same in every instance


def _alembic_config() -> Config:
    cfg = Config()  # no ini file: env.py reads the database URL from our settings
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    return cfg


def _migrate_and_seed() -> None:
    command.upgrade(_alembic_config(), "head")
    if get_settings().seed_melodies:
        with SessionLocal() as db:
            log.info("Seeded %d melodies", seed_melodies(db))


def prepare_database() -> None:
    settings = get_settings()
    url = settings.migration_database_url
    if not url.startswith("postgresql"):
        _migrate_and_seed()  # SQLite: single process, nothing to coordinate
        return
    lock_engine = make_engine(url)
    try:
        with lock_engine.connect() as conn:
            conn.execute(text("SELECT pg_advisory_lock(:id)"), {"id": MIGRATION_LOCK_ID})
            try:
                _migrate_and_seed()
            finally:
                conn.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": MIGRATION_LOCK_ID})
                conn.commit()
    finally:
        lock_engine.dispose()
