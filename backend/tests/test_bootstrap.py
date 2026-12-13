from alembic import command

from app.core.config import get_settings
from app.services import bootstrap


def test_schema_is_current_only_once_migrated(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'fresh.db'}"
    monkeypatch.setattr(get_settings(), "database_url", url)
    monkeypatch.setattr(get_settings(), "database_url_direct", None)

    assert bootstrap.schema_is_current(url) is False  # empty database
    command.upgrade(bootstrap._alembic_config(), "head")
    assert bootstrap.schema_is_current(url) is True


def test_unreachable_database_is_not_reported_as_current():
    assert bootstrap.schema_is_current("postgresql+psycopg://nobody:x@127.0.0.1:9/none") is False


def test_a_current_database_skips_the_migration_run(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'ready.db'}"
    monkeypatch.setattr(get_settings(), "database_url", url)
    monkeypatch.setattr(get_settings(), "database_url_direct", None)
    command.upgrade(bootstrap._alembic_config(), "head")

    calls = []
    monkeypatch.setattr(bootstrap.command, "upgrade", lambda *a, **k: calls.append("upgrade"))
    monkeypatch.setattr(bootstrap, "_seed", lambda: calls.append("seed"))
    bootstrap.prepare_database()
    assert calls == ["seed"]


def test_an_empty_database_is_migrated(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'new.db'}"
    monkeypatch.setattr(get_settings(), "database_url", url)
    monkeypatch.setattr(get_settings(), "database_url_direct", None)

    calls = []
    monkeypatch.setattr(bootstrap, "_seed", lambda: calls.append("seed"))
    bootstrap.prepare_database()
    assert calls == ["seed"] and bootstrap.schema_is_current(url) is True
