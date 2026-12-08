"""Reglas de negocio de los restaurantes."""
from zoneinfo import ZoneInfo

from ..access.models import Membership
from ..access.service import add_member
from ..core.errors import ApiError
from ..core.extensions import db
from ..core.queries import active
from ..core.utils import utcnow
from ..core.validation import text_field
from ..reservations.service import cancel_future_for_restaurant
from ..tables.service import occupied_table_ids
from .models import Restaurant

DEFAULT_TIMEZONE = "Europe/Madrid"


def restaurant_json(restaurant):
    return {
        "id": restaurant.id,
        "name": restaurant.name,
        "address": restaurant.address,
        "phone": restaurant.phone,
        "timezone": restaurant.timezone,
    }


def list_restaurants():
    return active(Restaurant).order_by(Restaurant.id).all()


def user_restaurants(user_id):
    """Restaurantes donde la persona trabaja ahora (pertenencia sin terminar) y que no están archivados."""
    return (
        Restaurant.query.join(Membership, Membership.restaurant_id == Restaurant.id)
        .filter(Membership.user_id == user_id, Membership.ended_at.is_(None), Restaurant.deleted_at.is_(None))
        .order_by(Restaurant.id)
        .all()
    )


def timezone_field(data):
    value = data.get("timezone")
    value = value.strip() if isinstance(value, str) else ""
    if not value:
        return DEFAULT_TIMEZONE
    try:
        ZoneInfo(value)
    except Exception:  # zona inexistente o con formato raro
        raise ApiError("La zona horaria no es válida. Usa un nombre como Europe/Madrid o Atlantic/Canary.")
    return value


def create_restaurant(user, data):
    """Crea el restaurante y deja a quien lo crea como propietario, en la misma operación."""
    restaurant = Restaurant(
        name=text_field(data, "name", "El nombre", 120),
        address=text_field(data, "address", "La dirección", 200, required=False),
        phone=text_field(data, "phone", "El teléfono", 30, required=False),
        timezone=timezone_field(data),
    )
    db.session.add(restaurant)
    db.session.flush()
    add_member(user, restaurant, "owner")
    db.session.commit()
    return restaurant


def update_restaurant(restaurant, data):
    if "name" in data:
        restaurant.name = text_field(data, "name", "El nombre", 120)
    if "address" in data:
        restaurant.address = text_field(data, "address", "La dirección", 200, required=False)
    if "phone" in data:
        restaurant.phone = text_field(data, "phone", "El teléfono", 30, required=False)
    if "timezone" in data:
        restaurant.timezone = timezone_field(data)
    db.session.commit()
    return restaurant


def archive_restaurant(restaurant):
    """Eliminar un restaurante: se archiva solo esta fila y todo lo de dentro queda oculto (se entra siempre por el
    restaurante). No se puede con mesas ocupadas. Sus reservas futuras se cancelan."""
    if occupied_table_ids(restaurant.id):
        raise ApiError("Hay mesas ocupadas: cobra o cancela antes sus platos pendientes.", 409)
    cancel_future_for_restaurant(restaurant)
    restaurant.deleted_at = utcnow()
    db.session.commit()
