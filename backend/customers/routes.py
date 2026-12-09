from flask import Blueprint, jsonify

from ..core.auth import login_required
from ..core.queries import get_active
from ..core.validation import body
from . import service
from .models import Customer

bp = Blueprint("customers", __name__)


@bp.get("/api/customers")
def list_customers():
    return jsonify([service.customer_json(c) for c in service.list_customers()])


@bp.post("/api/customers")
def create_customer():
    return jsonify(service.customer_json(service.create_customer(body()))), 201


@bp.get("/api/customers/<int:customer_id>")
def get_customer(customer_id):
    return jsonify(service.customer_json(get_active(Customer, customer_id)))


@bp.delete("/api/customers/<int:customer_id>")
@login_required
def delete_customer(customer_id):
    """Eliminar el perfil de cliente: se anonimiza y se cancelan sus reservas futuras."""
    service.delete_customer(get_active(Customer, customer_id))
    return jsonify(deleted=True)
