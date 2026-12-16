from flask import Blueprint, jsonify

from ..access.permissions import require, require_self
from ..core.queries import get_active
from ..core.validation import body
from ..users.models import User
from . import service
from .models import Restaurant

bp = Blueprint("restaurants", __name__)


@bp.get("/api/users/<int:user_id>/restaurants")
def list_user_restaurants(user_id):
    """Los restaurantes donde trabaja esta persona (solo los puede ver ella misma)."""
    require_self(user_id)
    get_active(User, user_id)
    return jsonify([service.restaurant_json(r) for r in service.user_restaurants(user_id)])


@bp.post("/api/users/<int:user_id>/restaurants")
def create_restaurant(user_id):
    """Cualquier persona puede crear un restaurante; queda como su propietario."""
    user = require_self(user_id)
    return jsonify(service.restaurant_json(service.create_restaurant(user, body()))), 201


@bp.get("/api/restaurants")
def list_restaurants():
    """Todos los restaurantes no archivados (lo usa la app de clientes)."""
    return jsonify([service.restaurant_json(r) for r in service.list_restaurants()])


@bp.get("/api/restaurants/<int:restaurant_id>")
def get_restaurant(restaurant_id):
    return jsonify(service.restaurant_json(get_active(Restaurant, restaurant_id)))


@bp.patch("/api/restaurants/<int:restaurant_id>")
def update_restaurant(restaurant_id):
    restaurant = get_active(Restaurant, restaurant_id)
    require(restaurant_id, "restaurant.manage")
    return jsonify(service.restaurant_json(service.update_restaurant(restaurant, body())))


@bp.delete("/api/restaurants/<int:restaurant_id>")
def delete_restaurant(restaurant_id):
    """Eliminar el restaurante: se archiva. 409 si tiene mesas ocupadas."""
    restaurant = get_active(Restaurant, restaurant_id)
    require(restaurant_id, "restaurant.manage")
    service.archive_restaurant(restaurant)
    return jsonify(deleted=True)
