"""Reglas de negocio de las comandas y de sus platos.

Una comanda no se borra: se cancelan sus platos. Cada plato tiene su estado (pedido, en preparación, listo para
servir, servido o cancelado). Los platos guardan una copia del nombre y del precio con el que se pidieron."""
from decimal import Decimal

from ..billing.service import line_amounts, open_lines
from ..core.errors import ApiError
from ..core.extensions import db
from ..core.locks import lock_row
from ..core.utils import iso_utc, line_total, money, utcnow
from ..core.validation import choice_field, id_field, int_field, text_field
from ..menu.availability import unavailable_by_category
from ..menu.models import Item
from ..restaurants.models import Restaurant
from ..tables.models import RestaurantTable
from .models import CANCELLED, LINE_STATUSES, Order, OrderItem

MAX_QUANTITY = 99
MAX_LINES = 50
PROGRESS = ("pedido", "en_preparacion", "listo_para_servir", "servido")


def derive_status(lines):
    """Estado de la comanda, deducido de sus platos: el menos avanzado de los no cancelados."""
    live = [line for line in lines if line.status != CANCELLED]
    if not live:
        return "cancelada"
    return min((line.status for line in live), key=PROGRESS.index)


def line_json(line, amounts, kitchen=()):
    billed, paid = amounts.get(line.id, (0, 0))
    cancelled = line.status == CANCELLED
    return {
        "id": line.id,
        "item_id": line.item_id,
        "name": line.item_name,
        "unit_price": float(line.unit_price),
        "quantity": line.quantity,
        "status": line.status,
        "notes": line.notes,
        "needs_kitchen": line.item_id in kitchen,
        "billed_quantity": billed,
        "paid_quantity": paid,
        "unbilled_quantity": 0 if cancelled else max(line.quantity - billed, 0),
        "subtotal": float(line_total(line.unit_price, line.quantity)),
    }


def order_json(order, amounts=None):
    if amounts is None:
        amounts = line_amounts([line.id for line in order.lines])
    item_ids = {line.item_id for line in order.lines if line.item_id is not None}
    kitchen = (
        {i for (i,) in db.session.query(Item.id).filter(Item.id.in_(item_ids), Item.necesita_cocina.is_(True))} if item_ids else set()
    )
    total = sum(
        (line_total(line.unit_price, line.quantity) for line in order.lines if line.status != CANCELLED), Decimal("0")
    )
    return {
        "id": order.id,
        "restaurant_id": order.restaurant_id,
        "table_id": order.table_id,
        "user_id": order.user_id,
        "customer_id": order.customer_id,
        "created_at": iso_utc(order.created_at),
        "requests": order.requests,
        "status": derive_status(order.lines),
        "lines": [line_json(line, amounts, kitchen) for line in order.lines],
        "total": float(total),
    }


def get_order(order_id):
    order = db.session.get(Order, order_id)
    restaurant = db.session.get(Restaurant, order.restaurant_id) if order else None
    if order is None or restaurant.deleted_at is not None:
        raise ApiError("No encontrado.", 404)
    return order


def get_line(line_id):
    line = db.session.get(OrderItem, line_id)
    if line is None:
        raise ApiError("No encontrado.", 404)
    get_order(line.order_id)
    return line


def open_orders(table_id):
    """Comandas de la mesa con algún plato sin cobrar (con sus cantidades facturadas y cobradas)."""
    ids = {
        row[0]
        for row in open_lines()
        .join(Order, Order.id == OrderItem.order_id)
        .filter(Order.table_id == table_id)
        .with_entities(OrderItem.order_id)
    }
    orders = Order.query.filter(Order.id.in_(ids)).order_by(Order.id).all() if ids else []
    amounts = line_amounts([line.id for order in orders for line in order.lines])
    return [order_json(order, amounts) for order in orders]


def parse_entries(raw, restaurant_id):
    """Lee [{item_id, quantity, notes?}]: suma los repetidos y comprueba que los platos existen y están disponibles."""
    if not isinstance(raw, list) or not raw:
        raise ApiError("La comanda necesita al menos un plato.")
    if len(raw) > MAX_LINES:
        raise ApiError(f"Una comanda no puede tener más de {MAX_LINES} platos distintos a la vez.")
    wanted = {}
    for entry in raw:
        if not isinstance(entry, dict):
            raise ApiError("El formato de los platos no es válido.")
        item_id = id_field(entry, "item_id", "El plato")
        quantity = int_field(entry, "quantity", "La cantidad", 1, MAX_QUANTITY)
        notes = text_field(entry, "notes", "Las notas del plato", 300, required=False)
        previous = wanted.get(item_id, [0, None])
        if previous[0] + quantity > MAX_QUANTITY:
            raise ApiError(f"La cantidad máxima de cada plato es {MAX_QUANTITY}.")
        wanted[item_id] = [previous[0] + quantity, previous[1] or notes]
    items = {
        item.id: item
        for item in Item.query.filter(
            Item.id.in_(list(wanted)), Item.restaurant_id == restaurant_id, Item.deleted_at.is_(None)
        )
    }
    if len(items) != len(wanted):
        raise ApiError("Algún plato ya no existe en el menú de este restaurante.", 404)
    blocked = unavailable_by_category(list(items))  # en categorías y en ninguna disponible
    for item in items.values():
        if not item.active or item.id in blocked:
            raise ApiError(f"«{item.name}» no está disponible ahora.", 409)
    return [(items[item_id], quantity, notes) for item_id, (quantity, notes) in wanted.items()]


