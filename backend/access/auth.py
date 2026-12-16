"""Quién hace cada petición.

SIMULADO mientras no haya login: la app indica qué usuario es con la cabecera X-User-Id y el servidor se lo cree.
No es seguridad (cualquiera puede escribir otro número): sirve para que los permisos, las invitaciones y los autores
de cada comanda y factura ya funcionen como lo harán con login. Cuando llegue el login solo cambia
declared_user_id(): leerá la sesión en lugar de la cabecera y el resto del programa no se entera."""
from flask import request

from ..core.errors import ApiError
from ..core.extensions import db
from ..users.models import User

HEADER = "X-User-Id"


def declared_user_id():
    """El id de usuario que declara la petición, o None si no declara ninguno (por ejemplo, la app de clientes)."""
    raw = (request.headers.get(HEADER) or "").strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        raise ApiError(f"La cabecera {HEADER} no es válida.", 401)


def current_user():
    """La persona que hace la petición. 401 si no se indica quién es o esa cuenta no existe o fue eliminada."""
    user_id = declared_user_id()
    if user_id is None:
        raise ApiError(f"Indica qué usuario hace esto (cabecera {HEADER}).", 401)
    user = db.session.get(User, user_id)
    if user is None or user.deleted_at is not None:
        raise ApiError("Ese usuario no existe o fue eliminado.", 401)
    return user
