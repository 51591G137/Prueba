from ..core.extensions import db, partial_unique
from ..core.mixins import SoftDelete, Timestamps


class Customer(db.Model, Timestamps, SoftDelete):
    """Perfil de cliente. user_id lo enlaza con una cuenta (nulo = cliente sin cuenta, solo un nombre)."""

    __tablename__ = "customers"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), index=True)
    name = db.Column(db.String(80), nullable=False)

    __table_args__ = (partial_unique("uq_customers_user_active", "user_id", where="deleted_at IS NULL"),)
