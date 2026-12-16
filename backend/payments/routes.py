from flask import Blueprint, jsonify

from ..access.permissions import require, require_member
from ..core.queries import get_active
from ..core.validation import body
from ..restaurants.models import Restaurant
from . import service

bp = Blueprint("payments", __name__)


@bp.get("/api/restaurants/<int:restaurant_id>/payment-methods")
def list_methods(restaurant_id):
    get_active(Restaurant, restaurant_id)
    require_member(restaurant_id)
    return jsonify([service.method_json(method) for method in service.list_methods(restaurant_id)])


@bp.post("/api/restaurants/<int:restaurant_id>/payment-methods")
def create_method(restaurant_id):
    restaurant = get_active(Restaurant, restaurant_id)
    require(restaurant_id, "payments.manage")
    return jsonify(service.method_json(service.create_method(restaurant, body()))), 201


@bp.delete("/api/payment-methods/<int:method_id>")
def delete_method(method_id):
    """Quitar el método de pago: se archiva."""
    method = service.get_method(method_id)
    require(method.restaurant_id, "payments.manage")
    service.archive_method(method)
    return jsonify(deleted=True)
