from ..core.extensions import db
from ..core.mixins import SoftDelete, Timestamps


class User(db.Model, Timestamps, SoftDelete):
    """Cuenta de una persona. Se registra ella misma y puede crear restaurantes (queda como propietaria)."""

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), nullable=False)
    email = db.Column(db.String(254), unique=True)  # nulo hasta que haya login y al anonimizar la cuenta
    hashed_password = db.Column(db.String(255))
    is_active = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())
