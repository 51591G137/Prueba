from flask import Blueprint, jsonify, request

from ..access.permissions import require, require_member
from ..core.queries import get_active
from ..core.validation import body, parse_date, parse_time
from ..reservations.service import reserved_table_ids
from ..restaurants.models import Restaurant
from . import service

bp = Blueprint("tables", __name__)


@bp.get("/api/restaurants/<int:restaurant_id>/tables")
def list_tables(restaurant_id):
    """Mesas del restaurante, cada una 'libre' u 'ocupada' y con su zona (público: lo usa la app de clientes).
    Con ?date=AAAA-MM-DD&time=HH:MM cada mesa indica también si está reservada en esa franja
    (?exclude_reservation=ID ignora una reserva concreta, para poder editarla)."""
    get_active(Restaurant, restaurant_id)
    tables = service.list_tables(restaurant_id)
    occupied = service.occupied_table_ids(restaurant_id)
    result = [service.table_json(table, table.id in occupied) for table in tables]

    if request.args.get("date") and request.args.get("time"):
        reserved = reserved_table_ids(
            [table.id for table in tables],
            parse_date(request.args["date"]),
            parse_time(request.args["time"]),
            exclude_id=request.args.get("exclude_reservation", type=int),
        )
        for table in result:
            table["reserved"] = table["id"] in reserved
    return jsonify(result)


@bp.post("/api/restaurants/<int:restaurant_id>/tables")
def create_table(restaurant_id):
    restaurant = get_active(Restaurant, restaurant_id)
    require(restaurant_id, "tables.manage")
    table = service.create_table(restaurant, body())
    return jsonify(service.table_json(table, False)), 201


@bp.get("/api/tables/<int:table_id>")
def get_table(table_id):
    table = service.get_table(table_id)
    require_member(table.restaurant_id)
    return jsonify(service.table_detail_json(table))


@bp.patch("/api/tables/<int:table_id>")
def update_table(table_id):
    table = service.get_table(table_id)
    require(table.restaurant_id, "tables.manage")
    return jsonify(service.table_detail_json(service.update_table(table, body())))


@bp.delete("/api/tables/<int:table_id>")
def delete_table(table_id):
    """Eliminar la mesa: se archiva. 409 si está ocupada."""
    table = service.get_table(table_id)
    require(table.restaurant_id, "tables.manage")
    service.archive_table(table)
    return jsonify(deleted=True)
