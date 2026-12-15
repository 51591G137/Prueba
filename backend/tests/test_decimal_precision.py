"""Tests for P0.4 exact Decimal arithmetic and canonical 2-decimal JSON serialization."""

from decimal import Decimal

from fastapi.testclient import TestClient

from tests.conftest import auth_headers, register_user


def test_decimal_precision_no_float_drift(client: TestClient) -> None:
    """Verify IEEE-754 float traps (0.10 + 0.20, 3 * 3.33, 3 * 19.99) compute and serialize exact Decimals."""
    ana = register_user(client, "Ana", "ana@dec.com")
    h = auth_headers(client, "ana@dec.com")
    rest = client.post(f"/api/users/{ana['id']}/restaurants", json={"name": "R"}, headers=h).json()
    table = client.post(f"/api/restaurants/{rest['id']}/tables", json={"name": "M1", "capacity": 4}, headers=h).json()

    i1 = client.post(f"/api/restaurants/{rest['id']}/menu", json={"name": "A", "price": "0.10"}, headers=h).json()
    i2 = client.post(f"/api/restaurants/{rest['id']}/menu", json={"name": "B", "price": "0.20"}, headers=h).json()
    i3 = client.post(f"/api/restaurants/{rest['id']}/menu", json={"name": "C", "price": "3.33"}, headers=h).json()
    i4 = client.post(f"/api/restaurants/{rest['id']}/menu", json={"name": "D", "price": "19.99"}, headers=h).json()

    assert i1["price"] == "0.10"
    assert i2["price"] == "0.20"

    order = client.post(
        f"/api/tables/{table['id']}/orders",
        json={
            "items": [
                {"item_id": i1["id"], "quantity": 1},
                {"item_id": i2["id"], "quantity": 1},
                {"item_id": i3["id"], "quantity": 3},
                {"item_id": i4["id"], "quantity": 3},
            ]
        },
        headers=h,
    ).json()

    # Exact: 0.10 + 0.20 + 9.99 + 59.97 = 70.26
    assert order["lines"][0]["subtotal"] == "0.10"
    assert order["lines"][1]["subtotal"] == "0.20"
    assert order["lines"][2]["subtotal"] == "9.99"
    assert order["lines"][3]["subtotal"] == "59.97"
    assert order["total"] == "70.26"

    bill = client.post(f"/api/tables/{table['id']}/bills", json={}, headers=h).json()
    assert bill["total"] == "70.26"
    assert Decimal(bill["total"]) == Decimal("70.26")
    assert all(isinstance(line["subtotal"], str) for line in bill["lines"])
