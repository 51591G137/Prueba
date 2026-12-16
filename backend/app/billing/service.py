"""Business rules for item-by-item split billing, bar bills, tax breakdown, and receipts."""

from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

import sqlalchemy as sa
from sqlalchemy.orm import Session
from sqlalchemy.sql import Select

from app.billing.models import Bill, BillItem
from app.billing.schemas import (
    BarBillIssueRequest,
    BillIssueRequest,
    BillLineResponse,
    BillPayRequest,
    BillReceiptResponse,
    BillResponse,
    ReceiptRestaurantHeader,
    TaxBreakdownLine,
)
from app.core.errors import ConflictError, NotFoundError, ValidationAppError
from app.core.locks import lock_row
from app.core.utils import CENT, iso_utc, line_total, money, utcnow
from app.orders.models import CANCELLED, Order, OrderItem
from app.payments.models import PaymentMethod
from app.restaurants.models import Restaurant
from app.tables.models import RestaurantTable
from app.users.models import User

PENDING: Literal["pendiente"] = "pendiente"
PAID: Literal["pagada"] = "pagada"
VOIDED: Literal["anulada"] = "anulada"


def bill_status(bill: Bill) -> Literal["pendiente", "pagada", "anulada"]:
    """Derive bill status from close_datetime and voided_at."""
    if bill.voided_at is not None:
        return VOIDED
    return PAID if bill.close_datetime is not None else PENDING


def line_amounts(db: Session, line_ids: list[int]) -> dict[int, tuple[int, int]]:
    """Return {order_item_id: (billed_qty, paid_qty)} for non-voided bills."""
    if not line_ids:
        return {}
    not_voided = Bill.voided_at.is_(None)
    billed_expr = sa.func.sum(sa.case((not_voided, BillItem.quantity), else_=0))
    paid_expr = sa.func.sum(sa.case((sa.and_(not_voided, Bill.close_datetime.isnot(None)), BillItem.quantity), else_=0))
    rows = db.execute(
        sa.select(BillItem.order_item_id, billed_expr, paid_expr)
        .join(Bill, Bill.id == BillItem.bill_id)
        .where(BillItem.order_item_id.in_(line_ids))
        .group_by(BillItem.order_item_id)
    ).all()
    return {int(row[0]): (int(row[1] or 0), int(row[2] or 0)) for row in rows if row[0] is not None}


def _quantity_in_bills(only_paid: bool) -> sa.ScalarSelect[int]:
    conditions = [BillItem.order_item_id == OrderItem.id, Bill.voided_at.is_(None)]
    if only_paid:
        conditions.append(Bill.close_datetime.isnot(None))
    return (
        sa.select(sa.func.coalesce(sa.func.sum(BillItem.quantity), 0))
        .select_from(BillItem)
        .join(Bill, Bill.id == BillItem.bill_id)
        .where(*conditions)
        .correlate(OrderItem)
        .scalar_subquery()
    )


def paid_quantity() -> sa.ScalarSelect[int]:
    """Correlated scalar subquery for paid quantity of an OrderItem."""
    return _quantity_in_bills(only_paid=True)


def billed_quantity() -> sa.ScalarSelect[int]:
    """Correlated scalar subquery for non-voided billed quantity of an OrderItem."""
    return _quantity_in_bills(only_paid=False)


def open_lines_query() -> Select[OrderItem]:
    """Select statement for non-cancelled OrderItems with unpaid units."""
    return sa.select(OrderItem).where(
        OrderItem.status != CANCELLED,
        OrderItem.quantity > paid_quantity(),
    )


def pending_bills(db: Session, table_id: int) -> list[Bill]:
    """Return pending bills for a table ordered by ID."""
    return list(
        db.scalars(
            sa.select(Bill)
            .where(
                Bill.table_id == table_id,
                Bill.close_datetime.is_(None),
                Bill.voided_at.is_(None),
            )
            .order_by(Bill.id)
        )
    )


def unbilled_lines(db: Session, table_id: int) -> dict[int, tuple[OrderItem, int]]:
    """Return {order_item_id: (OrderItem, remaining_unbilled_qty)} for a table."""
    lines = list(
        db.scalars(
            sa.select(OrderItem)
            .join(Order, Order.id == OrderItem.order_id)
            .where(
                Order.table_id == table_id,
                OrderItem.status != CANCELLED,
                OrderItem.quantity > billed_quantity(),
            )
            .order_by(OrderItem.id)
        )
    )
    amounts = line_amounts(db, [line.id for line in lines])
    return {line.id: (line, line.quantity - amounts.get(line.id, (0, 0))[0]) for line in lines}


