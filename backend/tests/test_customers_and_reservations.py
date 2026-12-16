"""Tests for customer profiles, reservations, conflicts, and restaurant timezones."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.customers.models import Customer
from app.reservations.models import Reservation
from app.reservations.service import local_now
from app.restaurants.models import Restaurant
from tests.conftest import auth_headers, register_user


def test_customers_and_reservations_flow(client: TestClient, db_session: Session) -> None:
    """Verify customer creation/anonymization and reservation booking/rescheduling/cancellation."""
    ana = register_user(client, "Ana", "ana@res.com")
    h = auth_headers(client, "ana@res.com")
    rest = client.post(f"/api/users/{ana['id']}/restaurants", json={"name": "R"}, headers=h).json()
    t1 = client.post(f"/api/restaurants/{rest['id']}/tables", json={"name": "M1", "capacity": 4}, headers=h).json()
    t2 = client.post(f"/api/restaurants/{rest['id']}/tables", json={"name": "M2", "capacity": 4}, headers=h).json()

    luis = client.post("/api/customers", json={"name": "Luis"}).json()
    marta = client.post("/api/customers", json={"name": "Marta"}).json()
    luis_h = {"X-Manage-Token": luis["manage_token"]}
    marta_h = {"X-Manage-Token": marta["manage_token"]}

    r1 = client.post(
        "/api/reservations",
        json={"customer_id": luis["id"], "table_id": t1["id"], "date": "2099-05-01", "time": "21:00"},
        headers=luis_h,
    )
    assert r1.status_code == 201
    res = r1.json()
    assert res["status"] == "confirmada" and res["time"] == "21:00"
    res_h = {"X-Manage-Token": res["manage_token"]}

    # Double booking conflict
    assert (
        client.post(
            "/api/reservations",
            json={"customer_id": marta["id"], "table_id": t1["id"], "date": "2099-05-01", "time": "21:00"},
            headers=marta_h,
        ).status_code
        == 409
    )

    # Different non-overlapping time (21:00 + 90m -> 22:30) or different table succeeds
    assert (
        client.post(
            "/api/reservations",
            json={"customer_id": marta["id"], "table_id": t1["id"], "date": "2099-05-01", "time": "22:30"},
            headers=marta_h,
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/reservations",
            json={"customer_id": marta["id"], "table_id": t2["id"], "date": "2099-05-01", "time": "21:00"},
            headers=marta_h,
        ).status_code
        == 201
    )

    # Table availability query flags
    flags = {
        t["id"]: t["reserved"]
        for t in client.get(f"/api/restaurants/{rest['id']}/tables?date=2099-05-01&time=21:00").json()
    }
    assert flags == {t1["id"]: True, t2["id"]: True}
    flags_excl = {
        t["id"]: t["reserved"]
        for t in client.get(
            f"/api/restaurants/{rest['id']}/tables?date=2099-05-01&time=21:00&exclude_reservation={res['id']}"
        ).json()
    }
    assert flags_excl == {t1["id"]: False, t2["id"]: True}

    # Reschedule & cancel
    assert (
        client.patch(f"/api/reservations/{res['id']}", json={"time": "19:00"}, headers=res_h).json()["time"] == "19:00"
    )
    assert client.patch(f"/api/reservations/{res['id']}", json={"time": "22:30"}, headers=res_h).status_code == 409
    cancelled = client.post(f"/api/reservations/{res['id']}/cancel", headers=res_h)
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelada"
    assert client.post(f"/api/reservations/{res['id']}/cancel", headers=res_h).status_code == 409
    assert client.patch(f"/api/reservations/{res['id']}", json={"time": "18:00"}, headers=res_h).status_code == 409
    assert db_session.get(Reservation, res["id"]).cancelled_at is not None  # type: ignore[union-attr]

    # Staff listing requires date
    assert client.get(f"/api/restaurants/{rest['id']}/reservations", headers=h).status_code == 400
    assert len(client.get(f"/api/restaurants/{rest['id']}/reservations?date=2099-05-01", headers=h).json()) == 2
    assert (
        len(client.get(f"/api/restaurants/{rest['id']}/reservations?date=2099-05-01&time=22:30", headers=h).json()) == 1
    )

    # Timezone local_now check
    now = datetime.now(UTC)
    kiritimati = Restaurant(name="K", timezone="Pacific/Kiritimati")
    pago_pago = Restaurant(name="P", timezone="Pacific/Pago_Pago")
    assert local_now(kiritimati)[0] in {
        (now + timedelta(hours=14)).date(),
        (datetime.now(UTC) + timedelta(hours=14)).date(),
    }
    assert local_now(pago_pago)[0] in {
        (now - timedelta(hours=11)).date(),
        (datetime.now(UTC) - timedelta(hours=11)).date(),
    }

    # Customer anonymization & single active profile constraint
    assert client.delete(f"/api/customers/{marta['id']}", headers=marta_h).status_code == 200
    assert client.get(f"/api/customers/{marta['id']}", headers=marta_h).status_code == 404
    assert client.get(f"/api/customers/{marta['id']}/reservations", headers=marta_h).status_code == 404

    db_session.add(Customer(name="P1", user_id=ana["id"]))
    db_session.commit()
    db_session.add(Customer(name="P2", user_id=ana["id"]))
    try:
        db_session.commit()
        two_profiles = True
    except IntegrityError:
        db_session.rollback()
        two_profiles = False
    assert not two_profiles
