"""Business rules for restaurant tables and facilities."""

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.billing.service import open_lines_query, pending_bills
from app.core.errors import ConflictError, NotFoundError
from app.core.queries import get_active
from app.core.utils import utcnow
from app.orders.models import Order, OrderItem
from app.reservations.service import cancel_future_for_table, count_future_for_table
from app.restaurants.models import Restaurant
from app.tables.models import Facility, RestaurantTable
from app.tables.schemas import (
    FacilityCreate,
    FacilityUpdate,
    PendingBillSummary,
    TableCreate,
    TableDetailResponse,
    TableResponse,
    TableUpdate,
)


def get_facility(db: Session, facility_id: int) -> Facility:
    """Fetch an active facility belonging to an active restaurant."""
    facility = get_active(db, Facility, facility_id)
    get_active(db, Restaurant, facility.restaurant_id)
    return facility


def list_facilities(db: Session, restaurant_id: int) -> list[Facility]:
    """List active facilities for a restaurant ordered alphabetically by name."""
    return list(
        db.scalars(
            sa.select(Facility)
            .where(Facility.restaurant_id == restaurant_id, Facility.deleted_at.is_(None))
            .order_by(Facility.name, Facility.id)
        )
    )


def _check_facility_name_free(
    db: Session,
    restaurant_id: int,
    name: str,
    exclude_id: int | None = None,
) -> None:
    for other in list_facilities(db, restaurant_id):
        if other.id != exclude_id and other.name.casefold() == name.casefold():
            raise ConflictError("Ya hay una zona con ese nombre.")


def create_facility(db: Session, restaurant: Restaurant, payload: FacilityCreate) -> Facility:
    """Create a restaurant zone/facility."""
    _check_facility_name_free(db, restaurant.id, payload.name)
    facility = Facility(
        restaurant_id=restaurant.id,
        name=payload.name,
        location_type=payload.location_type,
        description=payload.description,
    )
    db.add(facility)
    db.commit()
    return facility


def update_facility(db: Session, facility: Facility, payload: FacilityUpdate) -> Facility:
    """Update a restaurant zone/facility."""
    fields = payload.model_fields_set
    if "name" in fields and payload.name is not None:
        _check_facility_name_free(db, facility.restaurant_id, payload.name, exclude_id=facility.id)
        facility.name = payload.name
    if "location_type" in fields:
        facility.location_type = payload.location_type
    if "description" in fields:
        facility.description = payload.description
    db.commit()
    return facility


def archive_facility(db: Session, facility: Facility) -> None:
    """Soft-delete a facility and detach any active tables assigned to it."""
    db.execute(
        sa.update(RestaurantTable)
        .where(RestaurantTable.facility_id == facility.id, RestaurantTable.deleted_at.is_(None))
        .values(facility_id=None)
    )
    facility.deleted_at = utcnow()
    db.commit()


def _validate_facility_for_restaurant(db: Session, restaurant_id: int, facility_id: int | None) -> int | None:
    if facility_id is None:
        return None
    facility = db.get(Facility, facility_id)
    if facility is None or facility.deleted_at is not None or facility.restaurant_id != restaurant_id:
        raise NotFoundError("La zona no existe en este restaurante.")
    return facility.id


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
        facility_id=table.facility_id,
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
        facility_id=table.facility_id,
        name=table.name,
        capacity=table.capacity,
        status="ocupada" if is_occupied(db, table.id) else "libre",
        pending_bills=[PendingBillSummary(id=bill.id, total=bill.total) for bill in bills],
        reservations=count_future_for_table(db, table),
    )


def create_table(db: Session, restaurant: Restaurant, payload: TableCreate) -> RestaurantTable:
    """Create a new table inside a restaurant."""
    facility_id = _validate_facility_for_restaurant(db, restaurant.id, payload.facility_id)
    table = RestaurantTable(
        restaurant_id=restaurant.id,
        facility_id=facility_id,
        name=payload.name,
        capacity=payload.capacity,
    )
    db.add(table)
    db.commit()
    return table


def update_table(db: Session, table: RestaurantTable, payload: TableUpdate) -> RestaurantTable:
    """Update table name, capacity, or facility."""
    fields = payload.model_fields_set
    if "name" in fields and payload.name is not None:
        table.name = payload.name
    if "capacity" in fields and payload.capacity is not None:
        table.capacity = payload.capacity
    if "facility_id" in fields:
        table.facility_id = _validate_facility_for_restaurant(db, table.restaurant_id, payload.facility_id)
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
