"""Reglas de negocio de los usuarios (cuentas de quien trabaja en un restaurante)."""
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from ..access.service import end_memberships, last_owner_restaurants
from ..core.auth import create_reset_token, verify_reset_token
from ..core.email import send_email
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
MIN_PASSWORD_LENGTH = 8  # ponytail: minimum viable password policy


def user_json(user, include_email=False):
    data = {"id": user.id, "username": user.username}
    if include_email and user.email:
        data["email"] = user.email
    return data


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


def _validate_password(password):
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ApiError(f"La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres.")
    return password


def authenticate_user(email, password):
    """Validate active staff user credentials by email and password."""
    normalized = email_field({"email": email})
    if not normalized:
        raise ApiError("Email o contraseña incorrectos.", 401)
    user = active(User).filter_by(email=normalized, is_active=True).first()
    if not user:
        raise ApiError("Email o contraseña incorrectos.", 401)
    if not user.hashed_password:
        raise ApiError("Cuenta sin contraseña. Usa 'Olvidé mi contraseña' para activarla.", 401)
    if not password or not check_password_hash(user.hashed_password, password):
        raise ApiError("Email o contraseña incorrectos.", 401)
    return user


def create_user(data):
    """Register a staff account with unique lowercase email, password, and display name."""
    username = text_field(data, "username", "El nombre de usuario", 80)
    email = email_field(data)
    if not email:
        raise ApiError("El email es obligatorio.")
    if User.query.filter_by(email=email).first():
        raise ApiError(EMAIL_TAKEN, 409)
    password = _validate_password(text_field(data, "password", "La contraseña", 128))
    user = User(username=username, email=email, hashed_password=generate_password_hash(password))
    db.session.add(user)
    _commit()
    return user


def update_user(user, data):
    if "username" in data:
        user.username = text_field(data, "username", "El nombre de usuario", 80)
    if "email" in data:
        email = email_field(data)
        if not email:
            raise ApiError("El email es obligatorio.")
        clash = User.query.filter(User.email == email, User.id != user.id).first()
        if clash:
            raise ApiError(EMAIL_TAKEN, 409)
        user.email = email
    if "password" in data:
        raw_password = data.get("password")
        if isinstance(raw_password, str) and raw_password.strip():
            password = _validate_password(text_field(data, "password", "La contraseña", 128))
            user.hashed_password = generate_password_hash(password)
    _commit()
    return user


def request_password_reset(email, base_url=""):
    """Generate a reset token and send a recovery email without leaking account existence."""
    normalized = email_field({"email": email})
    if not normalized:
        return None
    user = active(User).filter_by(email=normalized, is_active=True).first()
    if not user:
        return None
    token = create_reset_token(user.id)
    reset_link = f"{base_url.rstrip('/')}/restaurante/#/restablecer?token={token}"
    body_text = (
        f"Hola {user.username},\n\n"
        f"Has solicitado restablecer tu contraseña. Haz clic en el siguiente enlace (válido 1 hora):\n"
        f"{reset_link}\n\n"
        f"Si no has sido tú, ignora este mensaje."
    )
    send_email(user.email, "Restablecer contraseña - Mi Restaurante", body_text)
    return token


def reset_password(token, new_password):
    """Validate reset token and update the user's password hash."""
    password = _validate_password(text_field({"password": new_password}, "password", "La contraseña", 128))
    uid = verify_reset_token(token)
    if not uid:
        raise ApiError("El enlace de recuperación es inválido o ha caducado.", 400)
    user = db.session.get(User, uid)
    if not user or not user.is_active or user.deleted_at is not None:
        raise ApiError("El usuario no existe.", 404)
    user.hashed_password = generate_password_hash(password)
    db.session.commit()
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
