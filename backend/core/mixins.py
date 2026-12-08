"""Columnas que comparten muchas tablas."""
from .extensions import db
from .utils import utcnow


class Timestamps:
    """Cuándo se creó y se modificó por última vez."""

    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utcnow, server_default=db.func.current_timestamp()
    )
    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        onupdate=utcnow,
        server_default=db.func.current_timestamp(),
    )


class SoftDelete:
    """Borrado lógico: con valor = archivado. No sale en ninguna pantalla ni se usa en cosas nuevas,
    pero las comandas, facturas y reservas que lo usaron lo siguen viendo."""

    deleted_at = db.Column(db.DateTime(timezone=True))
