from flask import Blueprint, jsonify

from ..access.permissions import require
from ..core.errors import ApiError
from ..core.validation import body
from ..tables.service import get_table
from . import permissions, service

bp = Blueprint("orders", __name__)


def _one(access, order):
    """La comanda tal como la ve este rol (el cocinero solo ve sus platos)."""
    shown = permissions.scope_orders(access, [service.order_json(order)])
    if not shown:
        raise ApiError("No encontrado.", 404)
    return jsonify(shown[0])


@bp.get("/api/tables/<int:table_id>/orders")
def list_orders(table_id):
    """Comandas de la mesa con algún plato sin cobrar."""
    table = get_table(table_id)
    access = require(table.restaurant_id, "orders.view")
    return jsonify(permissions.scope_orders(access, service.open_orders(table_id)))


@bp.post("/api/tables/<int:table_id>/orders")
def create_order(table_id):
    table = get_table(table_id)
    access = require(table.restaurant_id, "orders.create")
    return jsonify(service.order_json(service.create_order(table, body(), access.user))), 201


@bp.get("/api/orders/<int:order_id>")
def get_order(order_id):
    order = service.get_order(order_id)
    return _one(require(order.restaurant_id, "orders.view"), order)


@bp.patch("/api/orders/<int:order_id>")
def update_order(order_id):
    order = service.get_order(order_id)
    data = body()
    access = require(order.restaurant_id, "orders.view")
    permissions.authorize_order_update(access, order, data)
    return _one(access, service.update_order(order, data, access.user))


@bp.post("/api/orders/<int:order_id>/cancel")
def cancel_order(order_id):
    """Cancelar la comanda: se cancelan todos sus platos (no se borra)."""
    order = service.get_order(order_id)
    access = require(order.restaurant_id, "orders.view")
    permissions.authorize_order_cancel(access)
    return _one(access, service.cancel_order(order))


@bp.patch("/api/order-items/<int:line_id>")
def update_line(line_id):
    """Cambio rápido de un plato: estado, notas o bajar la cantidad."""
    line = service.get_line(line_id)
    order = service.get_order(line.order_id)
    data = body()
    access = require(order.restaurant_id, "orders.view")
    permissions.authorize_line_update(access, order, line, data)
    return _one(access, service.update_line(line, data))
