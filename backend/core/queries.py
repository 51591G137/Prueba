"""Consultas que se repiten en todos los módulos."""
from .errors import ApiError
from .extensions import db


def get_active(model, ident, message="No encontrado."):
    """La fila con ese id, salvo que no exista o esté archivada (entonces, 404)."""
    obj = db.session.get(model, ident)
    if obj is None or getattr(obj, "deleted_at", None) is not None:
        raise ApiError(message, 404)
    return obj


def active(model, *criteria):
    """Filas no archivadas del modelo."""
    return model.query.filter(model.deleted_at.is_(None), *criteria)
