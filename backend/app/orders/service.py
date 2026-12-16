"""Business rules for orders, bar orders, kitchen queue, and order items."""

from decimal import Decimal
from typing import Literal

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.access.models import Role
from app.billing.service import line_amounts, open_lines_query
from app.core.errors import ConflictError, NotFoundError, PermissionDeniedError, ValidationAppError
from app.core.locks import lock_row
from app.core.utils import iso_utc, line_total, money, utcnow
from app.menu.models import Item
from app.menu.service import unavailable_by_category
from app.orders.models import CANCELLED, Order, OrderItem
from app.orders.schemas import (
    KitchenItemResponse,
    LineStatusLiteral,
    OrderCreate,
    OrderEntryInput,
    OrderLineChangeInput,
    OrderLineResponse,
    OrderLineUpdate,
    OrderResponse,
    OrderStatusLiteral,
    OrderUpdate,
)
from app.restaurants.models import Restaurant
from app.tables.models import RestaurantTable
from app.users.models import User

MAX_QUANTITY = 99
PROGRESS = ("pedido", "en_preparacion", "listo_para_servir", "servido")
ACTIVE_PREP_STATUSES = ("pedido", "en_preparacion", "listo_para_servir")


def derive_status(lines: list[OrderItem]) -> OrderStatusLiteral:
    """Derive order status from the least-advanced non-cancelled line."""
    live = [line for line in lines if line.status != CANCELLED]
    if not live:
        return "cancelada"
    status = min((line.status for line in live), key=PROGRESS.index)
    return status  # type: ignore[return-value]


def _kitchen_item_ids(db: Session, lines: list[OrderItem]) -> set[int]:
    item_ids = {line.item_id for line in lines if line.item_id is not None}
    if not item_ids:
        return set()
    return set(db.scalars(sa.select(Item.id).where(Item.id.in_(list(item_ids)), Item.necesita_cocina.is_(True))))


def line_response(
    line: OrderItem,
    amounts: dict[int, tuple[int, int]],
    kitchen_ids: set[int] | None = None,
) -> OrderLineResponse:
    """Build OrderLineResponse schema."""
    billed, paid = amounts.get(line.id, (0, 0))
    cancelled = line.status == CANCELLED
    status: LineStatusLiteral = line.status  # type: ignore[assignment]
    needs_kitchen = line.item_id in kitchen_ids if (kitchen_ids is not None and line.item_id is not None) else True
    return OrderLineResponse(
        id=line.id,
        item_id=line.item_id,
        name=line.item_name,
        unit_price=line.unit_price,
        tax_rate=money(line.tax_rate),
        quantity=line.quantity,
        status=status,
        notes=line.notes,
        needs_kitchen=needs_kitchen,
        billed_quantity=billed,
        paid_quantity=paid,
        unbilled_quantity=0 if cancelled else max(line.quantity - billed, 0),
        subtotal=line_total(line.unit_price, line.quantity),
    )


def order_response(
    db: Session,
    order: Order,
    amounts: dict[int, tuple[int, int]] | None = None,
    kitchen_ids: set[int] | None = None,
) -> OrderResponse:
    """Build OrderResponse schema with exact Decimal total."""
    if amounts is None:
        amounts = line_amounts(db, [line.id for line in order.lines])
    if kitchen_ids is None:
        kitchen_ids = _kitchen_item_ids(db, order.lines)
    total = sum(
        (line_total(line.unit_price, line.quantity) for line in order.lines if line.status != CANCELLED),
        Decimal("0.00"),
    )
    return OrderResponse(
        id=order.id,
        restaurant_id=order.restaurant_id,
        table_id=order.table_id,
        user_id=order.user_id,
        customer_id=order.customer_id,
        created_at=iso_utc(order.created_at),
        requests=order.requests,
        status=derive_status(order.lines),
        lines=[line_response(line, amounts, kitchen_ids) for line in order.lines],
        total=money(total),
    )


