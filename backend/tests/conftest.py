"""Shared pytest fixtures and test helpers (hermetic against .env)."""

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.factory import create_app


@pytest.fixture
def db_url(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """Provide an isolated database URL and scrub live .env variables."""
    for var in ("DATABASE_URL", "BREVO_API_KEY", "SMTP_HOST", "RENDER"):
        monkeypatch.delenv(var, raising=False)
    test_pg = os.environ.get("TEST_DATABASE_URL", "").strip()
    if test_pg:
        return test_pg
    return f"sqlite:///{tmp_path / 'test.db'}"


@pytest.fixture
def app(db_url: str) -> FastAPI:
    """Create a FastAPI app configured for hermetic testing."""
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=db_url,
        secret_key="test-secret-key-for-pytest-only",
        auto_migrate=True,
    )
    return create_app(settings)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """Provide a TestClient running full FastAPI lifespan (migrations + dispose)."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db_session(app: FastAPI, client: TestClient) -> Iterator[Session]:
    """Provide a SQLAlchemy Session bound to the test app's migrated database."""
    _ = client
    session: Session = app.state.session_factory()
    try:
        yield session
    finally:
        session.close()


def register_user(
    client: TestClient,
    username: str,
    email: str,
    password: str = "password123",
) -> dict[str, Any]:
    """Register a user via POST /api/users and assert 201."""
    resp = client.post(
        "/api/users",
        json={"username": username, "email": email, "password": password},
    )
    assert resp.status_code == 201, resp.text
    data: dict[str, Any] = resp.json()
    return data


def auth_headers(
    client: TestClient,
    email: str,
    password: str = "password123",
) -> dict[str, str]:
    """Log in via POST /api/auth/login and return Bearer Authorization headers."""
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["token"]
    return {"Authorization": f"Bearer {token}"}
