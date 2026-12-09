from flask import Blueprint, jsonify

from ..core.auth import login_required
from ..core.queries import get_active
from ..core.validation import body
from ..restaurants.models import Restaurant
from ..tables.service import get_table
from . import service

bp = Blueprint("billing", __name__)


@bp.get("/api/restaurants/<int:restaurant_id>/bills")
@login_required
def list_bills(restaurant_id):
    """Facturas del restaurante, de la más reciente a la más antigua."""
    get_active(Restaurant, restaurant_id)
    return jsonify(service.restaurant_bills(restaurant_id))


@bp.post("/api/tables/<int:table_id>/bills")
@login_required
def issue_bill(table_id):
    """Emite una factura con los platos elegidos (items = [{order_item_id, quantity}]) o con todo lo pendiente."""
    table = get_table(table_id)
    bill = service.issue_bill(table, body())
    return jsonify(service.bill_json(bill, with_lines=True)), 201


@bp.get("/api/bills/<int:bill_id>")
@login_required
def get_bill(bill_id):
    return jsonify(service.bill_json(service.get_bill(bill_id), with_lines=True))


@bp.post("/api/bills/<int:bill_id>/pay")
@login_required
def pay_bill(bill_id):
    bill = service.pay_bill(service.get_bill(bill_id), body())
    return jsonify(service.bill_json(bill, with_lines=True))


@bp.post("/api/bills/<int:bill_id>/void")
@login_required
def void_bill(bill_id):
    """Anula una factura pendiente (no se borra: conserva su contenido)."""
    bill = service.void_bill(service.get_bill(bill_id), body())
    return jsonify(service.bill_json(bill, with_lines=True))
