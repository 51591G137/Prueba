"""Business rules for authentication, user accounts, tenant scoping, and anonymization."""

import logging

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.access.models import Membership
from app.access.service import end_memberships, last_owner_restaurants
from app.core.config import Settings
from app.core.email import send_email
from app.core.errors import AuthenticationError, ConflictError, NotFoundError, ValidationAppError
from app.core.security import (
    create_reset_token,
    hash_password,
    password_fingerprint,
    verify_password,
    verify_reset_token,
)
from app.core.utils import utcnow
from app.customers.models import Customer
from app.customers.service import anonymize_customer
from app.restaurants.models import Restaurant
from app.users.models import User
from app.users.schemas import UserCreate, UserUpdate

DELETED_NAME = "Usuario eliminado"
EMAIL_TAKEN = "Ya hay una cuenta con ese email."
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128
DUMMY_PASSWORD_HASH = hash_password("constant-time-dummy-password")

security_logger = logging.getLogger("app.security")


def shares_active_restaurant(db: Session, user_a_id: int, user_b_id: int) -> bool:
    """Return True if two users share at least one active membership in an active restaurant."""
    if user_a_id == user_b_id:
        return True
    m1 = sa.orm.aliased(Membership)
    m2 = sa.orm.aliased(Membership)
    found = db.scalar(
        sa.select(m1.id)
        .join(m2, m1.restaurant_id == m2.restaurant_id)
        .join(Restaurant, Restaurant.id == m1.restaurant_id)
        .where(
            m1.user_id == user_a_id,
            m2.user_id == user_b_id,
            m1.ended_at.is_(None),
            m2.ended_at.is_(None),
            Restaurant.deleted_at.is_(None),
        )
        .limit(1)
    )
    return found is not None


def list_coworkers(db: Session, current_user_id: int) -> list[User]:
    """Return active users who are current_user or share an active restaurant with current_user."""
    my_restaurant_ids = (
        sa.select(Membership.restaurant_id)
        .join(Restaurant, Restaurant.id == Membership.restaurant_id)
        .where(
            Membership.user_id == current_user_id,
            Membership.ended_at.is_(None),
            Restaurant.deleted_at.is_(None),
        )
    )
    coworker_ids = sa.select(Membership.user_id).where(
        Membership.restaurant_id.in_(my_restaurant_ids),
        Membership.ended_at.is_(None),
    )
    return list(
        db.scalars(
            sa.select(User)
            .where(
                User.deleted_at.is_(None),
                sa.or_(User.id == current_user_id, User.id.in_(coworker_ids)),
            )
            .order_by(User.id)
        )
    )


def _commit_user(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(EMAIL_TAKEN) from exc


def _validate_password(password: str) -> str:
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in password):
        raise ValidationAppError("La contraseña contiene caracteres de control no permitidos.")
    if not password.strip():
        raise ValidationAppError("La contraseña no puede estar vacía.")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValidationAppError(f"La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres.")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise ValidationAppError(f"La contraseña no puede superar {MAX_PASSWORD_LENGTH} caracteres.")
    return password


def authenticate_user(db: Session, email: str, password: str) -> User:
    """Validate active user credentials with constant-time fallback to prevent enumeration."""
    normalized = (email or "").strip().lower()
    if not normalized or "@" not in normalized or " " in normalized:
        verify_password(DUMMY_PASSWORD_HASH, password or "dummy")
        security_logger.warning("security.login_failed reason=invalid_email_format")
        raise AuthenticationError("Email o contraseña incorrectos.")
    user = db.scalar(
        sa.select(User).where(
            User.email == normalized,
            User.is_active.is_(True),
            User.deleted_at.is_(None),
        )
    )
    if user is None or not user.hashed_password:
        verify_password(DUMMY_PASSWORD_HASH, password or "dummy")
        security_logger.warning("security.login_failed reason=unknown_or_no_password")
        raise AuthenticationError("Email o contraseña incorrectos.")
    if not password or not verify_password(user.hashed_password, password):
        security_logger.warning("security.login_failed user_id=%s reason=bad_password", user.id)
        raise AuthenticationError("Email o contraseña incorrectos.")
    security_logger.info("security.login_succeeded user_id=%s", user.id)
    return user


