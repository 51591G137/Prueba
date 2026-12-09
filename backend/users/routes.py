from flask import Blueprint, jsonify, request, session

from ..core.auth import create_access_token, get_auth_user, login_required
from ..core.queries import get_active
from ..core.validation import body, text_field
from . import service
from .models import User

bp = Blueprint("users", __name__)


@bp.post("/api/auth/login")
def login():
    data = body()
    email = data.get("email") or ""
    password = data.get("password") or ""
    user = service.authenticate_user(email, password)
    session["user_id"] = user.id
    token = create_access_token(user.id)
    return jsonify(user=service.user_json(user, include_email=True), token=token)


@bp.post("/api/auth/logout")
def logout():
    session.pop("user_id", None)
    return jsonify(ok=True)


@bp.get("/api/auth/me")
def me():
    user = get_auth_user()
    if not user:
        return jsonify(error="No autenticado."), 401
    return jsonify(service.user_json(user, include_email=True))


@bp.post("/api/auth/forgot-password")
def forgot_password():
    data = body()
    email = text_field(data, "email", "El email", 254)
    # ponytail: never return the reset token in HTTP responses — it goes via email only
    service.request_password_reset(email, request.host_url)
    return jsonify(ok=True, message="Si el correo está registrado, recibirás un enlace.")


@bp.post("/api/auth/reset-password")
def reset_password():
    data = body()
    token = text_field(data, "token", "El token", 500)
    password = text_field(data, "password", "La contraseña", 128)
    service.reset_password(token, password)
    return jsonify(ok=True, message="Contraseña actualizada. Ya puedes iniciar sesión.")


@bp.get("/api/users")
@login_required
def list_users():
    return jsonify([service.user_json(user) for user in service.list_users()])


@bp.post("/api/users")
def create_user():
    return jsonify(service.user_json(service.create_user(body()))), 201


@bp.get("/api/users/<int:user_id>")
@login_required
def get_user(user_id):
    return jsonify(service.user_json(get_active(User, user_id)))


@bp.patch("/api/users/<int:user_id>")
@login_required
def update_user(user_id):
    user = service.update_user(get_active(User, user_id), body())
    return jsonify(service.user_json(user))


@bp.delete("/api/users/<int:user_id>")
@login_required
def delete_user(user_id):
    """Eliminar la cuenta: se anonimiza (no se borra la fila). 409 si es el último propietario de un restaurante."""
    service.delete_account(get_active(User, user_id))
    return jsonify(deleted=True)
