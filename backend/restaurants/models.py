from ..core.extensions import JSON_PORTABLE, db
from ..core.mixins import SoftDelete, Timestamps


class Restaurant(db.Model, Timestamps, SoftDelete):
    __tablename__ = "restaurants"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(30))
    address = db.Column(db.String(200))
    longitude = db.Column(db.Float)
    latitude = db.Column(db.Float)
    logotipo_url = db.Column(db.String(500))
    # Zona IANA (Europe/Madrid...): dice qué es "hoy" y cuándo cierra el día para este restaurante
    timezone = db.Column(db.String(64), nullable=False, default="Europe/Madrid", server_default="Europe/Madrid")
    jsonb_data = db.Column(JSON_PORTABLE)
