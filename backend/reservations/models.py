from ..core.extensions import db, partial_unique
from ..core.utils import utcnow


class Reservation(db.Model):
    """Una mesa reservada por un cliente en una franja. No se borra: se cancela (status y cancelled_at).
    Fecha y hora son las del restaurante (restaurants.timezone)."""

    __tablename__ = "reservations"

    id = db.Column(db.Integer, primary_key=True)
    table_id = db.Column(db.Integer, db.ForeignKey("tables.id"), nullable=False, index=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.id"), nullable=False, index=True)
    date = db.Column(db.Date, nullable=False)
    time = db.Column(db.Time, nullable=False)
    status = db.Column(db.String(12), nullable=False, default="confirmada", server_default="confirmada")
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utcnow, server_default=db.func.current_timestamp()
    )
    cancelled_at = db.Column(db.DateTime(timezone=True))

    # Impide reservar dos veces la misma mesa a la misma hora (solo entre las confirmadas), incluso si dos
    # personas reservan a la vez, y deja volver a reservar una franja cuya reserva se canceló.
    __table_args__ = (
        partial_unique("uq_reservations_slot", "table_id", "date", "time", where="status = 'confirmada'"),
    )