def scope_orders_for_role(role: Role, orders: list[OrderResponse]) -> list[OrderResponse]:
    """Restrict kitchen_only roles to kitchen-prepared lines and recompute Decimal total."""
    if not role.kitchen_only:
        return orders
    scoped: list[OrderResponse] = []
    for order in orders:
        lines = [line for line in order.lines if line.needs_kitchen]
        if not lines:
            continue
        total = sum(
            (Decimal(str(line.subtotal)) for line in lines if line.status != CANCELLED),
            Decimal("0.00"),
        )
        scoped.append(order.model_copy(update={"lines": lines, "total": money(total)}))
    return scoped


def order_has_any_billed_lines(db: Session, order: Order) -> bool:
    """Return True if any line of the order already has billed units."""
    amounts = line_amounts(db, [line.id for line in order.lines])
    return any(billed > 0 for billed, _paid in amounts.values())


def assert_kitchen_only_lines(db: Session, role: Role, lines: list[OrderItem]) -> None:
    """Ensure kitchen_only roles only mutate lines for dishes prepared in kitchen."""
    if not role.kitchen_only or not lines:
        return
    kitchen_ids = _kitchen_item_ids(db, lines)
    if any(line.item_id not in kitchen_ids for line in lines):
        raise PermissionDeniedError("Solo puedes cambiar los platos que pasan por cocina.")


def get_order(db: Session, order_id: int) -> Order:
    """Fetch an order belonging to an active restaurant or raise 404."""
    order = db.get(Order, order_id)
    restaurant = db.get(Restaurant, order.restaurant_id) if order else None
    if order is None or restaurant is None or restaurant.deleted_at is not None:
        raise NotFoundError("No encontrado.")
    return order


def get_line(db: Session, line_id: int) -> OrderItem:
    """Fetch an order line belonging to an active restaurant or raise 404."""
    line = db.get(OrderItem, line_id)
    if line is None:
        raise NotFoundError("No encontrado.")
    get_order(db, line.order_id)
    return line


def open_orders(db: Session, table_id: int) -> list[OrderResponse]:
    """Return table orders that still have unpaid non-cancelled items."""
    order_ids = list(
        db.scalars(
            open_lines_query()
            .join(Order, Order.id == OrderItem.order_id)
            .where(Order.table_id == table_id)
            .with_only_columns(OrderItem.order_id)
            .distinct()
        )
    )
    orders = list(db.scalars(sa.select(Order).where(Order.id.in_(order_ids)).order_by(Order.id))) if order_ids else []
    all_lines = [line for order in orders for line in order.lines]
    amounts = line_amounts(db, [line.id for line in all_lines])
    kitchen_ids = _kitchen_item_ids(db, all_lines)
    return [order_response(db, order, amounts, kitchen_ids) for order in orders]


def open_bar_orders(db: Session, restaurant_id: int) -> list[OrderResponse]:
    """Return bar orders (table_id IS NULL) that still have unpaid non-cancelled items."""
    order_ids = list(
        db.scalars(
            open_lines_query()
            .join(Order, Order.id == OrderItem.order_id)
            .where(Order.restaurant_id == restaurant_id, Order.table_id.is_(None))
            .with_only_columns(OrderItem.order_id)
            .distinct()
        )
    )
    orders = list(db.scalars(sa.select(Order).where(Order.id.in_(order_ids)).order_by(Order.id))) if order_ids else []
    all_lines = [line for order in orders for line in order.lines]
    amounts = line_amounts(db, [line.id for line in all_lines])
    kitchen_ids = _kitchen_item_ids(db, all_lines)
    return [order_response(db, order, amounts, kitchen_ids) for order in orders]


