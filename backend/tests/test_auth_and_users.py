"""Tests for staff authentication, user accounts, password reset, and anonymization."""

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.access.models import Membership, Role
from app.access.service import add_member
from app.core.security import create_reset_token
from app.customers.models import Customer
from app.orders.models import Order
from app.restaurants.models import Restaurant
from app.users.models import User
from tests.conftest import auth_headers, register_user


def test_user_registration_and_validation(client: TestClient, db_session: Session) -> None:
    """Verify email normalization, duplicate username allowance (ADR-007), and validation."""
    assert client.get("/api/users").status_code == 401
    assert client.get("/api/users/1").status_code == 401

    ana = client.post(
        "/api/users",
        json={"username": "  Ana  ", "email": "  ANA@Ejemplo.COM ", "password": "passwordAna123"},
    )
    assert ana.status_code == 201
    assert ana.json() == {"id": 1, "username": "Ana"}
    db_ana = db_session.get(User, 1)
    assert db_ana is not None
    assert db_ana.email == "ana@ejemplo.com"
    assert db_ana.is_active is True

    # Validation failures
    assert (
        client.post("/api/users", json={"username": "", "email": "u1@e.com", "password": "password123"}).status_code
        == 400
    )
    assert (
        client.post(
            "/api/users", json={"username": "x" * 81, "email": "u2@e.com", "password": "password123"}
        ).status_code
        == 400
    )
    assert client.post("/api/users", json={"username": "NoEmail", "password": "password123"}).status_code == 400
    assert client.post("/api/users", json={"username": "NoPass", "email": "np@e.com"}).status_code == 400
    assert (
        client.post("/api/users", json={"username": "Short", "email": "sh@e.com", "password": "123"}).status_code == 400
    )
    assert (
        client.post("/api/users", json={"username": "BadEmail", "email": "bad", "password": "password123"}).status_code
        == 400
    )
    assert (
        client.post(
            "/api/users", json={"username": "Dup", "email": "ana@ejemplo.com", "password": "password123"}
        ).status_code
        == 409
    )

    # Non-unique display names are allowed
    c1 = client.post("/api/users", json={"username": "Carlos", "email": "c1@ejemplo.com", "password": "password123"})
    c2 = client.post("/api/users", json={"username": "Carlos", "email": "c2@ejemplo.com", "password": "password123"})
    assert c1.status_code == 201 and c2.status_code == 201


def test_login_bearer_cookie_logout_and_password_reset(
    app: FastAPI,
    client: TestClient,
) -> None:
    """Verify Bearer & cookie auth, invalid Bearer precedence, logout, and password reset."""
    ana = register_user(client, "Ana", "ana@ejemplo.com", "passwordAna123")
    login_resp = client.post("/api/auth/login", json={"email": "ANA@ejemplo.com", "password": "passwordAna123"})
    assert login_resp.status_code == 200
    token = login_resp.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Cookie session works on client
    assert client.get("/api/auth/me").status_code == 200
    assert client.get("/api/auth/me").json()["email"] == "ana@ejemplo.com"

    # Invalid Bearer header is rejected even if cookie is set
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer invalid"}).status_code == 401

    # Logout clears cookie session
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/auth/me").status_code == 401

    # Bearer header still works independently
    assert client.get("/api/auth/me", headers=headers).status_code == 200

    # Wrong password / unknown email -> 401
    assert client.post("/api/auth/login", json={"email": "ana@ejemplo.com", "password": "wrong"}).status_code == 401
    assert (
        client.post("/api/auth/login", json={"email": "nobody@ejemplo.com", "password": "password123"}).status_code
        == 401
    )

    # Forgot password never leaks token
    forgot = client.post("/api/auth/forgot-password", json={"email": "ana@ejemplo.com"})
    assert forgot.status_code == 200
    assert forgot.json()["ok"] is True
    assert "token" not in forgot.json()

    with app.state.session_factory() as s:
        db_user = s.get(User, ana["id"])
        assert db_user is not None
        reset_token = create_reset_token(
            ana["id"],
            app.state.settings.resolved_secret_key(),
            token_version=db_user.token_version,
            hashed_password=db_user.hashed_password,
        )
    assert client.post("/api/auth/reset-password", json={"token": reset_token, "password": "short"}).status_code == 400
    assert client.post("/api/auth/reset-password", json={"token": "bad", "password": "newsecret456"}).status_code == 400
    assert (
        client.post("/api/auth/reset-password", json={"token": reset_token, "password": "newsecret456"}).status_code
        == 200
    )

    assert (
        client.post("/api/auth/login", json={"email": "ana@ejemplo.com", "password": "passwordAna123"}).status_code
        == 401
    )
    assert (
        client.post("/api/auth/login", json={"email": "ana@ejemplo.com", "password": "newsecret456"}).status_code == 200
    )


