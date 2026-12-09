from flask import Blueprint, jsonify, request

from ..core.auth import login_required
from ..core.errors import ApiError
from ..core.extensions import db
from ..core.queries import get_active
from ..core.validation import body, parse_date, parse_time
from ..customers.models import Customer
from ..restaurants.models import Restaurant
from . import service
from .models import Reservation

bp = Blueprint("reservations", __name__)


def _get(reservation_id):
    reservation = db.session.get(Reservation, reservation_id)
    if reservation is None:
        raise ApiError("No encontrado.", 404)
    return reservation


@bp.post("/api/reservations")
def create_reservation():
    reservation = service.create_reservation(body())
    return jsonify(service.full_json(reservation.id)), 201


@bp.get("/api/reservations/<int:reservation_id>")
def get_reservation(reservation_id):
    return jsonify(service.full_json(_get(reservation_id).id))


@bp.patch("/api/reservations/<int:reservation_id>")
def update_reservation(reservation_id):
    reservation = service.update_reservation(_get(reservation_id), body())
    return jsonify(service.full_json(reservation.id))


@bp.post("/api/reservations/<int:reservation_id>/cancel")
def cancel_reservation(reservation_id):
    """Cancelar la reserva (no se borra: queda como cancelada)."""
    reservation = service.cancel_reservation(_get(reservation_id))
    return jsonify(service.full_json(reservation.id))


@bp.get("/api/customers/<int:customer_id>/reservations")
def list_customer_reservations(customer_id):
    """Reservas confirmadas de un cliente. Con ?from=AAAA-MM-DD solo las de esa fecha en adelante."""
    get_active(Customer, customer_id)
    from_day = parse_date(request.args["from"]) if request.args.get("from") else None
    return jsonify(service.customer_reservations(customer_id, from_day))


@bp.get("/api/restaurants/<int:restaurant_id>/reservations")
@login_required
def list_restaurant_reservations(restaurant_id):
    """Reservas confirmadas del restaurante en una fecha (?date=AAAA-MM-DD) y, opcionalmente, a una hora (?time=HH:MM)."""
    get_active(Restaurant, restaurant_id)
    day = parse_date(request.args.get("date"))
    hour = parse_time(request.args["time"]) if request.args.get("time") else None
    return jsonify(service.restaurant_reservations(restaurant_id, day, hour))