def kitchen_queue(
    db: Session,
    restaurant_id: int,
    *,
    station: Literal["cocina", "barra", "todos"] = "cocina",
    status: LineStatusLiteral | None = None,
    kitchen_only: bool = False,
) -> list[KitchenItemResponse]:
    """Return active kitchen/bar order lines ordered oldest first (P1.4)."""
    if kitchen_only and station == "barra":
        return []
    necesita_col = sa.func.coalesce(Item.necesita_cocina, sa.true())
    stmt = (
        sa.select(OrderItem, Order, RestaurantTable.name, necesita_col)
        .join(Order, Order.id == OrderItem.order_id)
        .outerjoin(Item, Item.id == OrderItem.item_id)
        .outerjoin(RestaurantTable, RestaurantTable.id == Order.table_id)
        .where(Order.restaurant_id == restaurant_id)
    )
    if status is not None:
        stmt = stmt.where(OrderItem.status == status)
    else:
        stmt = stmt.where(OrderItem.status.in_(ACTIVE_PREP_STATUSES))

    if kitchen_only or station == "cocina":
        stmt = stmt.where(necesita_col.is_(True))
    elif station == "barra":
        stmt = stmt.where(necesita_col.is_(False))

    rows = db.execute(stmt.order_by(OrderItem.created_at, OrderItem.id)).all()
    result: list[KitchenItemResponse] = []
    for row in rows:
        line, order, table_name, needs_kitchen = row[0], row[1], row[2], bool(row[3])
        line_status: LineStatusLiteral = line.status  # type: ignore[assignment]
        result.append(
            KitchenItemResponse(
                line_id=line.id,
                order_id=order.id,
                table_id=order.table_id,
                table_name=table_name or "Barra",
                item_id=line.item_id,
                item_name=line.item_name,
                quantity=line.quantity,
                status=line_status,
                notes=line.notes,
                order_requests=order.requests,
                necesita_cocina=needs_kitchen,
                created_at=iso_utc(line.created_at),
                status_updated_at=iso_utc(line.status_updated_at),
            )
        )
    return result


def parse_entries(
    db: Session,
    entries: list[OrderEntryInput],
    restaurant_id: int,
) -> list[tuple[Item, int, str | None]]:
    """Aggregate repeated item IDs and verify items exist and are active."""
    wanted_qty: dict[int, int] = {}
    wanted_notes: dict[int, str | None] = {}
    for entry in entries:
        prev_qty = wanted_qty.get(entry.item_id, 0)
        if prev_qty + entry.quantity > MAX_QUANTITY:
            raise ValidationAppError(f"La cantidad máxima de cada plato es {MAX_QUANTITY}.")
        wanted_qty[entry.item_id] = prev_qty + entry.quantity
        wanted_notes[entry.item_id] = wanted_notes.get(entry.item_id) or entry.notes

    items = {
        item.id: item
        for item in db.scalars(
            sa.select(Item).where(
                Item.id.in_(list(wanted_qty)),
                Item.restaurant_id == restaurant_id,
                Item.deleted_at.is_(None),
            )
        )
    }
    if len(items) != len(wanted_qty):
        raise NotFoundError("Algún plato ya no existe en el menú de este restaurante.")
    blocked = unavailable_by_category(db, list(items))
    for item in items.values():
        if not item.active or item.id in blocked:
            raise ConflictError(f"«{item.name}» no está disponible ahora.")
    return [(items[iid], qty, wanted_notes[iid]) for iid, qty in wanted_qty.items()]


def add_lines(order: Order, entries: list[tuple[Item, int, str | None]], user_id: int) -> None:
    """Append items to an order, merging into pending lines with matching price, tax_rate, and notes."""
    for item, quantity, notes in entries:
        for line in order.lines:
            if (
                line.item_id == item.id
                and line.status == "pedido"
                and money(line.unit_price) == money(item.price)
                and money(line.tax_rate) == money(item.tax_rate)
                and (line.notes or None) == (notes or None)
            ):
                if line.quantity + quantity > MAX_QUANTITY:
                    raise ValidationAppError(f"La cantidad máxima de cada plato es {MAX_QUANTITY}.")
                line.quantity += quantity
                break
        else:
            order.lines.append(
                OrderItem(
                    item_id=item.id,
                    user_id=user_id,
                    item_name=item.name,
                    unit_price=money(item.price),
                    tax_rate=money(item.tax_rate),
                    quantity=quantity,
                    notes=notes,
                )
            )


def _lock_table_of(db: Session, order: Order) -> None:
    if order.table_id is not None:
        table = db.get(RestaurantTable, order.table_id)
        if table is not None:
            lock_row(db, table)
    else:
        restaurant = db.get(Restaurant, order.restaurant_id)
        if restaurant is not None:
            lock_row(db, restaurant)


