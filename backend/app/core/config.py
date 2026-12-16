"""Typed application configuration backed by environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_ROOT.parent
DEFAULT_LOCAL_DEV_SECRET = "dev-secret-key-NOT-FOR-PRODUCTION"  # noqa: S105
WEAK_PLACEHOLDER_SECRETS = {"change-me-in-production", "changeme", "secret", DEFAULT_LOCAL_DEV_SECRET}


def normalize_database_url(url: str) -> str:
    """Rewrite legacy 'postgres://' and '+psycopg2' URLs for SQLAlchemy 2.1 + psycopg v3."""
    cleaned = url.strip()
    if cleaned.startswith("postgres://"):
        return "postgresql://" + cleaned[len("postgres://") :]
    if cleaned.startswith("postgresql+psycopg2://"):
        return "postgresql+psycopg://" + cleaned[len("postgresql+psycopg2://") :]
    return cleaned


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "unavidamejor-api"
    app_version: str = "0.1.0"
    environment: Literal["development", "test", "production"] = "development"
    render: str | None = None

    database_url: str = "postgresql://postgres:postgres@localhost:5432/unavidamejor"
    secret_key: str = ""
    auto_migrate: bool = True
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173", "http://localhost:3000"])
    public_app_url: str = "http://localhost:5173"
    enable_docs: bool | None = None
    max_request_body_bytes: int = 1_048_576
    rate_limit_enabled: bool = True
    trust_proxy_headers: bool = False
    log_level: str = "INFO"

    # Email settings
    brevo_api_key: str = ""
    email_from: str = ""
    email_from_name: str = "Mi Restaurante"
    email_timeout: float = 10.0
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_pass: str = ""
    smtp_from: str = ""
    smtp_starttls: bool = True

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_db_url(cls, value: str) -> str:
        normalized = normalize_database_url(str(value or ""))
        return normalized or f"sqlite:///{BACKEND_ROOT / 'app.db'}"

    @field_validator("public_app_url", mode="before")
    @classmethod
    def _validate_public_app_url(cls, value: object) -> str:
        raw = str(value or "http://localhost:5173").strip().rstrip("/")
        parsed = urlparse(raw)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("PUBLIC_APP_URL must be an http(s) URL with a valid host.")
        return raw

    @field_validator("email_timeout", mode="before")
    @classmethod
    def _clamp_email_timeout(cls, value: object) -> float:
        try:
            return max(1.0, float(str(value)))
        except (TypeError, ValueError):
            return 10.0

    @property
    def is_production(self) -> bool:
        """Return True when running in production or on Render."""
        return self.environment == "production" or bool(self.render)

    @property
    def docs_enabled(self) -> bool:
        """Return True when interactive OpenAPI/Swagger docs should be exposed."""
        if self.enable_docs is not None:
            return self.enable_docs
        return not self.is_production

    @property
    def use_proxy_headers(self) -> bool:
        """Return True when X-Forwarded-For should be trusted."""
        return self.trust_proxy_headers or bool(self.render)

    def resolved_secret_key(self) -> str:
        """Return the signing secret key, enforcing strong entropy in production."""
        key = self.secret_key.strip()
        if self.is_production:
            if not key or len(key) < 32 or key in WEAK_PLACEHOLDER_SECRETS:
                raise RuntimeError("SECRET_KEY env var (>= 32 chars, non-placeholder) is required in production")
            return key
        if key:
            return key
        # shortcut: deterministic fallback secret for local dev/test only (ponytail)
        return DEFAULT_LOCAL_DEV_SECRET


@lru_cache
def get_cached_settings() -> Settings:
    """Return a cached Settings instance for default ASGI startup."""
    return Settings()
