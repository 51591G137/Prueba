from flask import Blueprint, jsonify

from ..core.auth import login_required
from ..core.validation import body
from ..tables.service import get_table
from . import service

bp = Blueprint("orders", __name__)


@bp.get("/api/tables/<int:table_id>/orders")
@login_required
def list_orders(table_id):
    """Comandas de la mesa con algún plato sin cobrar."""
    get_table(table_id)
    return jsonify(service.open_orders(table_id))


@bp.post("/api/tables/<int:table_id>/orders")
@login_required
def create_order(table_id):
    table = get_table(table_id)
    return jsonify(service.order_json(service.create_order(table, body()))), 201


@bp.get("/api/orders/<int:order_id>")
@login_required
def get_order(order_id):
    return jsonify(service.order_json(service.get_order(order_id)))


@bp.patch("/api/orders/<int:order_id>")
@login_required
def update_order(order_id):
    order = service.update_order(service.get_order(order_id), body())
    return jsonify(service.order_json(order))


@bp.post("/api/orders/<int:order_id>/cancel")
@login_required
def cancel_order(order_id):
    """Cancelar la comanda: se cancelan todos sus platos (no se borra)."""
    order = service.cancel_order(service.get_order(order_id))
    return jsonify(service.order_json(order))


@bp.patch("/api/order-items/<int:line_id>")
@login_required
def update_line(line_id):
    """Cambio rápido de un plato: estado, notas o bajar la cantidad."""
    order = service.update_line(service.get_line(line_id), body())
    return jsonify(service.order_json(order))
