"""Tests for P0.2 (token-derived acting user) and P0.3 (multi-tenancy & RBAC)."""

from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.access.service import add_member
from app.restaurants.models import Restaurant
from app.users.models import User
from tests.conftest import auth_headers, register_user


def _setup_world(client: TestClient, db_session: Session) -> dict[str, Any]:
    owner = register_user(client, "Owner", "owner@r1.com")
    manager = register_user(client, "Manager", "manager@r1.com")
    waiter1 = register_user(client, "Waiter1", "w1@r1.com")
    waiter2 = register_user(client, "Waiter2", "w2@r1.com")
    cook = register_user(client, "Cook", "cook@r1.com")
    outsider = register_user(client, "Outsider", "outsider@r2.com")

    owner_h = auth_headers(client, "owner@r1.com")
    rest = client.post(
        f"/api/users/{owner['id']}/restaurants",
        json={"name": "Restaurante Uno"},
        headers=owner_h,
    ).json()

    db_owner = db_session.get(User, owner["id"])
    db_rest = db_session.get(Restaurant, rest["id"])
    assert db_owner and db_rest
    for uid, role in (
        (manager["id"], "manager"),
        (waiter1["id"], "waiter"),
        (waiter2["id"], "waiter"),
        (cook["id"], "cook"),
    ):
        member = db_session.get(User, uid)
        assert member is not None
        add_member(db_session, member, db_rest, role, assigned_by=db_owner)
    db_session.commit()

    table = client.post(
        f"/api/restaurants/{rest['id']}/tables",
        json={"name": "M1", "capacity": 4},
        headers=owner_h,
    ).json()
    item = client.post(
        f"/api/restaurants/{rest['id']}/menu",
        json={"name": "Tortilla", "price": "10.00"},
        headers=owner_h,
    ).json()
    method = client.post(
        f"/api/restaurants/{rest['id']}/payment-methods",
        json={"name": "Efectivo"},
        headers=owner_h,
    ).json()

    return {
        "rest": rest,
        "table": table,
        "item": item,
        "method": method,
        "owner": (owner, owner_h),
        "manager": (manager, auth_headers(client, "manager@r1.com")),
        "waiter1": (waiter1, auth_headers(client, "w1@r1.com")),
        "waiter2": (waiter2, auth_headers(client, "w2@r1.com")),
        "cook": (cook, auth_headers(client, "cook@r1.com")),
        "outsider": (outsider, auth_headers(client, "outsider@r2.com")),
    }


