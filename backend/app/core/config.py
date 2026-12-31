"""Application configuration and Neon-compatible database URL parsing."""

from functools import lru_cache
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-backed runtime settings for MediBridge API."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "MediBridge API"
    app_env: str = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    database_url: str = Field(
        default="postgresql+asyncpg://postgres:postgres@localhost:5432/medibridge"
    )

    jwt_secret_key: str = Field(
        default="dev-only-change-in-production-min-32-bytes-key"
    )
    jwt_algorithm: str = "HS256"
    jwt_issuer: str = "medibridge-api"
    jwt_audience: str = "medibridge-client"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 14
    password_reset_expire_minutes: int = 20
    otp_hmac_secret: str = Field(
        default="dev-only-change-in-production-otp-hmac-secret"
    )
    payment_webhook_secret: str = Field(
        default="dev-only-change-in-production-payment-webhook-secret"
    )

    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:8081",
            "http://localhost:19006",
            "http://localhost:3000",
        ]
    )
    cors_origin_regex: str | None = r"^https://.*\.(ngrok-free\.app|ngrok-free\.dev|ngrok\.io|exp\.direct)$"
    private_storage_dir: str = "./storage/private"

    # External AI and Routing (kept strictly server-side)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    osrm_base_url: str = "http://localhost:5000"

    # Rate limiting defaults
    auth_rate_limit_requests: int = 10
    auth_rate_limit_window_seconds: int = 60

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    def build_async_engine_config(self) -> tuple[str, dict[str, Any]]:
        """Normalize DATABASE_URL for asyncpg or sqlite+aiosqlite.

        Neon PostgreSQL URLs commonly include `?sslmode=require&channel_binding=require`,
        which psycopg2 accepts but asyncpg rejects as query parameters. We strip
        those parameters and translate SSL requirements into asyncpg `connect_args`.
        """
        raw = self.database_url.strip()
        if raw.startswith("sqlite"):
            return raw, {}

        if raw.startswith("postgres://"):
            raw = "postgresql+asyncpg://" + raw[len("postgres://") :]
        elif raw.startswith("postgresql://"):
            raw = "postgresql+asyncpg://" + raw[len("postgresql://") :]
        elif raw.startswith("postgresql+psycopg2://"):
            raw = "postgresql+asyncpg://" + raw[len("postgresql+psycopg2://") :]

        parsed = urlparse(raw)
        query = parse_qs(parsed.query)
        ssl_mode = (query.pop("sslmode", [None])[0] or "").lower()
        query.pop("channel_binding", None)

        clean_query = urlencode(query, doseq=True)
        clean_url = urlunparse(parsed._replace(query=clean_query))

        connect_args: dict[str, Any] = {}
        host = (parsed.hostname or "").lower()
        if ssl_mode in {"require", "verify-ca", "verify-full"} or "neon.tech" in host:
            connect_args["ssl"] = "require"
        if "-pooler" in host:
            # Neon's pooled endpoint uses PgBouncer transaction pooling, which does
            # not share prepared statements across pooled backend connections.
            connect_args["statement_cache_size"] = 0

        return clean_url, connect_args

    @property
    def sync_database_url(self) -> str:
        """Return synchronous SQLAlchemy URL for Alembic migrations."""
        raw = self.database_url.strip()
        if raw.startswith("sqlite"):
            return raw.replace("sqlite+aiosqlite://", "sqlite://")
        if raw.startswith("postgres://"):
            return "postgresql+psycopg2://" + raw[len("postgres://") :]
        if raw.startswith("postgresql+asyncpg://"):
            return "postgresql+psycopg2://" + raw[len("postgresql+asyncpg://") :]
        if raw.startswith("postgresql://"):
            return "postgresql+psycopg2://" + raw[len("postgresql://") :]
        return raw


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
