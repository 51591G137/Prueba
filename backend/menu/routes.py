from flask import Blueprint, jsonify, request

from ..access.permissions import require
from ..core.errors import ApiError
from ..core.extensions import db
from ..core.queries import get_active
from ..core.validation import body
from ..restaurants.models import Restaurant
from . import service
from .models import Item

bp = Blueprint("menu", __name__)


@bp.get("/api/restaurants/<int:restaurant_id>/menu")
def list_menu(restaurant_id):
    """Platos del restaurante (público). Con ?archived=1, los retirados, para restaurarlos (solo quien gestiona el menú)."""
    get_active(Restaurant, restaurant_id)
    archived = request.args.get("archived") in ("1", "true")
    if archived:
        require(restaurant_id, "menu.manage")
    return jsonify(service.items_json(service.list_menu(restaurant_id, archived)))


@bp.post("/api/restaurants/<int:restaurant_id>/menu")
def create_item(restaurant_id):
    restaurant = get_active(Restaurant, restaurant_id)
    require(restaurant_id, "menu.manage")
    return jsonify(service.item_json(service.create_item(restaurant, body()))), 201


@bp.get("/api/menu/<int:item_id>")
def get_item(item_id):
    return jsonify(service.item_json(service.get_item(item_id)))


@bp.patch("/api/menu/<int:item_id>")
def update_item(item_id):
    item = service.get_item(item_id)
    require(item.restaurant_id, "menu.manage")
    return jsonify(service.item_json(service.update_item(item, body())))


@bp.delete("/api/menu/<int:item_id>")
def delete_item(item_id):
    """Retirar el plato: se archiva. 409 si está en platos sin cobrar."""
    item = service.get_item(item_id)
    require(item.restaurant_id, "menu.manage")
    service.archive_item(item)
    return jsonify(deleted=True)


@bp.post("/api/menu/<int:item_id>/restore")
def restore_item(item_id):
    item = db.session.get(Item, item_id)
    if item is None:
        raise ApiError("No encontrado.", 404)
    require(item.restaurant_id, "menu.manage")
    return jsonify(service.item_json(service.restore_item(item_id)))
