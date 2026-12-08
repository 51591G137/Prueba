"""Reglas de negocio de las reservas. Una reserva no se borra: se cancela (queda con su fecha de cancelación)."""
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy.exc import IntegrityError

from ..core.errors import ApiError
from ..core.extensions import db
from ..core.utils import utcnow
from ..core.validation import id_field, parse_date, parse_time
from ..customers.models import Customer
from ..restaurants.models import Restaurant
from ..tables.models import RestaurantTable
from .models import Reservation

TAKEN = "Esa mesa ya está reservada a esa hora. Elige otra mesa u otra hora."
CONFIRMED, CANCELLED = "confirmada", "cancelada"


def reserved_table_ids(table_ids, day, hour, exclude_id=None):
    """Mesas (de entre table_ids) ya reservadas en esa franja. exclude_id ignora una reserva (al editarla)."""
    if not table_ids:
        return set()
    query = Reservation.query.filter(
        Reservation.table_id.in_(list(table_ids)),
        Reservation.date == day,
        Reservation.time == hour,
        Reservation.status == CONFIRMED,
    )
    if exclude_id is not None:
        query = query.filter(Reservation.id != exclude_id)
    return {reservation.table_id for reservation in query}


def full_query():
    """Reservas con su mesa, su restaurante y su cliente."""
    return (
        db.session.query(Reservation, RestaurantTable, Restaurant, Customer)
        .join(RestaurantTable, Reservation.table_id == RestaurantTable.id)
        .join(Restaurant, RestaurantTable.restaurant_id == Restaurant.id)
        .join(Customer, Reservation.customer_id == Customer.id)
    )


def reservation_json(reservation, table, restaurant, customer):
    return {
        "id": reservation.id,
        "date": reservation.date.isoformat(),
        "time": reservation.time.strftime("%H:%M"),
        "status": reservation.status,
        "table_id": table.id,
        "table": table.name,
        "capacity": table.capacity,
        "restaurant_id": restaurant.id,
        "restaurant": restaurant.name,
        "customer_id": customer.id,
        "customer": customer.name,
    }


def full_json(reservation_id):
    row = full_query().filter(Reservation.id == reservation_id).first()
    if row is None:
        raise ApiError("No encontrado.", 404)
    return reservation_json(*row)


def customer_reservations(customer_id, from_day=None):
    """Reservas confirmadas de un cliente (de restaurantes y mesas que siguen existiendo)."""
    query = full_query().filter(
        Reservation.customer_id == customer_id,
        Reservation.status == CONFIRMED,
        RestaurantTable.deleted_at.is_(None),
        Restaurant.deleted_at.is_(None),
    )
    if from_day is not None:
        query = query.filter(Reservation.date >= from_day)
    rows = query.order_by(Reservation.date, Reservation.time, Reservation.id).all()
    return [reservation_json(*row) for row in rows]


def restaurant_reservations(restaurant_id, day, hour=None):
    query = full_query().filter(
        RestaurantTable.restaurant_id == restaurant_id,
        Reservation.date == day,
        Reservation.status == CONFIRMED,
        RestaurantTable.deleted_at.is_(None),
    )
    if hour is not None:
        query = query.filter(Reservation.time == hour)
    rows = query.order_by(Reservation.time, RestaurantTable.id).all()
    return [reservation_json(*row) for row in rows]


def _commit_or_conflict():
    try:
        db.session.commit()
    except IntegrityError:  # otra persona la reservó justo a la vez
        db.session.rollback()
        raise ApiError(TAKEN, 409)


def _bookable_table(table_id):
    """Mesa no archivada de un restaurante no archivado."""
    table = db.session.get(RestaurantTable, table_id)
    restaurant = db.session.get(Restaurant, table.restaurant_id) if table else None
    if table is None or table.deleted_at is not None or restaurant.deleted_at is not None:
        return None
    return table


def create_reservation(data):
    customer = db.session.get(Customer, id_field(data, "customer_id", "El cliente"))
    table = _bookable_table(id_field(data, "table_id", "La mesa"))
    if customer is None or customer.deleted_at is not None or table is None:
        raise ApiError("No se encontró el cliente o la mesa.", 404)
    day = parse_date(data.get("date"))
    hour = parse_time(data.get("time"))
    if reserved_table_ids([table.id], day, hour):
        raise ApiError(TAKEN, 409)
    reservation = Reservation(table_id=table.id, customer_id=customer.id, date=day, time=hour)
    db.session.add(reservation)
    _commit_or_conflict()
    return reservation


def update_reservation(reservation, data):
    """Cambia la fecha, la hora y/o la mesa (que debe ser del mismo restaurante)."""
    if reservation.status != CONFIRMED:
        raise ApiError("La reserva está cancelada: ya no se puede cambiar.", 409)
    table = db.session.get(RestaurantTable, reservation.table_id)
    if "table_id" in data:
        new_table = _bookable_table(id_field(data, "table_id", "La mesa"))
        if new_table is None or new_table.restaurant_id != table.restaurant_id:
            raise ApiError("La mesa no existe en este restaurante.", 404)
        table = new_table
    day = parse_date(data["date"]) if "date" in data else reservation.date
    hour = parse_time(data["time"]) if "time" in data else reservation.time
    if reserved_table_ids([table.id], day, hour, exclude_id=reservation.id):
        raise ApiError(TAKEN, 409)
    reservation.table_id, reservation.date, reservation.time = table.id, day, hour
    _commit_or_conflict()
    return reservation


def cancel_reservation(reservation):
    if reservation.status != CONFIRMED:
        raise ApiError("La reserva ya estaba cancelada.", 409)
    reservation.status = CANCELLED
    reservation.cancelled_at = utcnow()
    db.session.commit()
    return reservation


# --- Cancelaciones en bloque (al archivar una mesa o un restaurante, o al eliminar a un cliente) -------------
def local_now(restaurant):
    """Fecha y hora de ahora en la zona horaria del restaurante."""
    now = datetime.now(ZoneInfo(restaurant.timezone))
    return now.date(), now.time().replace(second=0, microsecond=0)


def _future(query):
    """Reservas confirmadas que aún no han llegado (comparando con la hora del restaurante)."""
    result = []
    for reservation, _table, restaurant, _customer in query.filter(Reservation.status == CONFIRMED).all():
        today, now_time = local_now(restaurant)
        if (reservation.date, reservation.time) >= (today, now_time):
            result.append(reservation)
    return result


def _cancel_future(query):
    """Cancela las reservas futuras. No confirma: lo hace quien llama."""
    reservations = _future(query)
    for reservation in reservations:
        reservation.status = CANCELLED
        reservation.cancelled_at = utcnow()
    return len(reservations)


def count_future_for_table(table):
    return len(_future(full_query().filter(Reservation.table_id == table.id)))


def cancel_future_for_table(table):
    return _cancel_future(full_query().filter(Reservation.table_id == table.id))


def cancel_future_for_restaurant(restaurant):
    return _cancel_future(full_query().filter(RestaurantTable.restaurant_id == restaurant.id))


def cancel_future_for_customer(customer):
    return _cancel_future(full_query().filter(Reservation.customer_id == customer.id))
