from flask import Blueprint, jsonify

from ..access.permissions import require
from ..core.queries import get_active
from ..core.validation import body
from ..restaurants.models import Restaurant
from ..tables.service import get_table
from . import service

bp = Blueprint("billing", __name__)


@bp.get("/api/restaurants/<int:restaurant_id>/bills")
def list_bills(restaurant_id):
    """Facturas del restaurante, de la más reciente a la más antigua."""
    get_active(Restaurant, restaurant_id)
    require(restaurant_id, "bills.view_history")
    return jsonify(service.restaurant_bills(restaurant_id))


@bp.post("/api/tables/<int:table_id>/bills")
def issue_bill(table_id):
    """Emite una factura con los platos elegidos (items = [{order_item_id, quantity}]) o con todo lo pendiente."""
    table = get_table(table_id)
    access = require(table.restaurant_id, "bills.issue")
    bill = service.issue_bill(table, body(), access.user)
    return jsonify(service.bill_json(bill, with_lines=True)), 201


@bp.get("/api/bills/<int:bill_id>")
def get_bill(bill_id):
    bill = service.get_bill(bill_id)
    require(bill.restaurant_id, "bills.issue", "bills.pay", "bills.void", "bills.view_history", any_of=True)
    return jsonify(service.bill_json(bill, with_lines=True))


@bp.post("/api/bills/<int:bill_id>/pay")
def pay_bill(bill_id):
    bill = service.get_bill(bill_id)
    require(bill.restaurant_id, "bills.pay")
    return jsonify(service.bill_json(service.pay_bill(bill, body()), with_lines=True))


@bp.post("/api/bills/<int:bill_id>/void")
def void_bill(bill_id):
    """Anula una factura pendiente (no se borra: conserva su contenido)."""
    bill = service.get_bill(bill_id)
    access = require(bill.restaurant_id, "bills.void")
    return jsonify(service.bill_json(service.void_bill(bill, access.user), with_lines=True))
