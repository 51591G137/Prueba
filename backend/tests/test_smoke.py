"""Smoke tests for FastAPI application boot and health probe."""

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.factory import create_app


def test_health_smoke() -> None:
    """Verify the FastAPI app boots and responds on /health."""
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url="sqlite://",
        secret_key="test-secret-key",
        auto_migrate=False,
    )
    client = TestClient(create_app(settings))
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
