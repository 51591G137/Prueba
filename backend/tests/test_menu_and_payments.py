"""Tests for menu items (archiving, restoring, partial unique) and payment methods."""

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.menu.models import Item
from tests.conftest import auth_headers, register_user


def test_menu_crud_archive_restore_and_partial_unique(
    app: FastAPI,
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify menu pricing, availability, archiving, restoration, and partial unique index."""
    ana = register_user(client, "Ana", "ana@m.com")
    h = auth_headers(client, "ana@m.com")
    rest = client.post(f"/api/users/{ana['id']}/restaurants", json={"name": "R"}, headers=h).json()
    table = client.post(f"/api/restaurants/{rest['id']}/tables", json={"name": "M1", "capacity": 4}, headers=h).json()

    created = client.post(
        f"/api/restaurants/{rest['id']}/menu",
        json={"name": "Tortilla", "price": "12,50", "description": "De patata"},
        headers=h,
    )
    assert created.status_code == 201
    tortilla = created.json()
    assert tortilla["price"] == "12.50"
    assert tortilla["active"] is True

    # Validation & duplicates
    assert (
        client.post(f"/api/restaurants/{rest['id']}/menu", json={"name": "Bad", "price": -1}, headers=h).status_code
        == 400
    )
    assert (
        client.post(f"/api/restaurants/{rest['id']}/menu", json={"name": "Bad", "price": "abc"}, headers=h).status_code
        == 400
    )
    assert (
        client.post(f"/api/restaurants/{rest['id']}/menu", json={"name": "", "price": "1.00"}, headers=h).status_code
        == 400
    )
    assert (
        client.post(
            f"/api/restaurants/{rest['id']}/menu", json={"name": "TORTILLA", "price": "1.00"}, headers=h
        ).status_code
        == 409
    )

    # Unavailable item cannot be ordered
    client.patch(f"/api/menu/{tortilla['id']}", json={"active": False}, headers=h)
    assert (
        client.post(
            f"/api/tables/{table['id']}/orders", json={"items": [{"item_id": tortilla["id"], "quantity": 1}]}, headers=h
        ).status_code
        == 409
    )
    client.patch(f"/api/menu/{tortilla['id']}", json={"active": True}, headers=h)

    # Cannot archive item with open unpaid order line
    order = client.post(
        f"/api/tables/{table['id']}/orders", json={"items": [{"item_id": tortilla["id"], "quantity": 1}]}, headers=h
    ).json()
    assert client.delete(f"/api/menu/{tortilla['id']}", headers=h).status_code == 409
    client.post(f"/api/orders/{order['id']}/cancel", headers=h)

    # Archive & list archived
    assert client.delete(f"/api/menu/{tortilla['id']}", headers=h).status_code == 200
    assert client.get(f"/api/menu/{tortilla['id']}", headers=h).status_code == 404
    anon = TestClient(app)
    assert anon.get(f"/api/restaurants/{rest['id']}/menu?archived=1").status_code == 401
    archived = client.get(f"/api/restaurants/{rest['id']}/menu?archived=1", headers=h).json()
    assert [i["id"] for i in archived] == [tortilla["id"]]
    assert archived[0]["archived"] is True

    # Recreate with same name -> new ID; cannot restore while active clash exists
    new_tortilla = client.post(
        f"/api/restaurants/{rest['id']}/menu", json={"name": "Tortilla", "price": "11.00"}, headers=h
    ).json()
    assert new_tortilla["id"] != tortilla["id"]
    assert client.post(f"/api/menu/{tortilla['id']}/restore", headers=h).status_code == 409

    client.delete(f"/api/menu/{new_tortilla['id']}", headers=h)
    restored = client.post(f"/api/menu/{tortilla['id']}/restore", headers=h)
    assert restored.status_code == 200 and restored.json()["id"] == tortilla["id"]
    assert client.post(f"/api/menu/{tortilla['id']}/restore", headers=h).status_code == 404

    # DB partial unique index rejects direct duplicate active insert
    db_session.add(Item(restaurant_id=rest["id"], name="Tortilla", price=1))
    try:
        db_session.commit()
        duplicated = True
    except IntegrityError:
        db_session.rollback()
        duplicated = False
    assert not duplicated


def test_payment_methods_crud_and_archiving(client: TestClient) -> None:
    """Verify payment method uniqueness, archiving, and recreation."""
    ana = register_user(client, "Ana", "ana@pm.com")
    h = auth_headers(client, "ana@pm.com")
    rest = client.post(f"/api/users/{ana['id']}/restaurants", json={"name": "R"}, headers=h).json()

    cash = client.post(f"/api/restaurants/{rest['id']}/payment-methods", json={"name": "Efectivo"}, headers=h)
    assert cash.status_code == 201
    assert (
        client.post(f"/api/restaurants/{rest['id']}/payment-methods", json={"name": "EFECTIVO"}, headers=h).status_code
        == 409
    )
    assert (
        client.post(f"/api/restaurants/{rest['id']}/payment-methods", json={"name": ""}, headers=h).status_code == 400
    )

    card = client.post(f"/api/restaurants/{rest['id']}/payment-methods", json={"name": "Tarjeta"}, headers=h).json()
    assert [m["name"] for m in client.get(f"/api/restaurants/{rest['id']}/payment-methods", headers=h).json()] == [
        "Efectivo",
        "Tarjeta",
    ]

    assert client.delete(f"/api/payment-methods/{card['id']}", headers=h).status_code == 200
    assert client.delete(f"/api/payment-methods/{card['id']}", headers=h).status_code == 404
    assert [m["name"] for m in client.get(f"/api/restaurants/{rest['id']}/payment-methods", headers=h).json()] == [
        "Efectivo"
    ]
    assert (
        client.post(f"/api/restaurants/{rest['id']}/payment-methods", json={"name": "Tarjeta"}, headers=h).status_code
        == 201
    )
