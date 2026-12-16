"""Zonas de un restaurante (terraza, sala, barra...). Las mesas pueden pertenecer a una zona."""
from ..core.errors import ApiError
from ..core.extensions import db
from ..core.queries import active, get_active
from ..core.utils import utcnow
from ..core.validation import text_field
from ..restaurants.models import Restaurant
from ..tables.models import Facility, RestaurantTable


def facility_json(facility):
    return {
        "id": facility.id,
        "restaurant_id": facility.restaurant_id,
        "name": facility.name,
        "location_type": facility.location_type,
        "description": facility.description,
    }


def get_facility(facility_id):
    facility = get_active(Facility, facility_id)
    get_active(Restaurant, facility.restaurant_id)
    return facility


def list_facilities(restaurant_id):
    return active(Facility, Facility.restaurant_id == restaurant_id).order_by(Facility.name, Facility.id).all()


def _check_name_free(restaurant_id, name, exclude_id=None):
    if any(f.id != exclude_id and f.name.casefold() == name.casefold() for f in list_facilities(restaurant_id)):
        raise ApiError("Ya hay una zona con ese nombre.", 409)


def create_facility(restaurant, data):
    name = text_field(data, "name", "El nombre de la zona", 80)
    _check_name_free(restaurant.id, name)
    facility = Facility(
        restaurant_id=restaurant.id,
        name=name,
        location_type=text_field(data, "location_type", "El tipo de zona", 40, required=False),
        description=text_field(data, "description", "La descripción", 200, required=False),
    )
    db.session.add(facility)
    db.session.commit()
    return facility


def update_facility(facility, data):
    if "name" in data:
        name = text_field(data, "name", "El nombre de la zona", 80)
        _check_name_free(facility.restaurant_id, name, exclude_id=facility.id)
        facility.name = name
    if "location_type" in data:
        facility.location_type = text_field(data, "location_type", "El tipo de zona", 40, required=False)
    if "description" in data:
        facility.description = text_field(data, "description", "La descripción", 200, required=False)
    db.session.commit()
    return facility


def archive_facility(facility):
    """Eliminar una zona: se archiva y sus mesas quedan sin zona (las mesas no se tocan más)."""
    RestaurantTable.query.filter_by(facility_id=facility.id).update({"facility_id": None})
    facility.deleted_at = utcnow()
    db.session.commit()
