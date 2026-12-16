"""Billing, bar billing, and receipt endpoints."""

from typing import Annotated

from fastapi import APIRouter, Body, status

from app.access.service import require_privilege
from app.billing import service
from app.billing.schemas import (
    BarBillIssueRequest,
    BillIssueRequest,
    BillPayRequest,
    BillReceiptResponse,
    BillResponse,
    BillVoidRequest,
)
from app.core.dependencies import CurrentUserDep, DbDep
from app.core.queries import get_active
from app.restaurants.models import Restaurant
from app.tables.service import get_table

router = APIRouter(tags=["billing"])


@router.get(
    "/api/restaurants/{restaurant_id}/bills",
    response_model=list[BillResponse],
    response_model_exclude_none=True,
)
def list_bills(
    restaurant_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> list[BillResponse]:
    """List restaurant bills ordered newest first (requires bills.view_history)."""
    get_active(db, Restaurant, restaurant_id)
    require_privilege(db, current_user, restaurant_id, "bills.view_history")
    return service.restaurant_bills(db, restaurant_id)


@router.post(
    "/api/tables/{table_id}/bills",
    response_model=BillResponse,
    response_model_exclude_none=True,
    status_code=status.HTTP_201_CREATED,
)
def issue_bill(
    table_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
    payload: Annotated[BillIssueRequest | None, Body()] = None,
) -> BillResponse:
    """Issue a bill for selected or all unbilled dishes on a table (requires bills.issue)."""
    table = get_table(db, table_id)
    require_privilege(db, current_user, table.restaurant_id, "bills.issue")
    bill = service.issue_bill(db, table, current_user, payload)
    return service.bill_response(db, bill, with_lines=True)


@router.post(
    "/api/restaurants/{restaurant_id}/bar/bills",
    response_model=BillResponse,
    response_model_exclude_none=True,
    status_code=status.HTTP_201_CREATED,
)
def issue_bar_bill(
    restaurant_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
    payload: Annotated[BarBillIssueRequest | None, Body()] = None,
) -> BillResponse:
    """Issue a bill for bar/counter orders without a table (requires bills.issue; P1.1)."""
    restaurant = get_active(db, Restaurant, restaurant_id)
    require_privilege(db, current_user, restaurant.id, "bills.issue")
    bill = service.issue_bar_bill(db, restaurant, current_user, payload)
    return service.bill_response(db, bill, with_lines=True)


@router.get(
    "/api/bills/{bill_id}",
    response_model=BillResponse,
    response_model_exclude_none=True,
)
def get_bill(
    bill_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> BillResponse:
    """Get bill details and tax breakdown (requires bills.issue, bills.pay, bills.void, or bills.view_history)."""
    bill = service.get_bill(db, bill_id)
    require_privilege(
        db, current_user, bill.restaurant_id, "bills.issue", "bills.pay", "bills.void", "bills.view_history"
    )
    return service.bill_response(db, bill, with_lines=True)


@router.get("/api/bills/{bill_id}/receipt", response_model=BillReceiptResponse)
def get_bill_receipt(
    bill_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> BillReceiptResponse:
    """Get structured printable receipt payload for a bill (P1.5)."""
    bill = service.get_bill(db, bill_id)
    require_privilege(
        db, current_user, bill.restaurant_id, "bills.issue", "bills.pay", "bills.void", "bills.view_history"
    )
    return service.build_receipt(db, bill)


@router.post(
    "/api/bills/{bill_id}/pay",
    response_model=BillResponse,
    response_model_exclude_none=True,
)
def pay_bill(
    bill_id: int,
    payload: BillPayRequest,
    db: DbDep,
    current_user: CurrentUserDep,
) -> BillResponse:
    """Pay a pending bill (requires bills.pay)."""
    bill = service.get_bill(db, bill_id)
    require_privilege(db, current_user, bill.restaurant_id, "bills.pay")
    paid = service.pay_bill(db, bill, payload)
    return service.bill_response(db, paid, with_lines=True)


@router.post(
    "/api/bills/{bill_id}/void",
    response_model=BillResponse,
    response_model_exclude_none=True,
)
def void_bill(
    bill_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
    _payload: Annotated[BillVoidRequest | None, Body()] = None,
) -> BillResponse:
    """Void a pending bill (requires bills.void; acting user derived from auth)."""
    bill = service.get_bill(db, bill_id)
    require_privilege(db, current_user, bill.restaurant_id, "bills.void")
    voided = service.void_bill(db, bill, current_user)
    return service.bill_response(db, voided, with_lines=True)
