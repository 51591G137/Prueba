"""Tests for orders, dish status derivation, split billing, and voiding."""

from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.billing.models import Bill, BillItem
from app.orders.models import Order, OrderItem
from tests.conftest import auth_headers, register_user


def _world(client: TestClient) -> dict[str, Any]:
    ana = register_user(client, "Ana", "ana@ob.com")
    h = auth_headers(client, "ana@ob.com")
    rest = client.post(f"/api/users/{ana['id']}/restaurants", json={"name": "R"}, headers=h).json()
    t1 = client.post(f"/api/restaurants/{rest['id']}/tables", json={"name": "M1", "capacity": 4}, headers=h).json()
    t2 = client.post(f"/api/restaurants/{rest['id']}/tables", json={"name": "M2", "capacity": 4}, headers=h).json()
    cana = client.post(f"/api/restaurants/{rest['id']}/menu", json={"name": "Caña", "price": "2.50"}, headers=h).json()
    paella = client.post(
        f"/api/restaurants/{rest['id']}/menu", json={"name": "Paella", "price": "14.00"}, headers=h
    ).json()
    method = client.post(f"/api/restaurants/{rest['id']}/payment-methods", json={"name": "Efectivo"}, headers=h).json()
    return {"h": h, "rest": rest, "t1": t1, "t2": t2, "cana": cana, "paella": paella, "method": method}


