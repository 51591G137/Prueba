from flask import Blueprint, jsonify

from ..access.permissions import require
from ..core.queries import get_active
from ..core.validation import body
from ..restaurants.models import Restaurant
from . import service

bp = Blueprint("facilities", __name__)


@bp.get("/api/restaurants/<int:restaurant_id>/facilities")
def list_facilities(restaurant_id):
    """Zonas del restaurante (público: la app de clientes agrupa las mesas por zona)."""
    get_active(Restaurant, restaurant_id)
    return jsonify([service.facility_json(f) for f in service.list_facilities(restaurant_id)])


@bp.post("/api/restaurants/<int:restaurant_id>/facilities")
def create_facility(restaurant_id):
    restaurant = get_active(Restaurant, restaurant_id)
    require(restaurant_id, "tables.manage")
    return jsonify(service.facility_json(service.create_facility(restaurant, body()))), 201


@bp.patch("/api/facilities/<int:facility_id>")
def update_facility(facility_id):
    facility = service.get_facility(facility_id)
    require(facility.restaurant_id, "tables.manage")
    return jsonify(service.facility_json(service.update_facility(facility, body())))


@bp.delete("/api/facilities/<int:facility_id>")
def delete_facility(facility_id):
    """Eliminar la zona: se archiva y sus mesas quedan sin zona."""
    facility = service.get_facility(facility_id)
    require(facility.restaurant_id, "tables.manage")
    service.archive_facility(facility)
    return jsonify(deleted=True)