def create_user(db: Session, payload: UserCreate) -> User:
    """Register a new staff account with unique lowercase email."""
    existing = db.scalar(sa.select(User.id).where(User.email == payload.email))
    if existing is not None:
        raise ConflictError(EMAIL_TAKEN)
    password = _validate_password(payload.password)
    user = User(
        username=payload.username,
        email=payload.email,
        hashed_password=hash_password(password),
    )
    db.add(user)
    _commit_user(db)
    security_logger.info("security.user_registered user_id=%s", user.id)
    return user


def update_user(db: Session, user: User, payload: UserUpdate) -> User:
    """Update a user's display name, email, or password (requiring current_password for credentials)."""
    changing_email = payload.email is not None and payload.email != user.email
    changing_password = payload.password is not None and payload.password != ""

    if changing_email or changing_password:
        if not payload.current_password or not user.hashed_password:
            raise AuthenticationError("Debes indicar tu contraseña actual para cambiar credenciales.")
        if not verify_password(user.hashed_password, payload.current_password):
            raise AuthenticationError("La contraseña actual es incorrecta.")

    if payload.username is not None:
        user.username = payload.username
    if payload.email is not None:
        clash = db.scalar(sa.select(User.id).where(User.email == payload.email, User.id != user.id))
        if clash is not None:
            raise ConflictError(EMAIL_TAKEN)
        user.email = payload.email
    if changing_password and payload.password is not None:
        user.hashed_password = hash_password(_validate_password(payload.password))
        user.token_version += 1
        security_logger.info("security.password_changed user_id=%s", user.id)
    _commit_user(db)
    return user


def request_password_reset(db: Session, settings: Settings, email: str) -> str | None:
    """Generate a single-use reset token and send a recovery email using configured public_app_url."""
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
    token = create_reset_token(
        user.id,
        settings.resolved_secret_key(),
        token_version=user.token_version,
        hashed_password=user.hashed_password,
    )
    reset_link = f"{settings.public_app_url.rstrip('/')}/restaurante/#/restablecer?token={token}"
    body_text = (
        f"Hola {user.username},\n\n"
        f"Has solicitado restablecer tu contraseña. Haz clic en el siguiente enlace (válido 1 hora):\n"
        f"{reset_link}\n\n"
        f"Si no has sido tú, ignora este mensaje."
    )
    send_email(user.email, "Restablecer contraseña - Mi Restaurante", body_text, settings=settings)
    security_logger.info("security.password_reset_requested user_id=%s", user.id)
    return token


def reset_password(db: Session, settings: Settings, token: str, new_password: str) -> User:
    """Validate single-use reset token, update password hash, and revoke existing sessions."""
    password = _validate_password(new_password)
    claims = verify_reset_token(token, settings.resolved_secret_key())
    if claims is None:
        raise ValidationAppError("El enlace de recuperación es inválido o ha caducado.")
    uid, tv, pfp = claims
    user = db.get(User, uid)
    if user is None or not user.is_active or user.deleted_at is not None:
        raise NotFoundError("El usuario no existe.")
    if user.token_version != tv or password_fingerprint(user.hashed_password) != pfp:
        raise ValidationAppError("El enlace de recuperación es inválido o ha caducado.")
    user.hashed_password = hash_password(password)
    user.token_version += 1
    db.commit()
    security_logger.info("security.password_reset_completed user_id=%s", user.id)
    return user


def revoke_all_sessions(db: Session, user: User) -> None:
    """Increment token_version to immediately invalidate all issued tokens for this user."""
    user.token_version += 1
    db.commit()
    security_logger.info("security.logout_all user_id=%s", user.id)


def delete_account(db: Session, user: User) -> None:
    """Anonymize a user account, end memberships, revoke tokens, and anonymize linked customers."""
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
    user.token_version += 1
    user.deleted_at = utcnow()
    db.commit()
    security_logger.info("security.account_deleted user_id=%s", user.id)
