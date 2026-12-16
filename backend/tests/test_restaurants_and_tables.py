"""Tests for restaurant and table lifecycle, timezones, and archiving."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.access.models import Membership, Role
from app.reservations.models import Reservation
from app.restaurants.models import Restaurant
from app.tables.models import RestaurantTable
from tests.conftest import auth_headers, register_user


def test_restaurant_lifecycle_and_archiving(client: TestClient, db_session: Session) -> None:
    """Verify restaurant creation, owner assignment, timezone validation, and archiving."""
    ana = register_user(client, "Ana", "ana@r.com")
    h = auth_headers(client, "ana@r.com")

    r = client.post(
        f"/api/users/{ana['id']}/restaurants",
        json={"name": "  La Paella  ", "address": "Calle Mayor 1", "phone": "600123123"},
        headers=h,
    )
    assert r.status_code == 201
    rest = r.json()
    assert rest["name"] == "La Paella"
    assert rest["timezone"] == "Europe/Madrid"

    # Owner membership created atomically
    members = db_session.query(Membership).filter_by(restaurant_id=rest["id"]).all()
    assert len(members) == 1
    role = db_session.get(Role, members[0].role_id)
    assert role is not None and role.code == "owner"

    # Validation
    assert client.post(f"/api/users/{ana['id']}/restaurants", json={"name": ""}, headers=h).status_code == 400
    assert (
        client.post(
            f"/api/users/{ana['id']}/restaurants", json={"name": "X", "timezone": "Marte/Olimpo"}, headers=h
        ).status_code
        == 400
    )
    assert client.post("/api/users/999/restaurants", json={"name": "X"}, headers=h).status_code == 404

    canary = client.post(
        f"/api/users/{ana['id']}/restaurants",
        json={"name": "Canarias", "timezone": "Atlantic/Canary"},
        headers=h,
    ).json()
    assert canary["timezone"] == "Atlantic/Canary"

    # Update clears optional phone to None
    upd = client.patch(
        f"/api/restaurants/{rest['id']}",
        json={"name": "La Paella Nueva", "phone": "", "timezone": "Europe/Lisbon"},
        headers=h,
    )
    assert upd.status_code == 200
    assert upd.json()["phone"] is None
    assert upd.json()["timezone"] == "Europe/Lisbon"

    # Archive blocked when table occupied; succeeds after payment and cancels future reservations
    table = client.post(f"/api/restaurants/{rest['id']}/tables", json={"name": "M1", "capacity": 4}, headers=h).json()
    dish = client.post(f"/api/restaurants/{rest['id']}/menu", json={"name": "Caña", "price": "2.50"}, headers=h).json()
    method = client.post(f"/api/restaurants/{rest['id']}/payment-methods", json={"name": "Efectivo"}, headers=h).json()
    cust = client.post("/api/customers", json={"name": "Luis"}).json()
    res_future = client.post(
        "/api/reservations",
        json={"customer_id": cust["id"], "table_id": table["id"], "date": "2099-05-01", "time": "21:00"},
        headers={"X-Manage-Token": cust["manage_token"]},
    ).json()

    client.post(
        f"/api/tables/{table['id']}/orders", json={"items": [{"item_id": dish["id"], "quantity": 1}]}, headers=h
    )
    assert client.delete(f"/api/restaurants/{rest['id']}", headers=h).status_code == 409

    bill = client.post(f"/api/tables/{table['id']}/bills", json={}, headers=h).json()
    client.post(f"/api/bills/{bill['id']}/pay", json={"payment_method_id": method["id"]}, headers=h)

    assert client.delete(f"/api/restaurants/{rest['id']}", headers=h).status_code == 200
    assert client.get(f"/api/restaurants/{rest['id']}").status_code == 404
    assert rest["id"] not in {x["id"] for x in client.get("/api/restaurants").json()}

    db_session.expire_all()
    db_rest = db_session.get(Restaurant, rest["id"])
    db_res = db_session.get(Reservation, res_future["id"])
    assert db_rest is not None and db_rest.deleted_at is not None
    assert db_res is not None and db_res.status == "cancelada"


def test_table_crud_status_and_archiving(client: TestClient, db_session: Session) -> None:
    """Verify table creation, capacity validation, computed status, and archiving."""
    ana = register_user(client, "Ana", "ana@t.com")
    h = auth_headers(client, "ana@t.com")
    rest = client.post(f"/api/users/{ana['id']}/restaurants", json={"name": "R"}, headers=h).json()

    t = client.post(
        f"/api/restaurants/{rest['id']}/tables",
        json={"name": "  Terraza 1 ", "capacity": "6"},
        headers=h,
    )
    assert t.status_code == 201
    table = t.json()
    assert table == {
        "id": table["id"],
        "restaurant_id": rest["id"],
        "name": "Terraza 1",
        "capacity": 6,
        "status": "libre",
    }

    assert (
        client.post(f"/api/restaurants/{rest['id']}/tables", json={"name": "", "capacity": 4}, headers=h).status_code
        == 400
    )
    assert (
        client.post(f"/api/restaurants/{rest['id']}/tables", json={"name": "X", "capacity": 0}, headers=h).status_code
        == 400
    )
    assert (
        client.post(
            f"/api/restaurants/{rest['id']}/tables", json={"name": "X", "capacity": "many"}, headers=h
        ).status_code
        == 400
    )
    assert client.get("/api/tables/999", headers=h).status_code == 404

    detail = client.get(f"/api/tables/{table['id']}", headers=h).json()
    assert detail["status"] == "libre" and detail["pending_bills"] == [] and detail["reservations"] == 0

    cust = client.post("/api/customers", json={"name": "Luis"}).json()
    res_future = client.post(
        "/api/reservations",
        json={"customer_id": cust["id"], "table_id": table["id"], "date": "2099-05-01", "time": "21:00"},
        headers={"X-Manage-Token": cust["manage_token"]},
    ).json()
    res_past = client.post(
        "/api/reservations",
        json={"customer_id": cust["id"], "table_id": table["id"], "date": "2000-01-01", "time": "21:00"},
        headers={"X-Manage-Token": cust["manage_token"]},
    ).json()
    assert client.get(f"/api/tables/{table['id']}", headers=h).json()["reservations"] == 1

    # Archiving free table cancels future reservation but preserves past reservation
    assert client.delete(f"/api/tables/{table['id']}", headers=h).status_code == 200
    assert client.get(f"/api/tables/{table['id']}", headers=h).status_code == 404
    assert client.delete(f"/api/tables/{table['id']}", headers=h).status_code == 404

    db_session.expire_all()
    assert db_session.get(RestaurantTable, table["id"]).deleted_at is not None  # type: ignore[union-attr]
    assert db_session.get(Reservation, res_future["id"]).status == "cancelada"  # type: ignore[union-attr]
    assert db_session.get(Reservation, res_past["id"]).status == "confirmada"  # type: ignore[union-attr]
