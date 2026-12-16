"""Cocina: los platos que hay que preparar, por estado y por antigüedad.

Solo cuentan los platos de items.necesita_cocina que siguen en marcha (pedido, en preparación o listo para servir).
Quien tiene un rol «solo cocina» (el cocinero) solo ve estos platos en cualquier pantalla de comandas."""
from ..core.extensions import db
from ..core.utils import iso_utc, utcnow
from ..menu.models import Item
from ..orders.models import Order, OrderItem
from ..tables.models import RestaurantTable

ACTIVE_STATUSES = ("pedido", "en_preparacion", "listo_para_servir")


def kitchen_lines(restaurant_id):
    rows = (
        db.session.query(OrderItem, Order, RestaurantTable)
        .join(Order, Order.id == OrderItem.order_id)
        .join(Item, Item.id == OrderItem.item_id)
        .outerjoin(RestaurantTable, RestaurantTable.id == Order.table_id)
        .filter(Order.restaurant_id == restaurant_id, Item.necesita_cocina.is_(True), OrderItem.status.in_(ACTIVE_STATUSES))
        .order_by(OrderItem.created_at, OrderItem.id)
        .all()
    )
    return {
        "now": iso_utc(utcnow()),
        "lines": [
            {
                "id": line.id,
                "order_id": order.id,
                "table_id": order.table_id,
                "table": table.name if table is not None else None,
                "name": line.item_name,
                "quantity": line.quantity,
                "notes": line.notes,
                "status": line.status,
                "ordered_at": iso_utc(line.created_at),
                "status_updated_at": iso_utc(line.status_updated_at),
            }
            for line, order, table in rows
        ],
    }
