from ..core.extensions import db, partial_unique
from ..core.mixins import SoftDelete, Timestamps


class PaymentMethod(db.Model, Timestamps, SoftDelete):
    """Forma de cobrar de un restaurante: efectivo, tarjeta, bizum..."""

    __tablename__ = "payment_methods"

    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(db.Integer, db.ForeignKey("restaurants.id"), nullable=False, index=True)
    name = db.Column(db.String(60), nullable=False)

    __table_args__ = (
        partial_unique("uq_payment_methods_name", "restaurant_id", "name", where="deleted_at IS NULL"),
    )
