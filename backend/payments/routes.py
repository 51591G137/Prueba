from flask import Blueprint, jsonify

from ..core.auth import login_required
from ..core.queries import get_active
from ..core.validation import body
from ..restaurants.models import Restaurant
from . import service

bp = Blueprint("payments", __name__)


@bp.get("/api/restaurants/<int:restaurant_id>/payment-methods")
@login_required
def list_methods(restaurant_id):
    get_active(Restaurant, restaurant_id)
    return jsonify([service.method_json(method) for method in service.list_methods(restaurant_id)])


@bp.post("/api/restaurants/<int:restaurant_id>/payment-methods")
@login_required
def create_method(restaurant_id):
    restaurant = get_active(Restaurant, restaurant_id)
    return jsonify(service.method_json(service.create_method(restaurant, body()))), 201


@bp.delete("/api/payment-methods/<int:method_id>")
@login_required
def delete_method(method_id):
    """Quitar el método de pago: se archiva."""
    service.archive_method(service.get_method(method_id))
    return jsonify(deleted=True)