def add_lines(order, entries, user_id):
    """Añade platos a la comanda con el precio y el nombre de ahora. Si ya hay una línea igual todavía en 'pedido'
    (mismo plato, mismo precio y mismas notas), se suman las unidades; en otro caso, línea nueva."""
    for item, quantity, notes in entries:
        for line in order.lines:
            if (
                line.item_id == item.id
                and line.status == "pedido"
                and money(line.unit_price) == money(item.price)
                and (line.notes or None) == (notes or None)
            ):
                if line.quantity + quantity > MAX_QUANTITY:
                    raise ApiError(f"La cantidad máxima de cada plato es {MAX_QUANTITY}.")
                line.quantity += quantity
                break
        else:
            order.lines.append(
                OrderItem(
                    item_id=item.id,
                    user_id=user_id,
                    item_name=item.name,
                    unit_price=item.price,
                    quantity=quantity,
                    notes=notes,
                )
            )


def _lock_table_of(order):
    """Las comandas y las facturas de una mesa se cambian de una en una (ver billing.service.issue_bill)."""
    table = db.session.get(RestaurantTable, order.table_id) if order.table_id is not None else None
    if table is not None:
        lock_row(table)


def create_order(table, data, user):
    lock_row(table)
    entries = parse_entries(data.get("items"), table.restaurant_id)
    order = Order(
        restaurant_id=table.restaurant_id,
        table_id=table.id,
        user_id=user.id,
        requests=text_field(data, "requests", "Las notas", 300, required=False),
    )
    db.session.add(order)
    add_lines(order, entries, user.id)
    db.session.commit()
    return order


def apply_line_changes(line, data):
    """Cambia las notas, el estado o la cantidad de un plato (la cantidad solo puede bajar). No confirma."""
    if line.status == CANCELLED:
        raise ApiError("El plato está cancelado: ya no se puede cambiar.", 409)
    billed = line_amounts([line.id]).get(line.id, (0, 0))[0]
    status = data.get("status")
    if "notes" in data:
        line.notes = text_field(data, "notes", "Las notas del plato", 300, required=False)
    if "quantity" in data:
        quantity = int_field(data, "quantity", "La cantidad", 0, MAX_QUANTITY)
        if quantity > line.quantity:
            raise ApiError("Para pedir más unidades, añade el plato a la comanda.")
        if quantity < billed:
            raise ApiError(
                f"De «{line.item_name}» ya hay {billed} en facturas. Anula esas facturas antes de bajar la cantidad.", 409
            )
        if quantity == 0:
            status = CANCELLED  # quitar el plato es cancelarlo
        else:
            line.quantity = quantity
    if status is not None:
        status = choice_field({"status": status}, "status", "El estado", LINE_STATUSES)
        if status == CANCELLED and billed > 0:
            raise ApiError(f"«{line.item_name}» ya está en una factura. Anúlala antes de cancelar el plato.", 409)
        if status != line.status:
            line.status = status
            line.status_updated_at = utcnow()


def update_order(order, data, user):
    """Cambia las notas de la comanda, sus platos (data['lines'] = [{id, quantity?, status?, notes?}]) y/o añade
    platos nuevos (data['add'] = [{item_id, quantity, notes?}]). Todo o nada."""
    _lock_table_of(order)
    if derive_status(order.lines) == "cancelada":
        raise ApiError("La comanda está cancelada: ya no se puede cambiar.", 409)
    if "requests" in data:
        order.requests = text_field(data, "requests", "Las notas", 300, required=False)
    changes = data.get("lines", [])
    if not isinstance(changes, list):
        raise ApiError("El formato de los platos no es válido.")
    lines_by_id = {line.id: line for line in order.lines}
    for change in changes:
        if not isinstance(change, dict):
            raise ApiError("El formato de los platos no es válido.")
        line = lines_by_id.get(id_field(change, "id", "El plato"))
        if line is None:
            raise ApiError("Ese plato no es de esta comanda.", 404)
        apply_line_changes(line, change)
    if data.get("add"):
        add_lines(order, parse_entries(data["add"], order.restaurant_id), user.id)
    db.session.commit()
    return order


def update_line(line, data):
    """Cambio rápido de un plato (por ejemplo, su estado desde la cocina)."""
    _lock_table_of(db.session.get(Order, line.order_id))
    apply_line_changes(line, data)
    db.session.commit()
    return db.session.get(Order, line.order_id)


def cancel_order(order):
    """Cancela todos los platos de la comanda. No se puede si alguno ya está en una factura."""
    _lock_table_of(order)
    live = [line for line in order.lines if line.status != CANCELLED]
    if not live:
        raise ApiError("La comanda ya estaba cancelada.", 409)
    amounts = line_amounts([line.id for line in live])
    if any(amounts.get(line.id, (0, 0))[0] > 0 for line in live):
        raise ApiError("Alguno de sus platos ya está en una factura. Anula esa factura antes de cancelar la comanda.", 409)
    for line in live:
        line.status = CANCELLED
        line.status_updated_at = utcnow()
    db.session.commit()
    return order
