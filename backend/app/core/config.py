"""Typed application configuration backed by environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_ROOT.parent
DEFAULT_LOCAL_DEV_SECRET = "dev-secret-key-NOT-FOR-PRODUCTION"


def normalize_database_url(url: str) -> str:
    """Rewrite legacy 'postgres://' URLs to 'postgresql://' for SQLAlchemy 2."""
    cleaned = url.strip()
    if cleaned.startswith("postgres://"):
        return "postgresql://" + cleaned[len("postgres://") :]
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

    def resolved_secret_key(self) -> str:
        """Return the signing secret key, requiring an explicit value in production."""
        key = self.secret_key.strip()
        if key:
            return key
        if self.is_production:
            raise RuntimeError("SECRET_KEY env var is required in production")
        # shortcut: deterministic fallback secret for local dev/test only (ponytail)
        return DEFAULT_LOCAL_DEV_SECRET


@lru_cache
def get_cached_settings() -> Settings:
    """Return a cached Settings instance for default ASGI startup."""
    return Settings()
