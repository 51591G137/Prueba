"""Business rules for restaurant tables."""

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.billing.service import open_lines_query, pending_bills
from app.core.errors import ConflictError
from app.core.queries import get_active
from app.core.utils import utcnow
from app.orders.models import Order, OrderItem
from app.reservations.service import cancel_future_for_table, count_future_for_table
from app.restaurants.models import Restaurant
from app.tables.models import RestaurantTable
from app.tables.schemas import PendingBillSummary, TableCreate, TableDetailResponse, TableResponse, TableUpdate


def get_table(db: Session, table_id: int) -> RestaurantTable:
    """Fetch an active table belonging to an active restaurant."""
    table = get_active(db, RestaurantTable, table_id)
    get_active(db, Restaurant, table.restaurant_id)
    return table


def list_tables(db: Session, restaurant_id: int) -> list[RestaurantTable]:
    """List active tables for a restaurant ordered by ID."""
    return list(
        db.scalars(
            sa.select(RestaurantTable)
            .where(
                RestaurantTable.restaurant_id == restaurant_id,
                RestaurantTable.deleted_at.is_(None),
            )
            .order_by(RestaurantTable.id)
        )
    )


def occupied_table_ids(db: Session, restaurant_id: int) -> set[int]:
    """Return IDs of tables with unpaid non-cancelled order items."""
    rows = db.scalars(
        open_lines_query()
        .join(Order, Order.id == OrderItem.order_id)
        .where(Order.restaurant_id == restaurant_id, Order.table_id.isnot(None))
        .with_only_columns(Order.table_id)
        .distinct()
    )
    return {tid for tid in rows if tid is not None}


def is_occupied(db: Session, table_id: int) -> bool:
    """Return True if the table has any unpaid non-cancelled order items."""
    row = db.scalar(
        open_lines_query()
        .join(Order, Order.id == OrderItem.order_id)
        .where(Order.table_id == table_id)
        .with_only_columns(OrderItem.id)
        .limit(1)
    )
    return row is not None


def table_response(
    table: RestaurantTable,
    occupied: bool,
    reserved: bool | None = None,
) -> TableResponse:
    """Build TableResponse schema."""
    return TableResponse(
        id=table.id,
        restaurant_id=table.restaurant_id,
        name=table.name,
        capacity=table.capacity,
        status="ocupada" if occupied else "libre",
        reserved=reserved,
    )


def table_detail_response(db: Session, table: RestaurantTable) -> TableDetailResponse:
    """Build TableDetailResponse with pending bills and future reservations."""
    bills = pending_bills(db, table.id)
    return TableDetailResponse(
        id=table.id,
        restaurant_id=table.restaurant_id,
        name=table.name,
        capacity=table.capacity,
        status="ocupada" if is_occupied(db, table.id) else "libre",
        pending_bills=[PendingBillSummary(id=bill.id, total=bill.total) for bill in bills],
        reservations=count_future_for_table(db, table),
    )


def create_table(db: Session, restaurant: Restaurant, payload: TableCreate) -> RestaurantTable:
    """Create a new table inside a restaurant."""
    table = RestaurantTable(
        restaurant_id=restaurant.id,
        name=payload.name,
        capacity=payload.capacity,
    )
    db.add(table)
    db.commit()
    return table


def update_table(db: Session, table: RestaurantTable, payload: TableUpdate) -> RestaurantTable:
    """Update table name or capacity."""
    if payload.name is not None:
        table.name = payload.name
    if payload.capacity is not None:
        table.capacity = payload.capacity
    db.commit()
    return table


def archive_table(db: Session, table: RestaurantTable) -> None:
    """Soft-delete a free table and cancel its future reservations."""
    if is_occupied(db, table.id):
        raise ConflictError(
            "La mesa está ocupada: tiene platos sin cobrar. Cóbralos o cancélalos antes de eliminar la mesa."
        )
    cancel_future_for_table(db, table)
    table.deleted_at = utcnow()
    db.commit()
