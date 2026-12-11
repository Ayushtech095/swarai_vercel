from app.core.config import Settings, normalize_database_url


def test_hosted_postgres_urls_use_the_psycopg_driver():
    assert normalize_database_url("postgres://u:p@host/db?sslmode=require") == (
        "postgresql+psycopg://u:p@host/db?sslmode=require"
    )
    assert normalize_database_url("postgresql://u:p@host/db") == "postgresql+psycopg://u:p@host/db"


def test_other_urls_are_left_alone():
    assert normalize_database_url("postgresql+psycopg://u:p@host/db") == "postgresql+psycopg://u:p@host/db"
    assert normalize_database_url("sqlite:///./x.db") == "sqlite:///./x.db"


def test_settings_accept_the_names_vercel_injects(monkeypatch):
    for name in ("SWARAI_DATABASE_URL", "SWARAI_DATABASE_URL_DIRECT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@pooler.host/db")
    monkeypatch.setenv("DATABASE_URL_UNPOOLED", "postgres://u:p@direct.host/db")
    settings = Settings(_env_file=None)
    assert settings.database_url == "postgresql+psycopg://u:p@pooler.host/db"
    assert settings.migration_database_url == "postgresql+psycopg://u:p@direct.host/db"


def test_swarai_prefixed_url_takes_priority(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@other.host/db")
    monkeypatch.setenv("SWARAI_DATABASE_URL", "sqlite:///./mine.db")
    monkeypatch.delenv("DATABASE_URL_UNPOOLED", raising=False)
    settings = Settings(_env_file=None)
    assert settings.database_url == "sqlite:///./mine.db"
    assert settings.migration_database_url == "sqlite:///./mine.db"