def unbilled_bar_lines(
    db: Session,
    restaurant_id: int,
    order_id: int | None = None,
) -> dict[int, tuple[OrderItem, int]]:
    """Return {order_item_id: (OrderItem, remaining_unbilled_qty)} for bar orders (table_id IS NULL)."""
    stmt = (
        sa.select(OrderItem)
        .join(Order, Order.id == OrderItem.order_id)
        .where(
            Order.restaurant_id == restaurant_id,
            Order.table_id.is_(None),
            OrderItem.status != CANCELLED,
            OrderItem.quantity > billed_quantity(),
        )
    )
    if order_id is not None:
        stmt = stmt.where(Order.id == order_id)
    lines = list(db.scalars(stmt.order_by(OrderItem.id)))
    amounts = line_amounts(db, [line.id for line in lines])
    return {line.id: (line, line.quantity - amounts.get(line.id, (0, 0))[0]) for line in lines}


def bill_lines(db: Session, bill: Bill) -> list[BillLineResponse]:
    """Return bill lines merged by (item_name, unit_price, tax_rate)."""
    merged: dict[tuple[str, Decimal, Decimal], int] = {}
    items = db.scalars(sa.select(BillItem).where(BillItem.bill_id == bill.id).order_by(BillItem.id))
    for item in items:
        key = (item.item_name, money(item.unit_price), money(item.tax_rate))
        merged[key] = merged.get(key, 0) + item.quantity
    return [
        BillLineResponse(
            name=name,
            unit_price=price,
            tax_rate=rate,
            quantity=quantity,
            subtotal=line_total(price, quantity),
        )
        for (name, price, rate), quantity in merged.items()
    ]


def compute_tax_breakdown(lines: list[BillLineResponse]) -> list[TaxBreakdownLine]:
    """Compute exact Decimal IVA/IGIC breakdown grouped by tax_rate (P1.3)."""
    gross_by_rate: dict[Decimal, Decimal] = {}
    for line in lines:
        rate = money(line.tax_rate)
        gross_by_rate[rate] = gross_by_rate.get(rate, Decimal("0.00")) + money(line.subtotal)

    breakdown: list[TaxBreakdownLine] = []
    for rate in sorted(gross_by_rate):
        gross = money(gross_by_rate[rate])
        divisor = Decimal("1.00") + (rate / Decimal("100"))
        base = (gross / divisor).quantize(CENT, rounding=ROUND_HALF_UP)
        tax_amount = money(gross - base)
        breakdown.append(
            TaxBreakdownLine(
                tax_rate=rate,
                tax_base=base,
                tax_amount=tax_amount,
                gross_total=gross,
            )
        )
    return breakdown


def bill_response(
    db: Session,
    bill: Bill,
    method_names: dict[int, str] | None = None,
    with_lines: bool = False,
) -> BillResponse:
    """Build BillResponse schema."""
    method: str | None = None
    if bill.payment_method_id is not None:
        if method_names is not None:
            method = method_names.get(bill.payment_method_id)
        else:
            found = db.get(PaymentMethod, bill.payment_method_id)
            method = found.name if found else None
    lines = bill_lines(db, bill) if with_lines else None
    breakdown = compute_tax_breakdown(lines) if lines is not None else None
    return BillResponse(
        id=bill.id,
        restaurant_id=bill.restaurant_id,
        table_id=bill.table_id,
        table=bill.table_name,
        user_id=bill.user_id,
        status=bill_status(bill),
        open_datetime=iso_utc(bill.open_datetime),
        close_datetime=iso_utc(bill.close_datetime),
        voided_at=iso_utc(bill.voided_at),
        total=money(bill.total),
        payment_method_id=bill.payment_method_id,
        payment_method=method,
        lines=lines,
        tax_breakdown=breakdown,
    )


def build_receipt(db: Session, bill: Bill) -> BillReceiptResponse:
    """Build printable receipt payload including restaurant header and tax breakdown (P1.5)."""
    restaurant = db.get(Restaurant, bill.restaurant_id)
    if restaurant is None or restaurant.deleted_at is not None:
        raise NotFoundError("No encontrado.")
    issued_by = db.get(User, bill.user_id) if bill.user_id is not None else None
    method = db.get(PaymentMethod, bill.payment_method_id) if bill.payment_method_id is not None else None
    lines = bill_lines(db, bill)
    return BillReceiptResponse(
        restaurant=ReceiptRestaurantHeader(
            id=restaurant.id,
            name=restaurant.name,
            address=restaurant.address,
            phone=restaurant.phone,
            timezone=restaurant.timezone,
        ),
        bill_id=bill.id,
        status=bill_status(bill),
        table=bill.table_name,
        issued_by_username=issued_by.username if issued_by else None,
        open_datetime=iso_utc(bill.open_datetime),
        close_datetime=iso_utc(bill.close_datetime),
        voided_at=iso_utc(bill.voided_at),
        payment_method=method.name if method else None,
        lines=lines,
        tax_breakdown=compute_tax_breakdown(lines),
        total=money(bill.total),
        fiscal_qr_placeholder=None,
    )


def get_bill(db: Session, bill_id: int) -> Bill:
    """Fetch a bill belonging to an active restaurant or raise 404."""
    bill = db.get(Bill, bill_id)
    restaurant = db.get(Restaurant, bill.restaurant_id) if bill else None
    if bill is None or restaurant is None or restaurant.deleted_at is not None:
        raise NotFoundError("No encontrado.")
    return bill


