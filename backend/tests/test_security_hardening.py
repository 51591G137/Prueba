"""Comprehensive security hardening tests (tokens, CSRF, rate limit, headers, diner auth)."""

from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.security import create_reset_token
from app.factory import create_app
from app.users.models import User
from tests.conftest import auth_headers, register_user


def test_single_use_reset_token_and_password_change_revokes_tokens(
    app: FastAPI,
    client: TestClient,
) -> None:
    """Verify reset token is single-use, password change requires current_password, and tokens revoke."""
    ana = register_user(client, "Ana", "ana@sec.com", "passwordAna123")
    headers = auth_headers(client, "ana@sec.com", "passwordAna123")

    with app.state.session_factory() as db:
        db_user = db.get(User, ana["id"])
        assert db_user is not None
        reset_tok = create_reset_token(
            ana["id"],
            app.state.settings.resolved_secret_key(),
            token_version=db_user.token_version,
            hashed_password=db_user.hashed_password,
        )

    # First reset succeeds
    assert (
        client.post(
            "/api/auth/reset-password",
            json={"token": reset_tok, "password": "newPassword456"},
        ).status_code
        == 200
    )
    # Replay of same reset token fails
    assert (
        client.post(
            "/api/auth/reset-password",
            json={"token": reset_tok, "password": "anotherPassword789"},
        ).status_code
        == 400
    )
    # Old Bearer token issued before reset is now revoked
    assert client.get("/api/auth/me", headers=headers).status_code == 401

    # Re-login and test PATCH /api/users/{id} credential guard + logout-all
    new_headers = auth_headers(client, "ana@sec.com", "newPassword456")
    assert (
        client.patch(
            f"/api/users/{ana['id']}",
            json={"password": "thirdPassword999"},
            headers=new_headers,
        ).status_code
        == 401
    )
    assert (
        client.patch(
            f"/api/users/{ana['id']}",
            json={"password": "thirdPassword999", "current_password": "wrong"},
            headers=new_headers,
        ).status_code
        == 401
    )
    assert (
        client.patch(
            f"/api/users/{ana['id']}",
            json={"password": "thirdPassword999", "current_password": "newPassword456"},
            headers=new_headers,
        ).status_code
        == 200
    )
    assert client.get("/api/auth/me", headers=new_headers).status_code == 401

    third_headers = auth_headers(client, "ana@sec.com", "thirdPassword999")
    assert client.post("/api/auth/logout-all", headers=third_headers).status_code == 200
    assert client.get("/api/auth/me", headers=third_headers).status_code == 401


def test_forgot_password_ignores_host_header_poisoning(client: TestClient) -> None:
    """Verify password reset email uses settings.public_app_url, not request Host header."""
    register_user(client, "Ana", "ana@host.com")
    sent_bodies: list[str] = []

    def capture_email(_to: str, _subject: str, body: str, settings: object = None) -> bool:
        _ = settings
        sent_bodies.append(body)
        return True

    with patch("app.users.service.send_email", side_effect=capture_email):
        resp = client.post(
            "/api/auth/forgot-password",
            json={"email": "ana@host.com"},
            headers={"Host": "evil.attacker.com"},
        )
    assert resp.status_code == 200
    assert len(sent_bodies) == 1
    assert "http://localhost:5173/restaurante/#/restablecer?token=" in sent_bodies[0]
    assert "evil.attacker.com" not in sent_bodies[0]


def test_cookie_csrf_protection_and_security_headers(client: TestClient) -> None:
    """Verify cookie mutations reject cross-site Origin/Sec-Fetch-Site and responses include security headers."""
    ana = register_user(client, "Ana", "ana@csrf.com")
    login_resp = client.post("/api/auth/login", json={"email": "ana@csrf.com", "password": "password123"})
    assert login_resp.status_code == 200
    assert login_resp.headers["x-content-type-options"] == "nosniff"
    assert login_resp.headers["x-frame-options"] == "DENY"
    assert login_resp.headers["cache-control"] == "no-store"
    assert "strict-origin-when-cross-origin" in login_resp.headers["referrer-policy"]

    # Cross-site cookie request blocked with 403
    csrf_origin = client.post(
        f"/api/users/{ana['id']}/restaurants",
        json={"name": "Evil"},
        headers={"Origin": "https://evil.attacker.com"},
    )
    assert csrf_origin.status_code == 403

    csrf_fetch = client.post(
        "/api/auth/logout-all",
        headers={"Sec-Fetch-Site": "cross-site"},
    )
    assert csrf_fetch.status_code == 403

    # Allowed CORS origin succeeds
    ok = client.post(
        f"/api/users/{ana['id']}/restaurants",
        json={"name": "Good"},
        headers={"Origin": "http://localhost:5173"},
    )
    assert ok.status_code == 201


def test_rate_limiting_and_xff_spoof_resistance(db_url: str) -> None:
    """Verify login rate limit returns 429 + Retry-After and ignores X-Forwarded-For when untrusted."""
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=db_url,
        secret_key="rate-limit-test-secret-key-32-chars",
        auto_migrate=True,
        rate_limit_enabled=True,
        trust_proxy_headers=False,
    )
    with TestClient(create_app(settings)) as limited_client:
        for idx in range(10):
            resp = limited_client.post(
                "/api/auth/login",
                json={"email": "nope@e.com", "password": "wrong"},
                headers={"X-Forwarded-For": f"10.0.0.{idx}"},
            )
            assert resp.status_code == 401
        blocked = limited_client.post(
            "/api/auth/login",
            json={"email": "nope@e.com", "password": "wrong"},
            headers={"X-Forwarded-For": "10.0.0.99"},
        )
        assert blocked.status_code == 429
        assert "retry-after" in blocked.headers


