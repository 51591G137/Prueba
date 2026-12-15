"""Smoke tests for Phase 2 repository boundary verification."""

from fastapi.testclient import TestClient

from app.main import create_app


def test_health_smoke() -> None:
    """Verify the FastAPI app boots and responds on /health."""
    client = TestClient(create_app())
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
