"""Bloqueo de filas para operaciones que no pueden hacerse dos veces a la vez."""
from .extensions import db


def lock_row(obj):
    """Bloquea la fila (y la recarga) hasta que termine la transacción. En PostgreSQL, quien llegue después espera y
    ve lo que dejó el anterior; así dos personas no pueden facturar los mismos platos ni cobrar y anular la misma
    factura a la vez. SQLite no tiene bloqueo de filas y lo ignora (allí solo escribe una conexión cada vez)."""
    db.session.refresh(obj, with_for_update=True)
    return obj
