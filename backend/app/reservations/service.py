"""Business rules for table reservations, overlap prevention, and timezone-aware cancellations."""

from datetime import date, datetime, time
from typing import Literal
from zoneinfo import ZoneInfo

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.sql import Select

from app.core.errors import ConflictError, NotFoundError, ValidationAppError
from app.core.locks import lock_row
from app.core.utils import utcnow
from app.customers.models import Customer
from app.reservations.models import Reservation
from app.reservations.schemas import ReservationCreate, ReservationResponse, ReservationUpdate
from app.restaurants.models import Restaurant
from app.tables.models import RestaurantTable

TAKEN = "Esa mesa ya está reservada en esa franja horaria. Elige otra mesa u otra hora."
CONFIRMED: Literal["confirmada"] = "confirmada"
CANCELLED: Literal["cancelada"] = "cancelada"


def parse_date_str(value: str | None) -> date:
    """Parse YYYY-MM-DD date string or raise ValidationAppError."""
    try:
        return datetime.strptime(str(value or ""), "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValidationAppError("La fecha no es válida. Usa el formato AAAA-MM-DD.") from exc


def parse_time_str(value: str | None) -> time:
    """Parse HH:MM time string or raise ValidationAppError."""
    try:
        return datetime.strptime(str(value or ""), "%H:%M").time()
    except ValueError as exc:
        raise ValidationAppError("La hora no es válida. Usa el formato HH:MM.") from exc


def _overlaps(start_a: time, dur_a: int, start_b: time, dur_b: int) -> bool:
    a0 = start_a.hour * 60 + start_a.minute
    a1 = a0 + dur_a
    b0 = start_b.hour * 60 + start_b.minute
    b1 = b0 + dur_b
    return a0 < b1 and b0 < a1


def reserved_table_ids(
    db: Session,
    table_ids: list[int],
    day: date,
    hour: time,
    duration_minutes: int = 90,
    exclude_id: int | None = None,
) -> set[int]:
    """Return subset of table_ids with an overlapping confirmed reservation on day."""
    if not table_ids:
        return set()
    stmt = sa.select(Reservation).where(
        Reservation.table_id.in_(table_ids),
        Reservation.date == day,
        Reservation.status == CONFIRMED,
    )
    if exclude_id is not None:
        stmt = stmt.where(Reservation.id != exclude_id)
    overlapping: set[int] = set()
    for existing in db.scalars(stmt):
        if _overlaps(hour, duration_minutes, existing.time, existing.duration_minutes):
            overlapping.add(existing.table_id)
    return overlapping


def _full_query() -> Select[Reservation, RestaurantTable, Restaurant, Customer]:
    return (
        sa.select(Reservation, RestaurantTable, Restaurant, Customer)
        .join(RestaurantTable, Reservation.table_id == RestaurantTable.id)
        .join(Restaurant, RestaurantTable.restaurant_id == Restaurant.id)
        .join(Customer, Reservation.customer_id == Customer.id)
    )


def _to_response(
    reservation: Reservation,
    table: RestaurantTable,
    restaurant: Restaurant,
    customer: Customer,
) -> ReservationResponse:
    status: Literal["confirmada", "cancelada"] = CONFIRMED if reservation.status == CONFIRMED else CANCELLED
    return ReservationResponse(
        id=reservation.id,
        date=reservation.date.isoformat(),
        time=reservation.time.strftime("%H:%M"),
        duration_minutes=reservation.duration_minutes,
        guests=reservation.guests,
        status=status,
        table_id=table.id,
        table=table.name,
        capacity=table.capacity,
        restaurant_id=restaurant.id,
        restaurant=restaurant.name,
        customer_id=customer.id,
        customer=customer.name,
    )


def full_response(db: Session, reservation_id: int) -> ReservationResponse:
    """Fetch joined reservation details or raise 404."""
    row = db.execute(_full_query().where(Reservation.id == reservation_id)).first()
    if row is None:
        raise NotFoundError("No encontrado.")
    return _to_response(row[0], row[1], row[2], row[3])


def customer_reservations(
    db: Session,
    customer_id: int,
    from_day: date | None = None,
) -> list[ReservationResponse]:
    """List confirmed reservations for a customer across active tables and restaurants."""
    stmt = _full_query().where(
        Reservation.customer_id == customer_id,
        Reservation.status == CONFIRMED,
        RestaurantTable.deleted_at.is_(None),
        Restaurant.deleted_at.is_(None),
    )
    if from_day is not None:
        stmt = stmt.where(Reservation.date >= from_day)
    rows = db.execute(stmt.order_by(Reservation.date, Reservation.time, Reservation.id)).all()
    return [_to_response(row[0], row[1], row[2], row[3]) for row in rows]


def restaurant_reservations(
    db: Session,
    restaurant_id: int,
    day: date,
    hour: time | None = None,
) -> list[ReservationResponse]:
    """List confirmed reservations for a restaurant on a given date (and optional time)."""
    stmt = _full_query().where(
        RestaurantTable.restaurant_id == restaurant_id,
        Reservation.date == day,
        Reservation.status == CONFIRMED,
        RestaurantTable.deleted_at.is_(None),
    )
    if hour is not None:
        stmt = stmt.where(Reservation.time == hour)
    rows = db.execute(stmt.order_by(Reservation.time, RestaurantTable.id)).all()
    return [_to_response(row[0], row[1], row[2], row[3]) for row in rows]


def _commit_or_conflict(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(TAKEN) from exc


def _bookable_table(db: Session, table_id: int) -> RestaurantTable | None:
    table = db.get(RestaurantTable, table_id)
    restaurant = db.get(Restaurant, table.restaurant_id) if table else None
    if table is None or table.deleted_at is not None or restaurant is None or restaurant.deleted_at is not None:
        return None
    return table


def _check_table_capacity(table: RestaurantTable, guests: int | None) -> None:
    if guests is not None and guests > table.capacity:
        raise ConflictError(f"La mesa solo tiene capacidad para {table.capacity} personas.")


def create_reservation(db: Session, payload: ReservationCreate) -> Reservation:
    """Create a confirmed reservation if table/customer are active, capacity fits, and slot has no overlap."""
    customer = db.get(Customer, payload.customer_id)
    table = _bookable_table(db, payload.table_id)
    if customer is None or customer.deleted_at is not None or table is None:
        raise NotFoundError("No se encontró el cliente o la mesa.")
    lock_row(db, table)
    _check_table_capacity(table, payload.guests)
    day = parse_date_str(payload.date)
    hour = parse_time_str(payload.time)
    if reserved_table_ids(db, [table.id], day, hour, duration_minutes=payload.duration_minutes):
        raise ConflictError(TAKEN)
    reservation = Reservation(
        table_id=table.id,
        customer_id=customer.id,
        date=day,
        time=hour,
        duration_minutes=payload.duration_minutes,
        guests=payload.guests,
    )
    db.add(reservation)
    _commit_or_conflict(db)
    return reservation


def update_reservation(
    db: Session,
    reservation: Reservation,
    payload: ReservationUpdate,
) -> Reservation:
    """Reschedule a confirmed reservation's date, time, duration, guests, or table."""
    if reservation.status != CONFIRMED:
        raise ConflictError("La reserva está cancelada: ya no se puede cambiar.")
    current_table = db.get(RestaurantTable, reservation.table_id)
    if current_table is None:
        raise NotFoundError("La mesa no existe.")
    table = current_table
    if payload.table_id is not None:
        new_table = _bookable_table(db, payload.table_id)
        if new_table is None or new_table.restaurant_id != current_table.restaurant_id:
            raise NotFoundError("La mesa no existe en este restaurante.")
        table = new_table
    lock_row(db, table)
    guests = payload.guests if "guests" in payload.model_fields_set else reservation.guests
    _check_table_capacity(table, guests)
    day = parse_date_str(payload.date) if payload.date is not None else reservation.date
    hour = parse_time_str(payload.time) if payload.time is not None else reservation.time
    duration = payload.duration_minutes if payload.duration_minutes is not None else reservation.duration_minutes
    if reserved_table_ids(db, [table.id], day, hour, duration_minutes=duration, exclude_id=reservation.id):
        raise ConflictError(TAKEN)
    reservation.table_id = table.id
    reservation.date = day
    reservation.time = hour
    reservation.duration_minutes = duration
    reservation.guests = guests
    _commit_or_conflict(db)
    return reservation


def cancel_reservation(db: Session, reservation: Reservation) -> Reservation:
    """Cancel a confirmed reservation (preserving historical row)."""
    if reservation.status != CONFIRMED:
        raise ConflictError("La reserva ya estaba cancelada.")
    reservation.status = CANCELLED
    reservation.cancelled_at = utcnow()
    db.commit()
    return reservation


def local_now(restaurant: Restaurant) -> tuple[date, time]:
    """Return current wall-clock (date, time) in the restaurant's IANA timezone."""
    now = datetime.now(ZoneInfo(restaurant.timezone))
    return now.date(), now.time().replace(second=0, microsecond=0)


def _future_reservations(
    db: Session,
    stmt: Select[Reservation, RestaurantTable, Restaurant, Customer],
) -> list[Reservation]:
    result: list[Reservation] = []
    for row in db.execute(stmt.where(Reservation.status == CONFIRMED)).all():
        reservation, restaurant = row[0], row[2]
        today, now_time = local_now(restaurant)
        if (reservation.date, reservation.time) >= (today, now_time):
            result.append(reservation)
    return result


def _cancel_future(
    db: Session,
    stmt: Select[Reservation, RestaurantTable, Restaurant, Customer],
) -> int:
    reservations = _future_reservations(db, stmt)
    now = utcnow()
    for reservation in reservations:
        reservation.status = CANCELLED
        reservation.cancelled_at = now
    return len(reservations)


def count_future_for_table(db: Session, table: RestaurantTable) -> int:
    """Count future confirmed reservations for a table."""
    return len(_future_reservations(db, _full_query().where(Reservation.table_id == table.id)))


def cancel_future_for_table(db: Session, table: RestaurantTable) -> int:
    """Cancel future confirmed reservations for a table (caller commits)."""
    return _cancel_future(db, _full_query().where(Reservation.table_id == table.id))


def cancel_future_for_restaurant(db: Session, restaurant: Restaurant) -> int:
    """Cancel future confirmed reservations for a restaurant (caller commits)."""
    return _cancel_future(db, _full_query().where(RestaurantTable.restaurant_id == restaurant.id))


def cancel_future_for_customer(db: Session, customer: Customer) -> int:
    """Cancel future confirmed reservations for a customer (caller commits)."""
    return _cancel_future(db, _full_query().where(Reservation.customer_id == customer.id))