def create_order(db: Session, table: RestaurantTable, user: User, payload: OrderCreate) -> Order:
    """Create a new table order attributed to the authenticated user."""
    lock_row(db, table)
    entries = parse_entries(db, payload.items, table.restaurant_id)
    order = Order(
        restaurant_id=table.restaurant_id,
        table_id=table.id,
        user_id=user.id,
        requests=payload.requests,
    )
    db.add(order)
    add_lines(order, entries, user.id)
    db.commit()
    return order


def create_bar_order(db: Session, restaurant: Restaurant, user: User, payload: OrderCreate) -> Order:
    """Create a new bar/counter order (table_id=None) attributed to the authenticated user."""
    lock_row(db, restaurant)
    entries = parse_entries(db, payload.items, restaurant.id)
    order = Order(
        restaurant_id=restaurant.id,
        table_id=None,
        user_id=user.id,
        requests=payload.requests,
    )
    db.add(order)
    add_lines(order, entries, user.id)
    db.commit()
    return order


def apply_line_changes(
    db: Session,
    line: OrderItem,
    change: OrderLineChangeInput | OrderLineUpdate,
) -> None:
    """Apply notes, quantity reduction, or status change to an order line (without committing)."""
    if line.status == CANCELLED:
        raise ConflictError("El plato está cancelado: ya no se puede cambiar.")
    billed = line_amounts(db, [line.id]).get(line.id, (0, 0))[0]
    fields = change.model_fields_set
    status = change.status

    if "notes" in fields:
        line.notes = change.notes
    if "quantity" in fields and change.quantity is not None:
        if change.quantity > line.quantity:
            raise ValidationAppError("Para pedir más unidades, añade el plato a la comanda.")
        if change.quantity < billed:
            raise ConflictError(
                f"De «{line.item_name}» ya hay {billed} en facturas. Anula esas facturas antes de bajar la cantidad."
            )
        if change.quantity == 0:
            status = "cancelado"
        else:
            line.quantity = change.quantity
    if status is not None:
        if status == CANCELLED and billed > 0:
            raise ConflictError(f"«{line.item_name}» ya está en una factura. Anúlala antes de cancelar el plato.")
        if status != line.status:
            line.status = status
            line.status_updated_at = utcnow()


def update_order(db: Session, order: Order, user: User, payload: OrderUpdate) -> Order:
    """Atomically update order requests, existing lines, and/or add new items."""
    _lock_table_of(db, order)
    if derive_status(order.lines) == "cancelada":
        raise ConflictError("La comanda está cancelada: ya no se puede cambiar.")
    try:
        if "requests" in payload.model_fields_set:
            order.requests = payload.requests
        lines_by_id = {line.id: line for line in order.lines}
        for change in payload.lines:
            line = lines_by_id.get(change.id)
            if line is None:
                raise NotFoundError("Ese plato no es de esta comanda.")
            apply_line_changes(db, line, change)
        if payload.add:
            entries = parse_entries(db, payload.add, order.restaurant_id)
            add_lines(order, entries, user.id)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return order


def update_line(db: Session, line: OrderItem, payload: OrderLineUpdate) -> Order:
    """Quick update of a single order line."""
    order = get_order(db, line.order_id)
    _lock_table_of(db, order)
    apply_line_changes(db, line, payload)
    db.commit()
    return order


def cancel_order(db: Session, order: Order) -> Order:
    """Cancel all live lines of an order unless any item is already billed."""
    _lock_table_of(db, order)
    live = [line for line in order.lines if line.status != CANCELLED]
    if not live:
        raise ConflictError("La comanda ya estaba cancelada.")
    amounts = line_amounts(db, [line.id for line in live])
    if any(amounts.get(line.id, (0, 0))[0] > 0 for line in live):
        raise ConflictError(
            "Alguno de sus platos ya está en una factura. Anula esa factura antes de cancelar la comanda."
        )
    now = utcnow()
    for line in live:
        line.status = CANCELLED
        line.status_updated_at = now
    db.commit()
    return order
