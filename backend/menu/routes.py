from flask import Blueprint, jsonify, request

from ..core.auth import login_required
from ..core.queries import get_active
from ..core.validation import body
from ..restaurants.models import Restaurant
from . import service

bp = Blueprint("menu", __name__)


@bp.get("/api/restaurants/<int:restaurant_id>/menu")
def list_menu(restaurant_id):
    """Platos del restaurante. Con ?archived=1, los retirados (para restaurarlos)."""
    get_active(Restaurant, restaurant_id)
    archived = request.args.get("archived") in ("1", "true")
    return jsonify([service.item_json(item) for item in service.list_menu(restaurant_id, archived)])


@bp.post("/api/restaurants/<int:restaurant_id>/menu")
@login_required
def create_item(restaurant_id):
    restaurant = get_active(Restaurant, restaurant_id)
    return jsonify(service.item_json(service.create_item(restaurant, body()))), 201


@bp.get("/api/menu/<int:item_id>")
@login_required
def get_item(item_id):
    return jsonify(service.item_json(service.get_item(item_id)))


@bp.patch("/api/menu/<int:item_id>")
@login_required
def update_item(item_id):
    item = service.update_item(service.get_item(item_id), body())
    return jsonify(service.item_json(item))


@bp.delete("/api/menu/<int:item_id>")
@login_required
def delete_item(item_id):
    """Retirar el plato: se archiva. 409 si está en platos sin cobrar."""
    service.archive_item(service.get_item(item_id))
    return jsonify(deleted=True)


@bp.post("/api/menu/<int:item_id>/restore")
@login_required
def restore_item(item_id):
    return jsonify(service.item_json(service.restore_item(item_id)))
