"""Integration tests for P1 MVP backend features (P1.1, P1.3, P1.4, P1.5, P1.6, P1.7)."""

from decimal import Decimal
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.access.models import Invitation
from tests.conftest import auth_headers, register_user


def test_p17_team_roles_members_and_invitations_flow(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify my-access, roles, member role changes, non-escalation, and invitation lifecycle."""
    owner = register_user(client, "Owner", "owner@team.com")
    staff = register_user(client, "Staff", "staff@team.com")
    owner_h = auth_headers(client, "owner@team.com")
    staff_h = auth_headers(client, "staff@team.com")

    rest = client.post(f"/api/users/{owner['id']}/restaurants", json={"name": "Equipo"}, headers=owner_h).json()
    rid = rest["id"]

    my_acc = client.get(f"/api/restaurants/{rid}/my-access", headers=owner_h).json()
    assert my_acc["role_code"] == "owner"
    assert "restaurant.manage" in my_acc["privileges"]
    assert len(client.get(f"/api/restaurants/{rid}/roles", headers=owner_h).json()) == 4

    # Capture raw invitation token from email
    sent_emails: list[str] = []

    def capture(_to: str, _subj: str, body: str, settings: object = None) -> bool:
        _ = settings
        sent_emails.append(body)
        return True

    with patch("app.access.service.send_email", side_effect=capture):
        inv_resp = client.post(
            f"/api/restaurants/{rid}/invitations",
            json={"email": "staff@team.com", "role_code": "manager"},
            headers=owner_h,
        )
    assert inv_resp.status_code == 201
    inv = inv_resp.json()
    assert inv["status"] == "pendiente"
    assert "token" not in inv and "token_hash" not in inv
    raw_token = sent_emails[0].split("token=")[-1].strip()

    db_inv = db_session.get(Invitation, inv["id"])
    assert db_inv is not None and len(db_inv.token_hash) == 64 and db_inv.token_hash != raw_token

    # Wrong user cannot accept another email's invitation
    other = register_user(client, "Other", "other@team.com")
    other_h = auth_headers(client, "other@team.com")
    assert client.post("/api/invitations/accept", json={"token": raw_token}, headers=other_h).status_code == 403
    _ = other

    # Staff accepts invitation -> becomes manager
    accepted = client.post("/api/invitations/accept", json={"token": raw_token}, headers=staff_h)
    assert accepted.status_code == 200 and accepted.json()["role_code"] == "manager"
    assert len(client.get(f"/api/restaurants/{rid}/members", headers=owner_h).json()) == 2

    # Non-escalation: manager cannot promote self to owner or demote owner
    assert (
        client.patch(
            f"/api/restaurants/{rid}/members/{staff['id']}",
            json={"role_code": "owner"},
            headers=staff_h,
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/restaurants/{rid}/members/{owner['id']}",
            json={"role_code": "waiter"},
            headers=staff_h,
        ).status_code
        == 403
    )

    # Owner cannot demote or remove sole owner
    assert (
        client.patch(
            f"/api/restaurants/{rid}/members/{owner['id']}",
            json={"role_code": "manager"},
            headers=owner_h,
        ).status_code
        == 409
    )
    assert client.delete(f"/api/restaurants/{rid}/members/{owner['id']}", headers=owner_h).status_code == 409

    # Owner changes staff to waiter, and staff leaves voluntarily
    updated = client.patch(
        f"/api/restaurants/{rid}/members/{staff['id']}",
        json={"role_code": "waiter"},
        headers=owner_h,
    )
    assert updated.status_code == 200 and updated.json()["role_code"] == "waiter"
    assert client.delete(f"/api/restaurants/{rid}/members/{staff['id']}", headers=staff_h).status_code == 200

    # Revoke invitation flow
    with patch("app.access.service.send_email", return_value=False):
        inv2 = client.post(
            f"/api/restaurants/{rid}/invitations",
            json={"email": "new@team.com", "role_code": "cook"},
            headers=owner_h,
        ).json()
    revoked = client.post(f"/api/restaurants/{rid}/invitations/{inv2['id']}/revoke", headers=owner_h)
    assert revoked.status_code == 200 and revoked.json()["status"] == "revocada"


def test_categories_facilities_bar_iva_kitchen_and_receipt(client: TestClient) -> None:
    """Verify categories, facilities, P1.1 bar orders/bills, P1.3 IVA breakdown, P1.4 kitchen, P1.5 receipt."""
    owner = register_user(client, "Ana", "ana@p1.com")
    h = auth_headers(client, "ana@p1.com")
    rest = client.post(f"/api/users/{owner['id']}/restaurants", json={"name": "Bar Sol"}, headers=h).json()
    rid = rest["id"]

    # Facilities & table assignment
    terrace = client.post(
        f"/api/restaurants/{rid}/facilities",
        json={"name": "Terraza", "location_type": "exterior"},
        headers=h,
    ).json()
    table = client.post(
        f"/api/restaurants/{rid}/tables",
        json={"name": "T1", "capacity": 4, "facility_id": terrace["id"]},
        headers=h,
    ).json()
    assert table["facility_id"] == terrace["id"]
    assert len(client.get(f"/api/restaurants/{rid}/facilities").json()) == 1
    assert client.delete(f"/api/facilities/{terrace['id']}", headers=h).status_code == 200

    # Categories & menu items with distinct IVA rates and necesita_cocina flags
    cat_food = client.post(
        f"/api/restaurants/{rid}/categories", json={"name": "Tapas", "position": 1}, headers=h
    ).json()
    cat_drinks = client.post(
        f"/api/restaurants/{rid}/categories", json={"name": "Bebidas", "position": 2}, headers=h
    ).json()

    croquetas = client.post(
        f"/api/restaurants/{rid}/menu",
        json={
            "name": "Croquetas",
            "price": "11.00",
            "tax_rate": "10.00",
            "necesita_cocina": True,
            "imagen_url": "https://example.com/croquetas.jpg",
            "category_ids": [cat_food["id"]],
        },
        headers=h,
    ).json()
    gin = client.post(
        f"/api/restaurants/{rid}/menu",
        json={
            "name": "Gin Tonic",
            "price": "12.10",
            "tax_rate": "21.00",
            "necesita_cocina": False,
            "category_ids": [cat_drinks["id"]],
        },
        headers=h,
    ).json()
    assert croquetas["tax_rate"] == "10.00" and croquetas["category_ids"] == [cat_food["id"]]
    assert gin["tax_rate"] == "21.00" and gin["necesita_cocina"] is False
    method = client.post(f"/api/restaurants/{rid}/payment-methods", json={"name": "Tarjeta"}, headers=h).json()

    # P1.1 Bar order without table
    bar_order = client.post(
        f"/api/restaurants/{rid}/bar/orders",
        json={
            "items": [{"item_id": croquetas["id"], "quantity": 1}, {"item_id": gin["id"], "quantity": 1}],
            "requests": "Barra esquina",
        },
        headers=h,
    ).json()
    assert bar_order["table_id"] is None and bar_order["total"] == "23.10"
    assert len(client.get(f"/api/restaurants/{rid}/bar/orders", headers=h).json()) == 1

    # Restaurant archive blocked while bar order unpaid
    assert client.delete(f"/api/restaurants/{rid}", headers=h).status_code == 409

    # P1.4 Kitchen vs bar station queue
    kitchen_items = client.get(f"/api/restaurants/{rid}/kitchen/items?station=cocina", headers=h).json()
    bar_items = client.get(f"/api/restaurants/{rid}/kitchen/items?station=barra", headers=h).json()
    assert [i["item_name"] for i in kitchen_items] == ["Croquetas"]
    assert kitchen_items[0]["table_name"] == "Barra"
    assert [i["item_name"] for i in bar_items] == ["Gin Tonic"]

    # P1.1 Bar bill + P1.3 IVA breakdown (11.00 @ 10% -> 10.00 + 1.00; 12.10 @ 21% -> 10.00 + 2.10)
    bar_bill = client.post(
        f"/api/restaurants/{rid}/bar/bills",
        json={"table_name": "Barra 1"},
        headers=h,
    ).json()
    assert bar_bill.get("table_id") is None and bar_bill["table"] == "Barra 1"
    assert bar_bill["tax_breakdown"] == [
        {"tax_rate": "10.00", "tax_base": "10.00", "tax_amount": "1.00", "gross_total": "11.00"},
        {"tax_rate": "21.00", "tax_base": "10.00", "tax_amount": "2.10", "gross_total": "12.10"},
    ]
    assert sum(Decimal(x["tax_base"]) + Decimal(x["tax_amount"]) for x in bar_bill["tax_breakdown"]) == Decimal("23.10")

    # P1.5 Receipt payload
    client.post(f"/api/bills/{bar_bill['id']}/pay", json={"payment_method_id": method["id"]}, headers=h)
    receipt = client.get(f"/api/bills/{bar_bill['id']}/receipt", headers=h).json()
    assert receipt["restaurant"]["name"] == "Bar Sol"
    assert receipt["payment_method"] == "Tarjeta"
    assert receipt["total"] == "23.10"
    assert len(receipt["tax_breakdown"]) == 2


def test_p16_reservation_duration_overlaps_and_capacity(client: TestClient) -> None:
    """Verify reservation duration overlap checks and guests <= capacity enforcement."""
    owner = register_user(client, "Ana", "ana@ov.com")
    h = auth_headers(client, "ana@ov.com")
    rest = client.post(f"/api/users/{owner['id']}/restaurants", json={"name": "R"}, headers=h).json()
    table = client.post(f"/api/restaurants/{rest['id']}/tables", json={"name": "M1", "capacity": 4}, headers=h).json()

    cust = client.post("/api/customers", json={"name": "Luis"}).json()
    ch = {"X-Manage-Token": cust["manage_token"]}

    # Exceeding capacity rejected
    assert (
        client.post(
            "/api/reservations",
            json={
                "customer_id": cust["id"],
                "table_id": table["id"],
                "date": "2099-06-01",
                "time": "20:00",
                "guests": 6,
            },
            headers=ch,
        ).status_code
        == 409
    )

    # Book 20:00 for 90 minutes (20:00..21:30)
    r1 = client.post(
        "/api/reservations",
        json={
            "customer_id": cust["id"],
            "table_id": table["id"],
            "date": "2099-06-01",
            "time": "20:00",
            "duration_minutes": 90,
            "guests": 4,
        },
        headers=ch,
    )
    assert r1.status_code == 201 and r1.json()["guests"] == 4

    # Overlaps: 21:00..22:30 and 19:00..20:30 both conflict
    assert (
        client.post(
            "/api/reservations",
            json={
                "customer_id": cust["id"],
                "table_id": table["id"],
                "date": "2099-06-01",
                "time": "21:00",
                "duration_minutes": 90,
            },
            headers=ch,
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/reservations",
            json={
                "customer_id": cust["id"],
                "table_id": table["id"],
                "date": "2099-06-01",
                "time": "19:00",
                "duration_minutes": 90,
            },
            headers=ch,
        ).status_code
        == 409
    )

    # Exact boundary 21:30 succeeds
    r2 = client.post(
        "/api/reservations",
        json={
            "customer_id": cust["id"],
            "table_id": table["id"],
            "date": "2099-06-01",
            "time": "21:30",
            "duration_minutes": 60,
        },
        headers=ch,
    )
    assert r2.status_code == 201
