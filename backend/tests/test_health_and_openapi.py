"""Tests for system probes, error handlers, and OpenAPI contract parity."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import REPO_ROOT, normalize_database_url
from app.core.database import create_db_engine
from scripts.export_openapi import build_openapi_json


def test_system_endpoints_and_error_json(client: TestClient) -> None:
    """Verify /, /health, /ready, and JSON error formatting for 404/405."""
    root = client.get("/")
    assert root.status_code == 200
    assert root.json()["health"] == "/health"

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}

    ready = client.get("/ready")
    assert ready.status_code == 200
    assert ready.json() == {"status": "ready", "database": "ok"}

    not_found = client.get("/api/does-not-exist")
    assert not_found.status_code == 404
    assert not_found.json() == {"error": "No encontrado."}

    method_not_allowed = client.delete("/api/users")
    assert method_not_allowed.status_code == 405
    assert "error" in method_not_allowed.json()


def test_ready_returns_503_when_database_unavailable(app: FastAPI, client: TestClient) -> None:
    """Verify /ready returns 503 when database connectivity fails."""

    class BrokenEngine:
        def connect(self) -> object:
            raise RuntimeError("db down")

    original_engine = app.state.engine
    app.state.engine = BrokenEngine()
    try:
        resp = client.get("/ready")
        assert resp.status_code == 503
        assert resp.json() == {"error": "Base de datos no disponible."}
    finally:
        app.state.engine = original_engine


def test_openapi_contract_is_up_to_date() -> None:
    """Verify frontend/contracts/openapi.json matches the live FastAPI schema."""
    contract_path = REPO_ROOT / "frontend" / "contracts" / "openapi.json"
    assert contract_path.is_file(), "frontend/contracts/openapi.json is missing"
    assert contract_path.read_text(encoding="utf-8") == build_openapi_json()


def test_postgresql_url_loads_psycopg_driver() -> None:
    """Verify PostgreSQL URLs normalize cleanly and load psycopg v3 without ModuleNotFoundError."""
    assert normalize_database_url("postgres://u:p@h:5432/db") == "postgresql://u:p@h:5432/db"
    assert normalize_database_url("postgresql+psycopg2://u:p@h:5432/db") == "postgresql+psycopg://u:p@h:5432/db"
    engine = create_db_engine("postgresql://postgres:postgres@localhost:5432/unavidamejor")
    try:
        assert engine.dialect.driver == "psycopg"
    finally:
        engine.dispose()
