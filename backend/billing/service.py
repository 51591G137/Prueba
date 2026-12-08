"""Reglas de negocio de las facturas.

Se cobra plato a plato: cada factura tiene sus propias líneas (bill_items) con cuántas unidades de cada línea de
comanda cobra, así una línea puede repartirse entre varias facturas y una factura anulada conserva lo que contenía.
Estados: pendiente = ni close_datetime ni voided_at; pagada = close_datetime; anulada = voided_at.
Una factura nunca se borra. Una mesa puede tener varias pendientes a la vez."""
import sqlalchemy as sa

from ..core.errors import ApiError
from ..core.extensions import db
from ..core.locks import lock_row
from ..core.utils import iso_utc, line_total, money, utcnow
from ..core.validation import id_field, int_field
from ..orders.models import CANCELLED, Order, OrderItem
from ..payments.models import PaymentMethod
from ..restaurants.models import Restaurant
from ..users.service import acting_user
from .models import Bill, BillItem

PENDING, PAID, VOIDED = "pendiente", "pagada", "anulada"


def bill_status(bill):
    if bill.voided_at is not None:
        return VOIDED
    return PAID if bill.close_datetime is not None else PENDING


# --- Cantidades de cada línea de comanda: facturadas y cobradas --------------------------------------------------
def line_amounts(line_ids):
    """{id de línea: (unidades en facturas no anuladas, unidades en facturas pagadas)}."""
    if not line_ids:
        return {}
    not_voided = Bill.voided_at.is_(None)
    billed = sa.func.sum(sa.case((not_voided, BillItem.quantity), else_=0))
    paid = sa.func.sum(sa.case((sa.and_(not_voided, Bill.close_datetime.isnot(None)), BillItem.quantity), else_=0))
    rows = (
        db.session.query(BillItem.order_item_id, billed, paid)
        .join(Bill, Bill.id == BillItem.bill_id)
        .filter(BillItem.order_item_id.in_(list(line_ids)))
        .group_by(BillItem.order_item_id)
        .all()
    )
    return {row[0]: (int(row[1] or 0), int(row[2] or 0)) for row in rows}


def _quantity_in_bills(only_paid):
    """Subconsulta, para usar con OrderItem: unidades de la línea en facturas no anuladas (o solo pagadas)."""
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


def paid_quantity():
    return _quantity_in_bills(only_paid=True)


def billed_quantity():
    return _quantity_in_bills(only_paid=False)


def open_lines():
    """Líneas no canceladas con unidades sin cobrar: las que mantienen ocupada una mesa."""
    return OrderItem.query.filter(OrderItem.status != CANCELLED, OrderItem.quantity > paid_quantity())


# --- Consultas de la mesa ------------------------------------------------------------------------------------------
def pending_bills(table_id):
    return (
        Bill.query.filter(Bill.table_id == table_id, Bill.close_datetime.is_(None), Bill.voided_at.is_(None))
        .order_by(Bill.id)
        .all()
    )


def unbilled_lines(table_id):
    """{id: (línea, unidades sin facturar)} de la mesa: platos no cancelados que aún no están todos en facturas."""
    lines = (
        OrderItem.query.join(Order, Order.id == OrderItem.order_id)
        .filter(Order.table_id == table_id, OrderItem.status != CANCELLED, OrderItem.quantity > billed_quantity())
        .order_by(OrderItem.id)
        .all()
    )
    amounts = line_amounts([line.id for line in lines])
    return {line.id: (line, line.quantity - amounts.get(line.id, (0, 0))[0]) for line in lines}


# --- Presentación --------------------------------------------------------------------------------------------------
def bill_lines(bill):
    """Los platos de la factura, sumando los que tienen el mismo nombre y precio."""
    merged = {}
    for item in BillItem.query.filter_by(bill_id=bill.id).order_by(BillItem.id):
        key = (item.item_name, money(item.unit_price))
        merged[key] = merged.get(key, 0) + item.quantity
    return [
        {"name": name, "unit_price": float(price), "quantity": quantity, "subtotal": float(line_total(price, quantity))}
        for (name, price), quantity in merged.items()
    ]


