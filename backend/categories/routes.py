from flask import Blueprint, jsonify, request

from ..access.permissions import require
from ..core.errors import ApiError
from ..core.extensions import db
from ..core.queries import get_active
from ..core.validation import body
from ..menu.models import Category
from ..menu.service import get_item, item_json
from ..restaurants.models import Restaurant
from . import service

bp = Blueprint("categories", __name__)


def _one(category):
    restaurant = db.session.get(Restaurant, category.restaurant_id)
    return jsonify(service.categories_json(restaurant, [category])[0])


@bp.get("/api/restaurants/<int:restaurant_id>/categories")
def list_categories(restaurant_id):
    """Categorías para editarlas (con sus platos y horarios). Con ?archived=1, las retiradas."""
    restaurant = get_active(Restaurant, restaurant_id)
    require(restaurant_id, "menu.manage")
    return jsonify(service.list_categories(restaurant, request.args.get("archived") in ("1", "true")))


@bp.post("/api/restaurants/<int:restaurant_id>/categories")
def create_category(restaurant_id):
    restaurant = get_active(Restaurant, restaurant_id)
    require(restaurant_id, "menu.manage")
    return jsonify(service.categories_json(restaurant, [service.create_category(restaurant, body())])[0]), 201


@bp.get("/api/categories/<int:category_id>")
def get_category(category_id):
    category = service.get_category(category_id)
    require(category.restaurant_id, "menu.manage")
    return _one(category)


@bp.patch("/api/categories/<int:category_id>")
def update_category(category_id):
    category = service.get_category(category_id)
    require(category.restaurant_id, "menu.manage")
    return _one(service.update_category(category, body()))


@bp.delete("/api/categories/<int:category_id>")
def delete_category(category_id):
    """Retirar la categoría: se archiva (los platos no se tocan)."""
    category = service.get_category(category_id)
    require(category.restaurant_id, "menu.manage")
    service.archive_category(category)
    return jsonify(deleted=True)


@bp.post("/api/categories/<int:category_id>/restore")
def restore_category(category_id):
    category = db.session.get(Category, category_id)
    if category is None:
        raise ApiError("No encontrado.", 404)
    require(category.restaurant_id, "menu.manage")
    return _one(service.restore_category(category_id))


@bp.put("/api/categories/<int:category_id>/schedules")
def put_schedules(category_id):
    """Reemplaza los horarios de la categoría: {"schedules": [{"days": [0..6], "starts_at": "08:00", "ends_at": "11:00"}]}."""
    category = service.get_category(category_id)
    require(category.restaurant_id, "menu.manage")
    return _one(service.set_schedules(category, body()))


@bp.put("/api/menu/<int:item_id>/categories")
def put_item_categories(item_id):
    """Reemplaza las categorías de un plato: {"categories": [1, 2]}."""
    item = get_item(item_id)
    require(item.restaurant_id, "menu.manage")
    service.set_item_categories(item, body())
    return jsonify(item_json(item))


@bp.get("/api/restaurants/<int:restaurant_id>/menu/sections")
def menu_sections(restaurant_id):
    """La carta de ahora, en secciones (público: la app de clientes)."""
    return jsonify(service.sections(get_active(Restaurant, restaurant_id)))