def test_p02_acting_user_derived_from_token_and_spoofed_user_id_ignored(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify orders and bills work without user_id and ignore spoofed user_id in JSON body."""
    w = _setup_world(client, db_session)
    table = w["table"]
    item = w["item"]
    waiter1, w1_h = w["waiter1"]
    owner, owner_h = w["owner"]

    # Create order WITHOUT user_id, and with spoofed user_id of owner
    order_resp = client.post(
        f"/api/tables/{table['id']}/orders",
        json={"user_id": owner["id"], "items": [{"item_id": item["id"], "quantity": 2}]},
        headers=w1_h,
    )
    assert order_resp.status_code == 201
    order = order_resp.json()
    assert order["user_id"] == waiter1["id"]

    # Issue bill WITHOUT user_id and with spoofed user_id
    bill_resp = client.post(
        f"/api/tables/{table['id']}/bills",
        json={"user_id": owner["id"]},
        headers=w1_h,
    )
    assert bill_resp.status_code == 201
    bill = bill_resp.json()
    assert bill["user_id"] == waiter1["id"]

    # Void bill WITHOUT body or with spoofed user_id
    void_resp = client.post(
        f"/api/bills/{bill['id']}/void",
        json={"user_id": waiter1["id"]},
        headers=owner_h,
    )
    assert void_resp.status_code == 200
    assert void_resp.json()["status"] == "anulada"


def test_p03_cross_tenant_isolation_and_role_privilege_matrix(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify cross-tenant 403 isolation and role permissions across owner/manager/waiter/cook."""
    w = _setup_world(client, db_session)
    rest = w["rest"]
    table = w["table"]
    item = w["item"]
    method = w["method"]
    owner, owner_h = w["owner"]
    _, mgr_h = w["manager"]
    _, w1_h = w["waiter1"]
    _, w2_h = w["waiter2"]
    _, cook_h = w["cook"]
    outsider, out_h = w["outsider"]

    # Outsider gets 403 on every staff route of Restaurant 1
    assert client.get(f"/api/users/{owner['id']}/restaurants", headers=out_h).status_code == 403
    assert client.post(f"/api/users/{owner['id']}/restaurants", json={"name": "X"}, headers=out_h).status_code == 403
    assert client.patch(f"/api/restaurants/{rest['id']}", json={"name": "X"}, headers=out_h).status_code == 403
    assert client.get(f"/api/tables/{table['id']}", headers=out_h).status_code == 403
    assert (
        client.post(
            f"/api/restaurants/{rest['id']}/tables", json={"name": "T2", "capacity": 2}, headers=out_h
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/restaurants/{rest['id']}/menu", json={"name": "X", "price": "1.00"}, headers=out_h
        ).status_code
        == 403
    )
    assert client.get(f"/api/restaurants/{rest['id']}/menu?archived=1", headers=out_h).status_code == 403
    assert client.get(f"/api/restaurants/{rest['id']}/bills", headers=out_h).status_code == 403
    assert client.get(f"/api/restaurants/{rest['id']}/reservations?date=2099-05-01", headers=out_h).status_code == 403

    # Manager cannot edit/delete restaurant (only owner), but can manage menu/tables/reservations
    assert client.patch(f"/api/restaurants/{rest['id']}", json={"name": "Mgr"}, headers=mgr_h).status_code == 403
    assert client.delete(f"/api/restaurants/{rest['id']}", headers=mgr_h).status_code == 403
    assert (
        client.post(
            f"/api/restaurants/{rest['id']}/tables", json={"name": "M2", "capacity": 2}, headers=mgr_h
        ).status_code
        == 201
    )

    # Waiter1 creates an order; Waiter2 cannot edit Waiter1's order (orders.edit_own only)
    order = client.post(
        f"/api/tables/{table['id']}/orders",
        json={"items": [{"item_id": item["id"], "quantity": 2}]},
        headers=w1_h,
    ).json()
    line_id = order["lines"][0]["id"]
    assert client.patch(f"/api/orders/{order['id']}", json={"requests": "Mine"}, headers=w1_h).status_code == 200
    assert client.patch(f"/api/orders/{order['id']}", json={"requests": "Not mine"}, headers=w2_h).status_code == 403

    # Waiter cannot cancel orders/items, manage menu/tables, or view bill history
    assert client.post(f"/api/orders/{order['id']}/cancel", headers=w1_h).status_code == 403
    assert client.patch(f"/api/order-items/{line_id}", json={"quantity": 0}, headers=w1_h).status_code == 403
    assert (
        client.post(
            f"/api/restaurants/{rest['id']}/menu", json={"name": "Nope", "price": "5.00"}, headers=w1_h
        ).status_code
        == 403
    )
    assert client.get(f"/api/restaurants/{rest['id']}/bills", headers=w1_h).status_code == 403

    # Cook can view orders and update dish status, but cannot create/cancel orders or pay/void bills
    assert client.get(f"/api/tables/{table['id']}/orders", headers=cook_h).status_code == 200
    assert (
        client.patch(f"/api/order-items/{line_id}", json={"status": "en_preparacion"}, headers=cook_h).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/tables/{table['id']}/orders",
            json={"items": [{"item_id": item["id"], "quantity": 1}]},
            headers=cook_h,
        ).status_code
        == 403
    )

    # Waiter issues & pays bill, cannot void bill
    bill = client.post(f"/api/tables/{table['id']}/bills", json={}, headers=w1_h).json()
    assert client.post(f"/api/bills/{bill['id']}/void", headers=w1_h).status_code == 403
    assert (
        client.post(
            f"/api/bills/{bill['id']}/pay", json={"payment_method_id": method["id"]}, headers=cook_h
        ).status_code
        == 403
    )
    assert (
        client.post(f"/api/bills/{bill['id']}/pay", json={"payment_method_id": method["id"]}, headers=w1_h).status_code
        == 200
    )

    # Manager can view bill history
    assert client.get(f"/api/restaurants/{rest['id']}/bills", headers=mgr_h).status_code == 200
    # Cook can read active payment methods
    assert client.get(f"/api/restaurants/{rest['id']}/payment-methods", headers=cook_h).status_code == 200
    _ = outsider


