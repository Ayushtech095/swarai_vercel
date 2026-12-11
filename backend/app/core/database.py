from collections.abc import Iterator
from datetime import UTC, datetime

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


def utcnow() -> datetime:
    return datetime.now(UTC)


def as_utc(value: datetime) -> datetime:
    """SQLite drops tz info; Postgres keeps it. Normalise so the rest of the code can rely on UTC."""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def make_engine(url: str) -> Engine:
    if url.startswith("sqlite"):
        kwargs: dict = {"connect_args": {"check_same_thread": False}}
        if ":memory:" in url or url in ("sqlite://", "sqlite+pysqlite://"):
            kwargs["poolclass"] = StaticPool  # one shared in-memory DB across threads (tests)
        return create_engine(url, **kwargs)
    kwargs = {"pool_pre_ping": True}
    if url.startswith("postgresql+psycopg"):
        # Serverless-friendly: many short-lived instances share the database, so keep each pool small and recycle
        # connections. Prepared statements are off because poolers in transaction mode (Neon, PgBouncer) can break them.
        kwargs.update(pool_size=3, max_overflow=2, pool_recycle=300, connect_args={"prepare_threshold": None})
    return create_engine(url, **kwargs)


engine = make_engine(get_settings().database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
