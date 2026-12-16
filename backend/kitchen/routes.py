from flask import Blueprint, jsonify

from ..access.permissions import require
from ..core.queries import get_active
from ..restaurants.models import Restaurant
from . import service

bp = Blueprint("kitchen", __name__)


@bp.get("/api/restaurants/<int:restaurant_id>/kitchen")
def kitchen(restaurant_id):
    """Los platos de cocina en marcha (pedido, en preparación, listo para servir), del más antiguo al más reciente."""
    get_active(Restaurant, restaurant_id)
    require(restaurant_id, "orders.view")
    return jsonify(service.kitchen_lines(restaurant_id))
