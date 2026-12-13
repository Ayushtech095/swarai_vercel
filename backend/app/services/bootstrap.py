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
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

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


def _seed() -> None:
    if not get_settings().seed_melodies:
        return
    try:
        with SessionLocal() as db:
            log.info("Seeded %d melodies", seed_melodies(db))
    except IntegrityError:  # another instance seeded at the very same moment; the melodies are there either way
        log.info("Melodies were seeded by another instance")


def _migrate_and_seed() -> None:
    command.upgrade(_alembic_config(), "head")
    _seed()


def schema_is_current(url: str) -> bool:
    """True when the database is already at the newest migration, so a cold start can skip the migration run."""
    head = ScriptDirectory.from_config(_alembic_config()).get_current_head()
    engine = make_engine(url)
    try:
        with engine.connect() as conn:
            return MigrationContext.configure(conn).get_current_revision() == head
    except SQLAlchemyError:
        return False  # unreachable or not set up yet: let the full path run and report the real problem
    finally:
        engine.dispose()


def prepare_database() -> None:
    settings = get_settings()
    url = settings.migration_database_url
    if schema_is_current(url):  # the common case after the first start: nothing to migrate, no lock needed
        _seed()
        return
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