def test_body_size_limit_and_input_sanitization(db_url: str) -> None:
    """Verify oversized bodies return 413 and NUL bytes / javascript: URLs return 400."""
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=db_url,
        secret_key="size-limit-test-secret-key-32-chars",
        auto_migrate=True,
        max_request_body_bytes=256,
    )
    with TestClient(create_app(settings)) as c:
        ana = register_user(c, "Ana", "ana@size.com")
        h = auth_headers(c, "ana@size.com")
        rest = c.post(f"/api/users/{ana['id']}/restaurants", json={"name": "R"}, headers=h).json()

        oversized = c.post(
            f"/api/restaurants/{rest['id']}/menu",
            json={"name": "A" * 500, "price": "10.00"},
            headers=h,
        )
        assert oversized.status_code == 413

        nul_item = c.post(
            f"/api/restaurants/{rest['id']}/menu",
            json={"name": "Bad\x00Name", "price": "10.00"},
            headers=h,
        )
        assert nul_item.status_code == 400

        xss_url = c.post(
            f"/api/restaurants/{rest['id']}/menu",
            json={"name": "Plato", "price": "10.00", "imagen_url": "javascript:alert(1)"},
            headers=h,
        )
        assert xss_url.status_code == 400


def test_production_secret_key_hsts_and_disabled_docs(tmp_path: Path) -> None:
    """Verify production Settings enforces strong SECRET_KEY, enables HSTS, and disables /docs."""
    weak = Settings(
        _env_file=None,
        environment="production",
        database_url=f"sqlite:///{tmp_path / 'prod.db'}",
        secret_key="change-me-in-production",
        auto_migrate=False,
    )
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        weak.resolved_secret_key()

    strong = Settings(
        _env_file=None,
        environment="production",
        database_url=f"sqlite:///{tmp_path / 'prod2.db'}",
        secret_key="A" * 40,
        auto_migrate=True,
    )
    with TestClient(create_app(strong)) as prod_client:
        health = prod_client.get("/health")
        assert health.status_code == 200
        assert "strict-transport-security" in health.headers
        assert prod_client.get("/docs").status_code == 404
        assert prod_client.get("/openapi.json").status_code == 404


def test_diner_capability_tokens_and_tenant_user_directory_scoping(
    app: FastAPI,
    client: TestClient,
) -> None:
    """Verify diner endpoints require manage_token/auth and GET /api/users scopes to co-workers."""
    ana = register_user(client, "Ana", "ana@dir.com")
    bob = register_user(client, "Bob", "bob@dir.com")
    ana_h = auth_headers(client, "ana@dir.com")
    bob_h = auth_headers(client, "bob@dir.com")

    rest = client.post(f"/api/users/{ana['id']}/restaurants", json={"name": "R"}, headers=ana_h).json()
    table = client.post(
        f"/api/restaurants/{rest['id']}/tables", json={"name": "M1", "capacity": 4}, headers=ana_h
    ).json()

    # Cross-tenant user directory is hidden
    assert [u["id"] for u in client.get("/api/users", headers=ana_h).json()] == [ana["id"]]
    assert client.get(f"/api/users/{bob['id']}", headers=ana_h).status_code == 403

    # Whitespace-only password is rejected
    anon = TestClient(app)
    assert (
        anon.post(
            "/api/users", json={"username": "Blank", "email": "blank@dir.com", "password": "        "}
        ).status_code
        == 400
    )

    # Diner endpoints block anonymous access without manage_token
    luis = anon.post("/api/customers", json={"name": "Luis"}).json()
    marta = anon.post("/api/customers", json={"name": "Marta"}).json()
    assert anon.get(f"/api/customers/{luis['id']}").status_code == 401
    assert (
        anon.get(f"/api/customers/{luis['id']}", headers={"X-Manage-Token": marta["manage_token"]}).status_code == 403
    )
    assert client.delete(f"/api/customers/{luis['id']}", headers=ana_h).status_code == 403

    # Create reservation with manage_token and verify cross-customer isolation
    res = anon.post(
        "/api/reservations",
        json={"customer_id": luis["id"], "table_id": table["id"], "date": "2099-05-01", "time": "21:00"},
        headers={"X-Manage-Token": luis["manage_token"]},
    ).json()
    assert anon.get(f"/api/reservations/{res['id']}").status_code == 401
    assert (
        anon.get(f"/api/reservations/{res['id']}", headers={"X-Manage-Token": marta["manage_token"]}).status_code == 403
    )
    assert (
        anon.get(f"/api/reservations/{res['id']}", headers={"X-Manage-Token": res["manage_token"]}).status_code == 200
    )

    # Authenticated user can manage their own /api/customers/me profile
    me_cust = client.post("/api/customers/me", json={"name": "Bob Diner"}, headers=bob_h)
    assert me_cust.status_code == 201 and me_cust.json()["name"] == "Bob Diner"
    assert client.get("/api/customers/me", headers=bob_h).json()["id"] == me_cust.json()["id"]
