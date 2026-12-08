"""Reglas de negocio de los métodos de pago."""
from ..core.errors import ApiError
from ..core.extensions import db
from ..core.queries import active, get_active
from ..core.utils import utcnow
from ..core.validation import text_field
from ..restaurants.models import Restaurant
from .models import PaymentMethod


def method_json(method):
    return {"id": method.id, "restaurant_id": method.restaurant_id, "name": method.name}


def list_methods(restaurant_id):
    return active(PaymentMethod, PaymentMethod.restaurant_id == restaurant_id).order_by(PaymentMethod.id).all()


def create_method(restaurant, data):
    name = text_field(data, "name", "El nombre del método de pago", 60)
    if any(method.name.casefold() == name.casefold() for method in list_methods(restaurant.id)):
        raise ApiError("Ya existe un método de pago con ese nombre.", 409)
    method = PaymentMethod(restaurant_id=restaurant.id, name=name)
    db.session.add(method)
    db.session.commit()
    return method


def get_method(method_id):
    method = get_active(PaymentMethod, method_id)
    get_active(Restaurant, method.restaurant_id)
    return method


def archive_method(method):
    """Dejar de ofrecer un método de pago: se archiva. Las facturas ya cobradas con él lo siguen mostrando."""
    method.deleted_at = utcnow()
    db.session.commit()
