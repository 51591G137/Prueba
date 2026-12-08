from ..core.extensions import JSON_PORTABLE, db
from ..core.mixins import SoftDelete, Timestamps


class Facility(db.Model, Timestamps, SoftDelete):
    """Zona de un restaurante (terraza, sala...)."""

    __tablename__ = "facilities"

    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(db.Integer, db.ForeignKey("restaurants.id"), nullable=False, index=True)
    name = db.Column(db.String(80), nullable=False)
    location_type = db.Column(db.String(40))
    description = db.Column(db.String(200))


class RestaurantTable(db.Model, Timestamps, SoftDelete):
    """Una mesa (no se llama Table para no chocar con db.Table).

    Si está libre u ocupada no se guarda: se calcula a partir de los platos sin cobrar (ver service.py).
    """

    __tablename__ = "tables"

    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(db.Integer, db.ForeignKey("restaurants.id"), nullable=False, index=True)
    facility_id = db.Column(db.Integer, db.ForeignKey("facilities.id", ondelete="SET NULL"))
    name = db.Column(db.String(40), nullable=False)
    capacity = db.Column(db.Integer, nullable=False)
    additional_details_jsonb = db.Column(JSON_PORTABLE)
