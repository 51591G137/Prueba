"""Reglas de negocio de los usuarios (cuentas de quien trabaja en un restaurante)."""
from sqlalchemy.exc import IntegrityError

from ..access.service import end_memberships, last_owner_restaurants
from ..core.errors import ApiError
from ..core.extensions import db
from ..core.queries import active
from ..core.utils import utcnow
from ..core.validation import email_field, id_field, text_field
from ..customers.models import Customer
from ..customers.service import anonymize_customer
from .models import User

DELETED_NAME = "Usuario eliminado"
EMAIL_TAKEN = "Ya hay una cuenta con ese email."


def user_json(user):
    return {"id": user.id, "username": user.username}


def list_users():
    return active(User).order_by(User.id).all()


def acting_user(data):
    """La persona que hace una acción (comanda, factura...). Llega en data['user_id']."""
    user = db.session.get(User, id_field(data, "user_id", "El usuario"))
    if user is None or user.deleted_at is not None:
        raise ApiError("El usuario no existe.", 404)
    return user


def _commit():
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ApiError(EMAIL_TAKEN, 409)


def create_user(data):
    """Registrarse: cualquier persona puede, y puede crear restaurantes (queda como propietaria)."""
    email = email_field(data)
    if email and User.query.filter_by(email=email).first():
        raise ApiError(EMAIL_TAKEN, 409)
    user = User(username=text_field(data, "username", "El nombre de usuario", 80), email=email)
    db.session.add(user)
    _commit()
    return user


def update_user(user, data):
    if "username" in data:
        user.username = text_field(data, "username", "El nombre de usuario", 80)
    if "email" in data:
        email = email_field(data)
        clash = User.query.filter(User.email == email, User.id != user.id).first() if email else None
        if clash:
            raise ApiError(EMAIL_TAKEN, 409)
        user.email = email
    _commit()
    return user


def delete_account(user):
    """Eliminar la cuenta: se anonimiza (nombre genérico, sin email ni contraseña) y se conserva la fila para que
    las comandas y facturas antiguas sigan teniendo autor. Volver a registrarse crea una cuenta nueva con ID nuevo.
    No se puede si es el último propietario de algún restaurante."""
    blocked = last_owner_restaurants(user)
    if blocked:
        names = ", ".join(f"«{restaurant.name}»" for restaurant in blocked)
        raise ApiError(
            f"No se puede eliminar la cuenta: eres el único propietario de {names}. "
            "Nombra antes a otro propietario o elimina el restaurante.",
            409,
        )
    end_memberships(user)
    for customer in Customer.query.filter_by(user_id=user.id).filter(Customer.deleted_at.is_(None)):
        anonymize_customer(customer)
    user.username = DELETED_NAME
    user.email = None
    user.hashed_password = None
    user.is_active = False
    user.deleted_at = utcnow()
    db.session.commit()