def restaurant_bills(db: Session, restaurant_id: int, limit: int = 100) -> list[BillResponse]:
    """List recent bills for a restaurant."""
    bills = list(
        db.scalars(
            sa.select(Bill)
            .where(Bill.restaurant_id == restaurant_id)
            .order_by(Bill.open_datetime.desc(), Bill.id.desc())
            .limit(limit)
        )
    )
    names = {
        m.id: m.name for m in db.scalars(sa.select(PaymentMethod).where(PaymentMethod.restaurant_id == restaurant_id))
    }
    return [bill_response(db, bill, method_names=names) for bill in bills]


def _parse_selection(
    payload: BillIssueRequest | BarBillIssueRequest | None,
    available: dict[int, tuple[OrderItem, int]],
) -> list[tuple[OrderItem, int]]:
    if payload is None or payload.items is None:
        return list(available.values())
    if not payload.items:
        raise ValidationAppError("Elige qué platos se facturan.")
    wanted: dict[int, int] = {}
    for entry in payload.items:
        wanted[entry.order_item_id] = wanted.get(entry.order_item_id, 0) + entry.quantity

    selection: list[tuple[OrderItem, int]] = []
    for line_id, quantity in wanted.items():
        if line_id not in available:
            raise ConflictError(
                "Alguno de los platos no se puede facturar en esta mesa "
                "(está cancelado, ya facturado o es de otra mesa)."
            )
        line, unbilled = available[line_id]
        if quantity > unbilled:
            raise ConflictError(f"De «{line.item_name}» solo quedan {unbilled} por facturar.")
        selection.append((line, quantity))
    return selection


def _persist_bill(
    db: Session,
    *,
    restaurant_id: int,
    table_id: int | None,
    table_name: str,
    user: User,
    selection: list[tuple[OrderItem, int]],
) -> Bill:
    total = sum((line_total(line.unit_price, quantity) for line, quantity in selection), Decimal("0.00"))
    bill = Bill(
        restaurant_id=restaurant_id,
        table_id=table_id,
        table_name=table_name,
        user_id=user.id,
        total=money(total),
    )
    db.add(bill)
    db.flush()
    for line, quantity in selection:
        db.add(
            BillItem(
                bill_id=bill.id,
                order_item_id=line.id,
                item_name=line.item_name,
                unit_price=money(line.unit_price),
                tax_rate=money(line.tax_rate),
                quantity=quantity,
            )
        )
    db.commit()
    return bill


def issue_bill(
    db: Session,
    table: RestaurantTable,
    user: User,
    payload: BillIssueRequest | None,
) -> Bill:
    """Issue a bill for selected or all remaining unbilled items on a table."""
    lock_row(db, table)
    selection = _parse_selection(payload, unbilled_lines(db, table.id))
    if not selection:
        raise ConflictError("No hay nada que facturar en esta mesa.")
    return _persist_bill(
        db,
        restaurant_id=table.restaurant_id,
        table_id=table.id,
        table_name=table.name,
        user=user,
        selection=selection,
    )


def issue_bar_bill(
    db: Session,
    restaurant: Restaurant,
    user: User,
    payload: BarBillIssueRequest | None,
) -> Bill:
    """Issue a bill for bar/counter orders without a table (P1.1)."""
    lock_row(db, restaurant)
    order_id = payload.order_id if payload is not None else None
    label = (payload.table_name if payload is not None and payload.table_name else None) or "Barra"
    selection = _parse_selection(payload, unbilled_bar_lines(db, restaurant.id, order_id=order_id))
    if not selection:
        raise ConflictError("No hay nada que facturar en barra.")
    return _persist_bill(
        db,
        restaurant_id=restaurant.id,
        table_id=None,
        table_name=label,
        user=user,
        selection=selection,
    )


def pay_bill(db: Session, bill: Bill, payload: BillPayRequest) -> Bill:
    """Mark a pending bill as paid with an active payment method of the same restaurant."""
    lock_row(db, bill)
    if bill_status(bill) != PENDING:
        raise ConflictError("Esta factura ya está cobrada." if bill.close_datetime else "Esta factura está anulada.")
    method = db.get(PaymentMethod, payload.payment_method_id)
    if method is None or method.deleted_at is not None or method.restaurant_id != bill.restaurant_id:
        raise NotFoundError("El método de pago no existe en este restaurante.")
    bill.payment_method_id = method.id
    bill.close_datetime = utcnow()
    db.commit()
    return bill


def void_bill(db: Session, bill: Bill, user: User) -> Bill:
    """Void a pending bill, preserving its lines and releasing unbilled order quantities."""
    lock_row(db, bill)
    status = bill_status(bill)
    if status != PENDING:
        msg = "Una factura cobrada no se puede anular." if status == PAID else "Esta factura ya está anulada."
        raise ConflictError(msg)
    bill.voided_at = utcnow()
    bill.voided_by_user_id = user.id
    db.commit()
    return bill
