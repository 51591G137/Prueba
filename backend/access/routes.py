from flask import Blueprint, jsonify

from ..core.errors import ApiError
from ..core.queries import get_active
from ..core.validation import body
from ..restaurants.models import Restaurant
from . import service
from .auth import current_user
from .permissions import me_json, require, require_member, require_self

bp = Blueprint("access", __name__)


@bp.get("/api/restaurants/<int:restaurant_id>/me")
def me(restaurant_id):
    """Qué rol y qué privilegios tiene en este restaurante quien hace la petición (la app muestra o esconde botones)."""
    get_active(Restaurant, restaurant_id)
    return jsonify(me_json(require_member(restaurant_id)))


@bp.get("/api/restaurants/<int:restaurant_id>/team")
def get_team(restaurant_id):
    get_active(Restaurant, restaurant_id)
    return jsonify(service.team(require(restaurant_id, "team.manage")))


@bp.post("/api/restaurants/<int:restaurant_id>/team")
def add_member(restaurant_id):
    """Solo para desarrollar: añade una cuenta que ya existe, como si hubiera aceptado una invitación."""
    restaurant = get_active(Restaurant, restaurant_id)
    access = require(restaurant_id, "team.manage")
    service.add_existing_member(access, restaurant, body())
    return jsonify(service.team(access)), 201


@bp.patch("/api/restaurants/<int:restaurant_id>/team/<int:membership_id>")
def change_role(restaurant_id, membership_id):
    get_active(Restaurant, restaurant_id)
    access = require(restaurant_id, "team.manage")
    service.change_role(access, membership_id, body())
    return jsonify(service.team(access))


@bp.delete("/api/restaurants/<int:restaurant_id>/team/<int:membership_id>")
def remove_member(restaurant_id, membership_id):
    get_active(Restaurant, restaurant_id)
    access = require(restaurant_id, "team.manage")
    service.remove_member(access, membership_id)
    return jsonify(service.team(access))


@bp.post("/api/restaurants/<int:restaurant_id>/leave")
def leave(restaurant_id):
    """Dejar el restaurante uno mismo (salvo el último propietario)."""
    get_active(Restaurant, restaurant_id)
    service.leave(require_member(restaurant_id))
    return jsonify(left=True)


@bp.post("/api/restaurants/<int:restaurant_id>/invitations")
def invite(restaurant_id):
    restaurant = get_active(Restaurant, restaurant_id)
    access = require(restaurant_id, "team.manage")
    invitation, role, token = service.create_invitation(access, restaurant, body())
    data = service.invitation_json(invitation, role, access.user.username)
    data["token"] = token  # solo se conoce ahora: en la base de datos queda su huella
    return jsonify(data), 201


@bp.post("/api/invitations/<int:invitation_id>/revoke")
def revoke(invitation_id):
    invitation = service.get_invitation(invitation_id)
    access = require(invitation.restaurant_id, "team.manage")
    service.revoke_invitation(access, invitation)
    return jsonify(revoked=True)


@bp.get("/api/users/<int:user_id>/invitations")
def my_invitations(user_id):
    """Invitaciones pendientes para el email de esta cuenta (sin login, es como llegan a quien ya tiene cuenta)."""
    return jsonify(service.invitations_for(require_self(user_id)))


@bp.post("/api/invitations/<int:invitation_id>/accept")
def accept(invitation_id):
    restaurant, role = service.accept_invitation(service.get_invitation(invitation_id), current_user())
    return jsonify(restaurant_id=restaurant.id, restaurant=restaurant.name, role=role.name)


@bp.post("/api/invitations/<int:invitation_id>/decline")
def decline(invitation_id):
    service.decline_invitation(service.get_invitation(invitation_id), current_user())
    return jsonify(declined=True)


@bp.get("/api/invitations/by-token/<token>")
def preview(token):
    """Lo que ve quien abre el enlace de una invitación."""
    return jsonify(service.invitation_preview(service.invitation_by_token(token)))


def _by_token():
    token = body().get("token")
    if not isinstance(token, str) or not token:
        raise ApiError("Falta el código de la invitación.")
    return service.invitation_by_token(token)


@bp.post("/api/invitations/accept")
def accept_by_token():
    restaurant, role = service.accept_invitation(_by_token(), current_user())
    return jsonify(restaurant_id=restaurant.id, restaurant=restaurant.name, role=role.name)


@bp.post("/api/invitations/decline")
def decline_by_token():
    service.decline_invitation(_by_token(), current_user())
    return jsonify(declined=True)
