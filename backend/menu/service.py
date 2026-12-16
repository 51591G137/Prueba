"""Reglas de negocio del menú.

El precio y el nombre de un plato pueden cambiar cuando se quiera sin afectar a nada anterior: las líneas de comanda y de
factura guardan copia. Un plato retirado se archiva (no se borra) y se puede restaurar o volver a crear con otro ID."""
from sqlalchemy.exc import IntegrityError

from ..billing.service import open_lines
from ..core.errors import ApiError
from ..core.extensions import db
from ..core.queries import get_active
from ..core.utils import utcnow
from ..core.validation import bool_field, price_field, text_field
from .availability import availability, category_ids_by_item
from ..orders.models import OrderItem
from ..restaurants.models import Restaurant
from .models import Item

NAME_TAKEN = "Ya hay un plato con ese nombre en el menú."


def items_json(items):
    """Los platos con su disponibilidad real (activo y no agotado por categorías) y sus categorías."""
    free, categories = availability(items), category_ids_by_item([item.id for item in items])
    return [
        {
            "id": item.id,
            "restaurant_id": item.restaurant_id,
            "name": item.name,
            "description": item.description,
            "price": float(item.price),
            "active": item.active,
            "available": free[item.id],
            "necesita_cocina": item.necesita_cocina,
            "category_ids": categories.get(item.id, []),
            "archived": item.deleted_at is not None,
        }
        for item in items
    ]


def item_json(item):
    return items_json([item])[0]


def get_item(item_id):
    item = get_active(Item, item_id)
    get_active(Restaurant, item.restaurant_id)
    return item


def list_menu(restaurant_id, archived=False):
    condition = Item.deleted_at.isnot(None) if archived else Item.deleted_at.is_(None)
    return Item.query.filter(Item.restaurant_id == restaurant_id, condition).order_by(Item.id).all()


def _check_name_free(restaurant_id, name, exclude_id=None):
    for other in list_menu(restaurant_id):
        if other.id != exclude_id and other.name.casefold() == name.casefold():
            raise ApiError(NAME_TAKEN, 409)


def _commit():
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ApiError(NAME_TAKEN, 409)


def create_item(restaurant, data):
    name = text_field(data, "name", "El nombre del plato", 120)
    _check_name_free(restaurant.id, name)
    item = Item(
        restaurant_id=restaurant.id,
        name=name,
        description=text_field(data, "description", "La descripción", 300, required=False),
        price=price_field(data),
        active=bool_field(data, "active", "Disponible") if "active" in data else True,
        necesita_cocina=bool_field(data, "necesita_cocina", "Se prepara en cocina") if "necesita_cocina" in data else True,
    )
    db.session.add(item)
    _commit()
    return item


def update_item(item, data):
    """Cambiar el precio o el nombre no afecta a las comandas y facturas ya hechas."""
    if "name" in data:
        name = text_field(data, "name", "El nombre del plato", 120)
        _check_name_free(item.restaurant_id, name, exclude_id=item.id)
        item.name = name
    if "description" in data:
        item.description = text_field(data, "description", "La descripción", 300, required=False)
    if "price" in data:
        item.price = price_field(data)
    if "active" in data:
        item.active = bool_field(data, "active", "Disponible")
    if "necesita_cocina" in data:
        item.necesita_cocina = bool_field(data, "necesita_cocina", "Se prepara en cocina")
    _commit()
    return item


def archive_item(item):
    """Retirar un plato para siempre: se archiva. No se puede mientras esté en platos sin cobrar de comandas abiertas."""
    pending = open_lines().filter(OrderItem.item_id == item.id).count()
    if pending:
        raise ApiError(
            f"Este plato está en {pending} plato(s) de comandas sin cobrar. Cóbralos o cancélalos antes de retirarlo.", 409
        )
    item.deleted_at = utcnow()
    db.session.commit()


def restore_item(item_id):
    """Vuelve a ofrecer un plato archivado (mismo ID, con su historial). Solo si no hay otro activo con ese nombre."""
    item = db.session.get(Item, item_id)
    restaurant = db.session.get(Restaurant, item.restaurant_id) if item else None
    if item is None or item.deleted_at is None or restaurant.deleted_at is not None:
        raise ApiError("No encontrado.", 404)
    _check_name_free(item.restaurant_id, item.name)
    item.deleted_at = None
    _commit()
    return item
