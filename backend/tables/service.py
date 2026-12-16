"""Reglas de negocio de las mesas.

Una mesa está ocupada mientras tenga platos sin cobrar (no cancelados). Cuando todo lo pedido está cobrado vuelve a
estar libre. El estado no se guarda en la tabla: se calcula, así nunca queda desincronizado."""
from ..billing.service import open_lines, pending_bills
from ..core.errors import ApiError
from ..core.extensions import db
from ..core.queries import active, get_active
from ..core.utils import utcnow
from ..core.validation import id_field, int_field, text_field
from ..orders.models import Order, OrderItem
from ..reservations.service import cancel_future_for_table, count_future_for_table
from ..restaurants.models import Restaurant
from .models import Facility, RestaurantTable


def get_table(table_id):
    """Una mesa no archivada de un restaurante no archivado."""
    table = get_active(RestaurantTable, table_id)
    get_active(Restaurant, table.restaurant_id)
    return table


def list_tables(restaurant_id):
    return active(RestaurantTable, RestaurantTable.restaurant_id == restaurant_id).order_by(RestaurantTable.id).all()


def occupied_table_ids(restaurant_id):
    rows = (
        open_lines()
        .join(Order, Order.id == OrderItem.order_id)
        .filter(Order.restaurant_id == restaurant_id, Order.table_id.isnot(None))
        .with_entities(Order.table_id)
        .distinct()
    )
    return {row[0] for row in rows}


def is_occupied(table_id):
    return open_lines().join(Order, Order.id == OrderItem.order_id).filter(Order.table_id == table_id).first() is not None


def table_json(table, occupied):
    return {
        "id": table.id,
        "restaurant_id": table.restaurant_id,
        "name": table.name,
        "capacity": table.capacity,
        "facility_id": table.facility_id,
        "status": "ocupada" if occupied else "libre",
    }


def table_detail_json(table):
    """Una mesa con sus facturas pendientes de cobro y el número de reservas futuras que tiene."""
    data = table_json(table, is_occupied(table.id))
    data["pending_bills"] = [{"id": bill.id, "total": float(bill.total)} for bill in pending_bills(table.id)]
    data["reservations"] = count_future_for_table(table)
    return data


def _facility_id(restaurant_id, data):
    """La zona de la mesa: de este restaurante y sin archivar, o ninguna."""
    value = data.get("facility_id")
    if value in (None, ""):
        return None
    facility = db.session.get(Facility, id_field(data, "facility_id", "La zona"))
    if facility is None or facility.deleted_at is not None or facility.restaurant_id != restaurant_id:
        raise ApiError("Esa zona no existe en este restaurante.", 404)
    return facility.id


def create_table(restaurant, data):
    table = RestaurantTable(
        restaurant_id=restaurant.id,
        name=text_field(data, "name", "El nombre de la mesa", 40),
        capacity=int_field(data, "capacity", "La capacidad", 1, 50),
        facility_id=_facility_id(restaurant.id, data),
    )
    db.session.add(table)
    db.session.commit()
    return table


def update_table(table, data):
    if "name" in data:
        table.name = text_field(data, "name", "El nombre de la mesa", 40)
    if "capacity" in data:
        table.capacity = int_field(data, "capacity", "La capacidad", 1, 50)
    if "facility_id" in data:
        table.facility_id = _facility_id(table.restaurant_id, data)
    db.session.commit()
    return table


def archive_table(table):
    """Eliminar una mesa: se archiva. No se puede si está ocupada. Sus reservas futuras se cancelan; las comandas y
    facturas antiguas se conservan (las facturas guardan el nombre de la mesa)."""
    if is_occupied(table.id):
        raise ApiError(
            "La mesa está ocupada: tiene platos sin cobrar. Cóbralos o cancélalos antes de eliminar la mesa.", 409
        )
    cancel_future_for_table(table)
    table.deleted_at = utcnow()
    db.session.commit()
