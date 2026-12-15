"""Business rules for authentication, user accounts, and anonymization."""

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.access.service import end_memberships, last_owner_restaurants
from app.core.config import Settings
from app.core.email import send_email
from app.core.errors import AuthenticationError, ConflictError, NotFoundError, ValidationAppError
from app.core.security import create_reset_token, hash_password, verify_password, verify_reset_token
from app.core.utils import utcnow
from app.customers.models import Customer
from app.customers.service import anonymize_customer
from app.users.models import User
from app.users.schemas import UserCreate, UserUpdate

DELETED_NAME = "Usuario eliminado"
EMAIL_TAKEN = "Ya hay una cuenta con ese email."
MIN_PASSWORD_LENGTH = 8


def list_users(db: Session) -> list[User]:
    """Return all active users ordered by ID."""
    return list(db.scalars(sa.select(User).where(User.deleted_at.is_(None)).order_by(User.id)))


def _commit_user(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(EMAIL_TAKEN) from exc


def _validate_password(password: str) -> str:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValidationAppError(f"La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres.")
    return password


def authenticate_user(db: Session, email: str, password: str) -> User:
    """Validate active user credentials by normalized email and password."""
    normalized = (email or "").strip().lower()
    if not normalized or "@" not in normalized or " " in normalized:
        raise AuthenticationError("Email o contraseña incorrectos.")
    user = db.scalar(
        sa.select(User).where(
            User.email == normalized,
            User.is_active.is_(True),
            User.deleted_at.is_(None),
        )
    )
    if user is None:
        raise AuthenticationError("Email o contraseña incorrectos.")
    if not user.hashed_password:
        raise AuthenticationError("Cuenta sin contraseña. Usa 'Olvidé mi contraseña' para activarla.")
    if not password or not verify_password(user.hashed_password, password):
        raise AuthenticationError("Email o contraseña incorrectos.")
    return user


def create_user(db: Session, payload: UserCreate) -> User:
    """Register a new staff account with unique lowercase email."""
    existing = db.scalar(sa.select(User.id).where(User.email == payload.email))
    if existing is not None:
        raise ConflictError(EMAIL_TAKEN)
    _validate_password(payload.password)
    user = User(
        username=payload.username,
        email=payload.email,
        hashed_password=hash_password(payload.password),
    )
    db.add(user)
    _commit_user(db)
    return user


def update_user(db: Session, user: User, payload: UserUpdate) -> User:
    """Update a user's display name, email, or password."""
    if payload.username is not None:
        user.username = payload.username
    if payload.email is not None:
        clash = db.scalar(sa.select(User.id).where(User.email == payload.email, User.id != user.id))
        if clash is not None:
            raise ConflictError(EMAIL_TAKEN)
        user.email = payload.email
    if payload.password is not None and payload.password.strip():
        user.hashed_password = hash_password(_validate_password(payload.password.strip()))
    _commit_user(db)
    return user


def request_password_reset(db: Session, settings: Settings, email: str, base_url: str = "") -> str | None:
    """Generate a reset token and send a recovery email without leaking account existence."""
    normalized = email.strip().lower()
    if not normalized or "@" not in normalized or " " in normalized:
        return None
    user = db.scalar(
        sa.select(User).where(
            User.email == normalized,
            User.is_active.is_(True),
            User.deleted_at.is_(None),
        )
    )
    if user is None or not user.email:
        return None
    token = create_reset_token(user.id, settings.resolved_secret_key())
    reset_link = f"{base_url.rstrip('/')}/restaurante/#/restablecer?token={token}"
    body_text = (
        f"Hola {user.username},\n\n"
        f"Has solicitado restablecer tu contraseña. Haz clic en el siguiente enlace (válido 1 hora):\n"
        f"{reset_link}\n\n"
        f"Si no has sido tú, ignora este mensaje."
    )
    send_email(user.email, "Restablecer contraseña - Mi Restaurante", body_text, settings=settings)
    return token


def reset_password(db: Session, settings: Settings, token: str, new_password: str) -> User:
    """Validate reset token and update the user's password hash."""
    password = _validate_password(new_password.strip())
    uid = verify_reset_token(token, settings.resolved_secret_key())
    if uid is None:
        raise ValidationAppError("El enlace de recuperación es inválido o ha caducado.")
    user = db.get(User, uid)
    if user is None or not user.is_active or user.deleted_at is not None:
        raise NotFoundError("El usuario no existe.")
    user.hashed_password = hash_password(password)
    db.commit()
    return user


def delete_account(db: Session, user: User) -> None:
    """Anonymize a user account, end memberships, and anonymize linked customer profiles."""
    blocked = last_owner_restaurants(db, user)
    if blocked:
        names = ", ".join(f"«{restaurant.name}»" for restaurant in blocked)
        raise ConflictError(
            f"No se puede eliminar la cuenta: eres el único propietario de {names}. "
            "Nombra antes a otro propietario o elimina el restaurante."
        )
    end_memberships(db, user)
    linked_customers = list(
        db.scalars(sa.select(Customer).where(Customer.user_id == user.id, Customer.deleted_at.is_(None)))
    )
    for customer in linked_customers:
        anonymize_customer(db, customer)
    user.username = DELETED_NAME
    user.email = None
    user.hashed_password = None
    user.is_active = False
    user.deleted_at = utcnow()
    db.commit()
