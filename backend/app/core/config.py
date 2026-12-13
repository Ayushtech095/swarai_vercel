from functools import lru_cache

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET = "dev-only-change-me"


def normalize_database_url(url: str) -> str:
    """Hosted Postgres providers (Neon, Supabase, ...) hand out postgres:// or postgresql:// URLs.
    SQLAlchemy would pick the psycopg2 driver for those, but this app ships psycopg 3."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    return url


class Settings(BaseSettings):
    """All settings come from env vars prefixed with SWARAI_ (or a .env file)."""

    model_config = SettingsConfigDict(env_file=".env", env_prefix="SWARAI_", extra="ignore")

    app_name: str = "SwarAI API"
    environment: str = "development"  # development | test | production

    # SWARAI_DATABASE_URL wins; the plain names are what Vercel's Neon integration injects.
    database_url: str = Field(
        default="sqlite:///./swarai.db",
        validation_alias=AliasChoices("SWARAI_DATABASE_URL", "DATABASE_URL", "POSTGRES_URL"),
    )
    # Optional direct (non-pooled) connection, used for migrations. Session-level locks need it
    # when the main URL goes through a transaction pooler such as PgBouncer.
    database_url_direct: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "SWARAI_DATABASE_URL_DIRECT", "DATABASE_URL_UNPOOLED", "POSTGRES_URL_NON_POOLING"
        ),
    )
    auto_migrate: bool = False  # run Alembic migrations (and seed) on startup; meant for serverless hosts

    jwt_secret: str = DEV_SECRET
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60 * 24 * 7

    cors_origins: list[str] = ["http://localhost:8000", "http://127.0.0.1:8000"]
    frontend_dir: str | None = None  # when set, the API also serves the web app at /
    seed_melodies: bool = True

    # Agnes AI (the coaching model). The key stays on the server; browsers call /api/agnes/v1/...
    agnes_api_key: str | None = None
    agnes_base_url: str = "https://apihub.agnes-ai.com/v1"
    agnes_model: str = "agnes-2.5-flash"
    agnes_allowed_models: list[str] = ["agnes-2.5-flash", "agnes-1.5-flash", "agnes-2.0-flash"]
    agnes_timeout_seconds: float = 60.0
    agnes_requests_per_minute: int = 15  # per signed-in user; Agnes free tier allows ~20 RPM per key
    agnes_max_tokens: int = 1200
    # Transient failures (timeouts, 429/5xx, empty replies) are retried here so the browser rarely sees them.
    # The whole budget must stay below the web app's own per-request timeout (30 s).
    agnes_max_attempts: int = 3
    agnes_retry_budget_seconds: float = 24.0
    agnes_retry_backoff_seconds: float = 0.5

    @field_validator("database_url", "database_url_direct")
    @classmethod
    def _use_psycopg_driver(cls, value: str | None) -> str | None:
        return normalize_database_url(value) if value else value

    @property
    def migration_database_url(self) -> str:
        return self.database_url_direct or self.database_url

    @model_validator(mode="after")
    def _refuse_dev_secret_in_production(self) -> "Settings":
        if self.environment == "production" and (self.jwt_secret == DEV_SECRET or len(self.jwt_secret) < 32):
            raise ValueError("Set SWARAI_JWT_SECRET to a random string of 32+ characters in production.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