def test_orders_lifecycle_price_snapshots_and_atomic_rollback(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify order creation, line merging, price snapshot immutability, status derivation, and rollback."""
    w = _world(client)
    h = w["h"]
    t1 = w["t1"]
    t2 = w["t2"]
    cana = w["cana"]
    paella = w["paella"]

    r = client.post(
        f"/api/tables/{t1['id']}/orders",
        json={
            "items": [
                {"item_id": cana["id"], "quantity": 3},
                {"item_id": paella["id"], "quantity": 1, "notes": "sin marisco"},
            ],
            "requests": "Junto a la ventana",
        },
        headers=h,
    )
    assert r.status_code == 201
    o1 = r.json()
    assert o1["total"] == "21.50"
    assert o1["status"] == "pedido"
    assert o1["lines"][0]["unit_price"] == "2.50"
    assert o1["lines"][1]["notes"] == "sin marisco"

    # Changing menu price does not affect existing order; adding creates new line
    client.patch(f"/api/menu/{cana['id']}", json={"price": "3.00"}, headers=h)
    o1 = client.patch(
        f"/api/orders/{o1['id']}",
        json={"add": [{"item_id": cana["id"], "quantity": 1}]},
        headers=h,
    ).json()
    assert len(o1["lines"]) == 3
    assert o1["lines"][2]["unit_price"] == "3.00"
    assert o1["total"] == "24.50"

    # Adding same item at same price & still 'pedido' merges quantity
    o1 = client.patch(
        f"/api/orders/{o1['id']}",
        json={"add": [{"item_id": cana["id"], "quantity": 1}]},
        headers=h,
    ).json()
    assert len(o1["lines"]) == 3 and o1["lines"][2]["quantity"] == 2
    assert o1["total"] == "27.50"

    # Status derivation
    l0, l1, l2 = [line["id"] for line in o1["lines"]]
    client.patch(f"/api/order-items/{l1}", json={"status": "en_preparacion"}, headers=h)
    client.patch(f"/api/order-items/{l0}", json={"status": "listo_para_servir"}, headers=h)
    client.patch(f"/api/order-items/{l2}", json={"status": "listo_para_servir"}, headers=h)
    assert client.get(f"/api/orders/{o1['id']}", headers=h).json()["status"] == "en_preparacion"

    # Lower quantity & quantity=0 cancels line
    assert client.patch(f"/api/order-items/{l0}", json={"quantity": 5}, headers=h).status_code == 400
    assert client.patch(f"/api/order-items/{l0}", json={"quantity": 2}, headers=h).json()["total"] == "25.00"
    assert (
        client.patch(f"/api/order-items/{l2}", json={"quantity": 0}, headers=h).json()["lines"][2]["status"]
        == "cancelado"
    )
    assert client.patch(f"/api/order-items/{l2}", json={"status": "pedido"}, headers=h).status_code == 409

    # All-or-nothing rollback on failed PATCH
    before = client.get(f"/api/orders/{o1['id']}", headers=h).json()
    failed = client.patch(
        f"/api/orders/{o1['id']}",
        json={"lines": [{"id": l0, "quantity": 1}], "add": [{"item_id": 99999, "quantity": 1}]},
        headers=h,
    )
    assert failed.status_code == 404
    assert client.get(f"/api/orders/{o1['id']}", headers=h).json() == before

    # Cancel full order preserves DB rows
    o2 = client.post(
        f"/api/tables/{t2['id']}/orders", json={"items": [{"item_id": cana["id"], "quantity": 1}]}, headers=h
    ).json()
    cancelled = client.post(f"/api/orders/{o2['id']}/cancel", headers=h)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelada"
    assert cancelled.json()["total"] == "0.00"
    assert client.post(f"/api/orders/{o2['id']}/cancel", headers=h).status_code == 409
    assert db_session.get(Order, o2["id"]) is not None
    assert db_session.query(OrderItem).filter_by(order_id=o2["id"]).count() == 1


def test_split_billing_payment_and_void_flow(client: TestClient, db_session: Session) -> None:
    """Verify item-by-item split billing, voiding, paying, and table status release."""
    w = _world(client)
    h = w["h"]
    rest = w["rest"]
    t1 = w["t1"]
    cana = w["cana"]
    paella = w["paella"]
    method = w["method"]

    o = client.post(
        f"/api/tables/{t1['id']}/orders",
        json={"items": [{"item_id": cana["id"], "quantity": 4}, {"item_id": paella["id"], "quantity": 2}]},
        headers=h,
    ).json()
    lc, lp = [line["id"] for line in o["lines"]]

    bill_a = client.post(
        f"/api/tables/{t1['id']}/bills",
        json={"items": [{"order_item_id": lc, "quantity": 3}]},
        headers=h,
    ).json()
    assert bill_a["total"] == "7.50"
    assert bill_a["lines"] == [
        {"name": "Caña", "unit_price": "2.50", "tax_rate": "10.00", "quantity": 3, "subtotal": "7.50"}
    ]

    # Cannot over-bill
    assert (
        client.post(
            f"/api/tables/{t1['id']}/bills",
            json={"items": [{"order_item_id": lc, "quantity": 2}]},
            headers=h,
        ).status_code
        == 409
    )

    # Split remaining line across second and third bills
    bill_b = client.post(
        f"/api/tables/{t1['id']}/bills",
        json={"items": [{"order_item_id": lp, "quantity": 1}, {"order_item_id": lc, "quantity": 1}]},
        headers=h,
    ).json()
    assert bill_b["total"] == "16.50"

    bill_c = client.post(f"/api/tables/{t1['id']}/bills", json={}, headers=h).json()
    assert bill_c["total"] == "14.00"
    assert client.post(f"/api/tables/{t1['id']}/bills", json={}, headers=h).status_code == 409

    # Voiding bill_a releases 3 canas back to unbilled
    void_a = client.post(f"/api/bills/{bill_a['id']}/void", headers=h).json()
    assert void_a["status"] == "anulada"
    assert db_session.query(BillItem).filter_by(bill_id=bill_a["id"]).count() == 1
    assert db_session.get(Bill, bill_a["id"]) is not None
    assert (
        client.post(f"/api/bills/{bill_a['id']}/pay", json={"payment_method_id": method["id"]}, headers=h).status_code
        == 409
    )

    # Pay bill_b and bill_c -> table still occupied until voided items are re-billed & paid
    assert (
        client.post(f"/api/bills/{bill_b['id']}/pay", json={"payment_method_id": method["id"]}, headers=h).json()[
            "status"
        ]
        == "pagada"
    )
    assert client.post(f"/api/bills/{bill_b['id']}/void", headers=h).status_code == 409
    client.post(f"/api/bills/{bill_c['id']}/pay", json={"payment_method_id": method["id"]}, headers=h)
    assert client.get(f"/api/tables/{t1['id']}", headers=h).json()["status"] == "ocupada"

    bill_d = client.post(f"/api/tables/{t1['id']}/bills", json={}, headers=h).json()
    assert bill_d["total"] == "7.50"
    client.post(f"/api/bills/{bill_d['id']}/pay", json={"payment_method_id": method["id"]}, headers=h)
    assert client.get(f"/api/tables/{t1['id']}", headers=h).json()["status"] == "libre"

    history = client.get(f"/api/restaurants/{rest['id']}/bills", headers=h).json()
    assert [b["id"] for b in history] == sorted([bill_a["id"], bill_b["id"], bill_c["id"], bill_d["id"]], reverse=True)