def bill_json(bill, method_names=None, with_lines=False):
    method = None
    if bill.payment_method_id is not None:
        if method_names is not None:
            method = method_names.get(bill.payment_method_id)
        else:
            found = db.session.get(PaymentMethod, bill.payment_method_id)
            method = found.name if found else None
    data = {
        "id": bill.id,
        "restaurant_id": bill.restaurant_id,
        "table_id": bill.table_id,
        "table": bill.table_name,
        "user_id": bill.user_id,
        "status": bill_status(bill),
        "open_datetime": iso_utc(bill.open_datetime),
        "close_datetime": iso_utc(bill.close_datetime),
        "voided_at": iso_utc(bill.voided_at),
        "total": float(bill.total),
        "payment_method_id": bill.payment_method_id,
        "payment_method": method,
    }
    if with_lines:
        data["lines"] = bill_lines(bill)
    return data


def get_bill(bill_id):
    bill = db.session.get(Bill, bill_id)
    restaurant = db.session.get(Restaurant, bill.restaurant_id) if bill else None
    if bill is None or restaurant.deleted_at is not None:
        raise ApiError("No encontrado.", 404)
    return bill


def restaurant_bills(restaurant_id, limit=100):
    bills = (
        Bill.query.filter_by(restaurant_id=restaurant_id)
        .order_by(Bill.open_datetime.desc(), Bill.id.desc())
        .limit(limit)
        .all()
    )
    names = {m.id: m.name for m in PaymentMethod.query.filter_by(restaurant_id=restaurant_id)}
    return [bill_json(bill, method_names=names) for bill in bills]


# --- Acciones ------------------------------------------------------------------------------------------------------
def _parse_selection(data, available):
    """Qué se factura: data['items'] = [{order_item_id, quantity}]; sin 'items', todo lo que falte por facturar."""
    raw = data.get("items")
    if raw is None:
        return [(line, quantity) for line, quantity in available.values()]
    if not isinstance(raw, list) or not raw:
        raise ApiError("Elige qué platos se facturan.")
    wanted = {}
    for entry in raw:
        if not isinstance(entry, dict):
            raise ApiError("El formato de los platos no es válido.")
        line_id = id_field(entry, "order_item_id", "El plato")
        wanted[line_id] = wanted.get(line_id, 0) + int_field(entry, "quantity", "La cantidad", 1, 99)
    selection = []
    for line_id, quantity in wanted.items():
        if line_id not in available:
            raise ApiError(
                "Alguno de los platos no se puede facturar en esta mesa (está cancelado, ya facturado o es de otra mesa).",
                409,
            )
        line, unbilled = available[line_id]
        if quantity > unbilled:
            raise ApiError(f"De «{line.item_name}» solo quedan {unbilled} por facturar.", 409)
        selection.append((line, quantity))
    return selection


def issue_bill(table, data):
    """Emite una factura con los platos elegidos de la mesa (por defecto, todo lo que falte por facturar)."""
    lock_row(table)  # dos facturas a la vez de la misma mesa se hacen una detrás de otra
    user = acting_user(data)
    selection = _parse_selection(data, unbilled_lines(table.id))
    if not selection:
        raise ApiError("No hay nada que facturar en esta mesa.", 409)
    total = sum((line_total(line.unit_price, quantity) for line, quantity in selection), money(0))
    bill = Bill(restaurant_id=table.restaurant_id, table_id=table.id, table_name=table.name, user_id=user.id, total=total)
    db.session.add(bill)
    db.session.flush()
    for line, quantity in selection:
        db.session.add(
            BillItem(
                bill_id=bill.id,
                order_item_id=line.id,
                item_name=line.item_name,
                unit_price=line.unit_price,
                quantity=quantity,
            )
        )
    db.session.commit()
    return bill


def pay_bill(bill, data):
    """Cobra la factura con un método de pago. Si no queda nada más por cobrar, la mesa vuelve a estar libre."""
    lock_row(bill)
    if bill_status(bill) != PENDING:
        raise ApiError("Esta factura ya está cobrada." if bill.close_datetime else "Esta factura está anulada.", 409)
    method = db.session.get(PaymentMethod, id_field(data, "payment_method_id", "El método de pago"))
    if method is None or method.deleted_at is not None or method.restaurant_id != bill.restaurant_id:
        raise ApiError("El método de pago no existe en este restaurante.", 404)
    bill.payment_method_id = method.id
    bill.close_datetime = utcnow()
    db.session.commit()
    return bill


def void_bill(bill, data):
    """Anula una factura pendiente: no se borra (conserva su contenido) y sus platos vuelven a estar sin facturar."""
    lock_row(bill)
    status = bill_status(bill)
    if status != PENDING:
        raise ApiError("Una factura cobrada no se puede anular." if status == PAID else "Esta factura ya está anulada.", 409)
    bill.voided_at = utcnow()
    bill.voided_by_user_id = acting_user(data).id
    db.session.commit()
    return bill