def test_kitchen_only_scoping_and_billed_edit_own_guard(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify cook kitchen_only filtering/403/404 and waiter edit_own blocked once any unit is billed."""
    w = _setup_world(client, db_session)
    rest = w["rest"]
    table = w["table"]
    paella = w["item"]
    _, owner_h = w["owner"]
    _, mgr_h = w["manager"]
    _, w1_h = w["waiter1"]
    _, cook_h = w["cook"]

    agua = client.post(
        f"/api/restaurants/{rest['id']}/menu",
        json={"name": "Agua", "price": "1.50", "necesita_cocina": False},
        headers=owner_h,
    ).json()

    mixed = client.post(
        f"/api/tables/{table['id']}/orders",
        json={"items": [{"item_id": paella["id"], "quantity": 1}, {"item_id": agua["id"], "quantity": 2}]},
        headers=w1_h,
    ).json()
    drink_only = client.post(
        f"/api/tables/{table['id']}/orders",
        json={"items": [{"item_id": agua["id"], "quantity": 1}]},
        headers=w1_h,
    ).json()

    # Cook sees only kitchen lines and recomputed Decimal total; drink-only order returns 404
    seen_mixed = client.get(f"/api/orders/{mixed['id']}", headers=cook_h).json()
    assert [ln["name"] for ln in seen_mixed["lines"]] == ["Tortilla"]
    assert seen_mixed["total"] == "10.00"
    assert client.get(f"/api/orders/{drink_only['id']}", headers=cook_h).status_code == 404

    table_orders_cook = client.get(f"/api/tables/{table['id']}/orders", headers=cook_h).json()
    assert [o["id"] for o in table_orders_cook] == [mixed["id"]]

    # Cook cannot mutate drink lines or edit dish notes
    assert (
        client.patch(
            f"/api/order-items/{mixed['lines'][1]['id']}",
            json={"status": "servido"},
            headers=cook_h,
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/order-items/{mixed['lines'][0]['id']}",
            json={"notes": "sin sal"},
            headers=cook_h,
        ).status_code
        == 403
    )
    assert client.get(f"/api/restaurants/{rest['id']}/kitchen/items?station=barra", headers=cook_h).json() == []

    # Waiter can edit own unbilled order, but once any line is billed, edit_own is blocked (403)
    assert (
        client.patch(
            f"/api/orders/{mixed['id']}",
            json={"add": [{"item_id": agua["id"], "quantity": 1}]},
            headers=w1_h,
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/tables/{table['id']}/bills",
            json={"items": [{"order_item_id": mixed["lines"][0]["id"], "quantity": 1}]},
            headers=w1_h,
        ).status_code
        == 201
    )
    assert (
        client.patch(
            f"/api/orders/{mixed['id']}",
            json={"add": [{"item_id": agua["id"], "quantity": 1}]},
            headers=w1_h,
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/orders/{mixed['id']}",
            json={"add": [{"item_id": agua["id"], "quantity": 1}]},
            headers=mgr_h,
        ).status_code
        == 200
    )
