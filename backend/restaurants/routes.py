from flask import Blueprint, jsonify

from ..core.auth import login_required
from ..core.queries import get_active
from ..core.validation import body
from ..users.models import User
from . import service
from .models import Restaurant

bp = Blueprint("restaurants", __name__)


@bp.get("/api/users/<int:user_id>/restaurants")
@login_required
def list_user_restaurants(user_id):
    get_active(User, user_id)
    return jsonify([service.restaurant_json(r) for r in service.user_restaurants(user_id)])


@bp.post("/api/users/<int:user_id>/restaurants")
@login_required
def create_restaurant(user_id):
    user = get_active(User, user_id)
    return jsonify(service.restaurant_json(service.create_restaurant(user, body()))), 201


@bp.get("/api/restaurants")
def list_restaurants():
    """Todos los restaurantes no archivados (lo usa la app de clientes)."""
    return jsonify([service.restaurant_json(r) for r in service.list_restaurants()])


@bp.get("/api/restaurants/<int:restaurant_id>")
def get_restaurant(restaurant_id):
    return jsonify(service.restaurant_json(get_active(Restaurant, restaurant_id)))


@bp.patch("/api/restaurants/<int:restaurant_id>")
@login_required
def update_restaurant(restaurant_id):
    restaurant = service.update_restaurant(get_active(Restaurant, restaurant_id), body())
    return jsonify(service.restaurant_json(restaurant))


@bp.delete("/api/restaurants/<int:restaurant_id>")
@login_required
def delete_restaurant(restaurant_id):
    """Eliminar el restaurante: se archiva. 409 si tiene mesas ocupadas."""
    service.archive_restaurant(get_active(Restaurant, restaurant_id))
    return jsonify(deleted=True)
