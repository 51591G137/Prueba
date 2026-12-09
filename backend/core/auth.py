"""Authentication and signed tokens for web sessions and mobile Bearer clients."""
from functools import wraps

from flask import current_app, request, session
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from ..users.models import User
from .errors import ApiError
from .extensions import db


def _serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"])


def create_access_token(user_id):
    """Signed Bearer token for mobile or API clients (valid 30 days)."""
    return _serializer().dumps({"user_id": user_id}, salt="access-token")


def verify_access_token(token, max_age=30 * 86400):
    try:
        data = _serializer().loads(token, salt="access-token", max_age=max_age)
        return data.get("user_id")
    except (BadSignature, SignatureExpired):
        return None


def create_reset_token(user_id):
    """Signed password-reset token (valid 1 hour)."""
    return _serializer().dumps({"user_id": user_id}, salt="password-reset")


def verify_reset_token(token, max_age=3600):
    """Validate reset token and return user_id, or None if invalid/expired."""
    try:
        data = _serializer().loads(token, salt="password-reset", max_age=max_age)
        return data.get("user_id")
    except (BadSignature, SignatureExpired):
        return None


def _active_user(user_id):
    if not user_id:
        return None
    user = db.session.get(User, user_id)
    if user is None or not user.is_active or user.deleted_at is not None:
        return None
    return user


def get_auth_user():
    """Identify the active user via 'Authorization: Bearer <token>' or Flask session."""
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:].strip()
        return _active_user(verify_access_token(token))

    return _active_user(session.get("user_id"))


def current_user():
    return get_auth_user()


def login_required(f):
    """Require an authenticated, active staff user."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if not get_auth_user():
            raise ApiError("No autenticado. Inicia sesión.", 401)
        return f(*args, **kwargs)

    return decorated