def test_user_self_guards_and_account_anonymization(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify self-only guards (403), last-owner block (409), and full anonymization."""
    ana = register_user(client, "Ana", "ana@ejemplo.com")
    bea = register_user(client, "Bea", "bea@ejemplo.com")
    ana_headers = auth_headers(client, "ana@ejemplo.com")
    bea_headers = auth_headers(client, "bea@ejemplo.com")

    # Self-only guards
    assert client.patch(f"/api/users/{bea['id']}", json={"username": "Hack"}, headers=ana_headers).status_code == 403
    assert client.delete(f"/api/users/{bea['id']}", headers=ana_headers).status_code == 403
    assert client.patch("/api/users/999", json={"username": "X"}, headers=ana_headers).status_code == 404

    # Update own profile & email conflict
    assert (
        client.patch(f"/api/users/{ana['id']}", json={"username": "Ana María"}, headers=ana_headers).json()["username"]
        == "Ana María"
    )
    assert (
        client.patch(
            f"/api/users/{bea['id']}",
            json={"email": "ANA@ejemplo.com", "current_password": "password123"},
            headers=bea_headers,
        ).status_code
        == 409
    )

    # Create restaurant + linked customer profile
    rest = client.post(f"/api/users/{ana['id']}/restaurants", json={"name": "Casa Ana"}, headers=ana_headers).json()
    table = client.post(
        f"/api/restaurants/{rest['id']}/tables", json={"name": "M1", "capacity": 4}, headers=ana_headers
    ).json()
    dish = client.post(
        f"/api/restaurants/{rest['id']}/menu", json={"name": "Pan", "price": "2.00"}, headers=ana_headers
    ).json()
    order = client.post(
        f"/api/tables/{table['id']}/orders",
        json={"items": [{"item_id": dish["id"], "quantity": 1}]},
        headers=ana_headers,
    ).json()

    customer = Customer(name="Ana Cliente", user_id=ana["id"])
    db_session.add(customer)
    db_session.commit()
    customer_id = customer.id

    # Sole owner cannot delete account
    blocked = client.delete(f"/api/users/{ana['id']}", headers=ana_headers)
    assert blocked.status_code == 409
    assert "único propietario" in blocked.json()["error"]

    # Add Bea as second owner -> Ana can delete her account
    db_ana = db_session.get(User, ana["id"])
    db_bea = db_session.get(User, bea["id"])
    db_rest = db_session.get(Restaurant, rest["id"])
    assert db_ana and db_bea and db_rest
    add_member(db_session, db_bea, db_rest, "owner", assigned_by=db_ana)
    db_session.commit()

    deleted = client.delete(f"/api/users/{ana['id']}", headers=ana_headers)
    assert deleted.status_code == 200 and deleted.json() == {"deleted": True}

    # Bearer token is immediately invalid
    assert client.get("/api/auth/me", headers=ana_headers).status_code == 401
    assert client.get(f"/api/users/{ana['id']}", headers=bea_headers).status_code == 404

    db_session.expire_all()
    gone = db_session.get(User, ana["id"])
    assert gone is not None
    assert gone.username == "Usuario eliminado"
    assert gone.email is None
    assert gone.hashed_password is None
    assert gone.is_active is False
    assert gone.deleted_at is not None

    # Linked customer anonymized, memberships ended, orders preserve author
    db_cust = db_session.get(Customer, customer_id)
    assert db_cust is not None and db_cust.name == "Cliente eliminado"
    db_order = db_session.get(Order, order["id"])
    assert db_order is not None and db_order.user_id == ana["id"]
    memberships = db_session.query(Membership).filter_by(user_id=ana["id"]).all()
    assert all(m.ended_at is not None for m in memberships)

    # Re-registering with same email creates a brand new user ID
    re_reg = register_user(client, "Ana Nueva", "ana@ejemplo.com")
    assert re_reg["id"] != ana["id"]
    assert Role is not None
