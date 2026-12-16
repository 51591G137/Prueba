"""Tests for menu items (archiving, restoring, partial unique) and payment methods."""

from datetime import date, time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import app.menu.service as menu_service
from app.menu.models import Item, ItemCategory, MenuSchedule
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


def test_categories_restore_availability_schedules_and_sections(
    app: FastAPI,
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify category archive/restore preserving links, category availability, schedules, and /menu/sections."""
    ana = register_user(client, "Ana", "ana@cat.com")
    h = auth_headers(client, "ana@cat.com")
    rest = client.post(f"/api/users/{ana['id']}/restaurants", json={"name": "Casa Sol"}, headers=h).json()
    rid = rest["id"]
    table = client.post(f"/api/restaurants/{rid}/tables", json={"name": "M1", "capacity": 4}, headers=h).json()

    # Create categories with duplicate-name & auth checks
    c_des = client.post(
        f"/api/restaurants/{rid}/categories",
        json={"name": "  Desayunos ", "position": 1},
        headers=h,
    )
    assert c_des.status_code == 201
    d_id = c_des.json()["id"]
    assert c_des.json()["name"] == "Desayunos"
    assert c_des.json()["visible_now"] is True
    assert client.post(f"/api/restaurants/{rid}/categories", json={"name": "DESAYUNOS"}, headers=h).status_code == 409

    c_prin = client.post(f"/api/restaurants/{rid}/categories", json={"name": "Principales", "position": 2}, headers=h)
    p_id = c_prin.json()["id"]
    c_beb = client.post(f"/api/restaurants/{rid}/categories", json={"name": "Bebidas", "position": 3}, headers=h)
    b_id = c_beb.json()["id"]
    c_hid = client.post(
        f"/api/restaurants/{rid}/categories",
        json={"name": "Oculta", "position": 4, "visible_menu": False},
        headers=h,
    )
    assert c_hid.status_code == 201

    anon = TestClient(app)
    assert anon.get(f"/api/restaurants/{rid}/categories?archived=1").status_code == 401
    assert client.get(f"/api/categories/{d_id}", headers=h).json()["name"] == "Desayunos"

    # Rich item-category links & preservation of kept attributes
    tostada = client.post(f"/api/restaurants/{rid}/menu", json={"name": "Tostada", "price": "2.50"}, headers=h).json()
    tortilla = client.post(f"/api/restaurants/{rid}/menu", json={"name": "Tortilla", "price": "4.00"}, headers=h).json()
    agua = client.post(f"/api/restaurants/{rid}/menu", json={"name": "Agua", "price": "1.50"}, headers=h).json()
    secreto = client.post(f"/api/restaurants/{rid}/menu", json={"name": "Secreto", "price": "9.00"}, headers=h).json()
    suelto = client.post(f"/api/restaurants/{rid}/menu", json={"name": "Suelto", "price": "5.00"}, headers=h).json()

    r_put = client.put(
        f"/api/menu/{tortilla['id']}/categories",
        json={"categories": [{"category_id": d_id, "position": 2, "visible_menu": True}, p_id]},
        headers=h,
    )
    assert r_put.status_code == 200 and r_put.json()["category_ids"] == [d_id, p_id]
    client.put(
        f"/api/menu/{tostada['id']}/categories",
        json={"categories": [{"category_id": d_id, "position": 0}]},
        headers=h,
    )
    client.put(f"/api/menu/{agua['id']}/categories", json={"categories": [b_id]}, headers=h)
    client.put(
        f"/api/menu/{secreto['id']}/categories",
        json={"categories": [{"category_id": p_id, "visible_menu": False}]},
        headers=h,
    )

    # Category-driven dish availability (active=False category blocks single-category dish)
    client.patch(f"/api/categories/{b_id}", json={"active": False}, headers=h)
    menu_by_name = {i["name"]: i for i in client.get(f"/api/restaurants/{rid}/menu").json()}
    assert menu_by_name["Agua"]["available"] is False and menu_by_name["Agua"]["active"] is True
    assert menu_by_name["Tortilla"]["available"] is True
    assert (
        client.post(
            f"/api/tables/{table['id']}/orders",
            json={"items": [{"item_id": agua["id"], "quantity": 1}]},
            headers=h,
        ).status_code
        == 409
    )

    # Archiving category preserves ItemCategory rows & unblocks dish; restoring brings links back
    assert client.delete(f"/api/categories/{b_id}", headers=h).status_code == 200
    assert (
        db_session.query(ItemCategory).filter_by(category_id=b_id, item_id=agua["id"]).count() == 1
    )  # link preserved!
    assert client.get(f"/api/menu/{agua['id']}", headers=h).json()["available"] is True
    archived_cats = client.get(f"/api/restaurants/{rid}/categories?archived=1", headers=h).json()
    assert [c["id"] for c in archived_cats] == [b_id] and archived_cats[0]["archived"] is True

    restored_cat = client.post(f"/api/categories/{b_id}/restore", headers=h)
    assert restored_cat.status_code == 200 and restored_cat.json()["item_ids"] == [agua["id"]]
    # Still active=False on Bebidas, so Agua becomes unavailable again
    assert client.get(f"/api/menu/{agua['id']}", headers=h).json()["available"] is False

    # Schedules & simulated local clock
    monday = date(2099, 5, 4)  # weekday 0
    saturday = date(2099, 5, 9)  # weekday 5

    def at(day: date, hour: int, minute: int = 0) -> None:
        monkeypatch.setattr(menu_service, "local_now", lambda _r: (day, time(hour, minute)))

    r_sched = client.put(
        f"/api/categories/{d_id}/schedules",
        json={"schedules": [{"days": [0, 1, 2, 3, 4], "starts_at": "08:00", "ends_at": "11:00"}]},
        headers=h,
    )
    assert r_sched.status_code == 200 and r_sched.json()["schedules"][0]["days"] == [0, 1, 2, 3, 4]
    assert db_session.query(MenuSchedule).filter_by(category_id=d_id).count() == 1

    # Invalid schedule payloads rejected cleanly
    assert (
        client.put(
            f"/api/categories/{d_id}/schedules",
            json={"schedules": [{"days": [0], "starts_at": "12:00", "ends_at": "10:00"}]},
            headers=h,
        ).status_code
        == 400
    )
    assert (
        client.put(
            f"/api/categories/{d_id}/schedules",
            json={"schedules": [{"days": [True]}]},
            headers=h,
        ).status_code
        == 400
    )

    # At Monday 09:30 -> Desayunos visible
    at(monday, 9, 30)
    sections_am = anon.get(f"/api/restaurants/{rid}/menu/sections").json()
    assert sections_am["timezone"] == "Europe/Madrid"
    assert [s["name"] for s in sections_am["sections"]] == ["Desayunos", "Principales", "Bebidas", "Otros"]
    by_sec = {s["name"]: s for s in sections_am["sections"]}
    assert [i["name"] for i in by_sec["Desayunos"]["items"]] == ["Tostada", "Tortilla"]
    assert [i["name"] for i in by_sec["Principales"]["items"]] == ["Tortilla"]  # Secreto hidden in Principales
    assert by_sec["Bebidas"]["available"] is False and by_sec["Bebidas"]["items"][0]["available"] is False
    assert [i["name"] for i in by_sec["Otros"]["items"]] == [suelto["name"]]

    # At Monday 11:00 (exclusive end) or Saturday 09:30 -> Desayunos hidden, yet staff can still order Tostada
    at(monday, 11, 0)
    assert "Desayunos" not in [s["name"] for s in anon.get(f"/api/restaurants/{rid}/menu/sections").json()["sections"]]
    at(saturday, 9, 30)
    assert "Desayunos" not in [s["name"] for s in anon.get(f"/api/restaurants/{rid}/menu/sections").json()["sections"]]
    assert (
        client.post(
            f"/api/tables/{table['id']}/orders",
            json={"items": [{"item_id": tostada["id"], "quantity": 1}]},
            headers=h,
        ).status_code
        == 201
    )
