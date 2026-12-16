"""Equipo de un restaurante: quién trabaja en él y con qué rol, invitaciones y las reglas para cambiarlo.

Reglas (siempre por restaurante):
  1. Cada restaurante tiene siempre al menos un propietario activo: no se puede quitar ni degradar al último.
  2. Nadie puede cambiar ni quitar un rol que no podría otorgar (así un encargado no toca a un propietario), ni
     ofrecer más de lo que tiene (regla de no escalada; ver permissions.can_grant).
  3. Una persona tiene un solo rol activo por restaurante."""
import hashlib
import secrets
from datetime import timedelta

from sqlalchemy.exc import IntegrityError

from ..core.errors import ApiError
from ..core.extensions import db
from ..core.locks import lock_row
from ..core.utils import iso_utc, utcnow
from ..core.validation import email_field, id_field
from ..restaurants.models import Restaurant
from ..users.models import User
from .models import Invitation, Membership, Role
from .permissions import access_of, can_grant, role_is_usable

INVITATION_DAYS = 7
STATUS_TEXT = {"aceptada": "ya fue aceptada", "rechazada": "ya fue rechazada", "revocada": "fue revocada", "caducada": "ha caducado"}


def system_role(code):
    role = Role.query.filter_by(code=code, restaurant_id=None).filter(Role.deleted_at.is_(None)).first()
    if role is None:
        raise RuntimeError(f"Falta el rol de sistema «{code}»: ¿se aplicaron las migraciones?")
    return role


def add_member(user, restaurant, role_code, assigned_by=None):
    """Añade a una persona a un restaurante con un rol de sistema (no confirma: lo hace quien llama)."""
    membership = Membership(
        user_id=user.id,
        restaurant_id=restaurant.id,
        role_id=system_role(role_code).id,
        assigned_by_user_id=(assigned_by or user).id,
    )
    db.session.add(membership)
    return membership


def active_memberships(user_id):
    return Membership.query.filter_by(user_id=user_id, ended_at=None)


def end_memberships(user):
    for membership in active_memberships(user.id):
        membership.ended_at = utcnow()


def last_owner_restaurants(user):
    """Restaurantes (no archivados) cuyo único propietario activo es esta persona."""
    owned = (
        Restaurant.query.join(Membership, Membership.restaurant_id == Restaurant.id)
        .join(Role, Role.id == Membership.role_id)
        .filter(
            Membership.user_id == user.id,
            Membership.ended_at.is_(None),
            Role.code == "owner",
            Restaurant.deleted_at.is_(None),
        )
        .order_by(Restaurant.id)
        .all()
    )
    result = []
    for restaurant in owned:
        another_owner = (
            db.session.query(Membership.id)
            .join(Role, Role.id == Membership.role_id)
            .join(User, User.id == Membership.user_id)
            .filter(
                Membership.restaurant_id == restaurant.id,
                Membership.user_id != user.id,
                Membership.ended_at.is_(None),
                Role.code == "owner",
                User.deleted_at.is_(None),
            )
            .first()
        )
        if another_owner is None:
            result.append(restaurant)
    return result


# --- Equipo ------------------------------------------------------------------------------------------------------


def get_role(role_id, restaurant_id):
    role = db.session.get(Role, role_id) if role_id is not None else None
    if not role_is_usable(role, restaurant_id):
        raise ApiError("Ese rol no existe en este restaurante.", 404)
    return role


def role_json(role, access=None):
    data = {
        "id": role.id,
        "code": role.code,
        "name": role.name,
        "description": role.description,
        "all_privileges": role.all_privileges,
        "kitchen_only": role.kitchen_only,
    }
    if access is not None:
        data["grantable"] = can_grant(access, role)
    return data


def list_roles(access):
    roles = (
        Role.query.filter(Role.deleted_at.is_(None), db.or_(Role.restaurant_id.is_(None), Role.restaurant_id == access.restaurant_id))
        .order_by(Role.id)
        .all()
    )
    return [role_json(role, access) for role in roles]


def other_owners(restaurant_id, excluding_membership_id):
    """Cuántos propietarios activos tiene el restaurante además de esta pertenencia."""
    return (
        Membership.query.join(Role, Role.id == Membership.role_id)
        .join(User, User.id == Membership.user_id)
        .filter(
            Membership.restaurant_id == restaurant_id,
            Membership.ended_at.is_(None),
            Membership.id != excluding_membership_id,
            Role.all_privileges.is_(True),
            User.deleted_at.is_(None),
        )
        .count()
    )


def _protect_last_owner(membership, role, new_role=None):
    """Regla 1: no se puede quitar ni degradar al último propietario."""
    if role.all_privileges and (new_role is None or not new_role.all_privileges):
        if other_owners(membership.restaurant_id, membership.id) == 0:
            raise ApiError("Cada restaurante necesita al menos un propietario: nombra antes a otro.", 409)


def _member_json(membership, user, role, assigned_by, access):
    return {
        "id": membership.id,
        "user_id": user.id,
        "username": user.username,
        "email": user.email,
        "role": {"id": role.id, "code": role.code, "name": role.name},
        "assigned_at": iso_utc(membership.assigned_at),
        "assigned_by": assigned_by,
        "is_you": user.id == access.user.id,
        "editable": can_grant(access, role),
    }


def invitation_json(invitation, role, inviter_name=None):
    return {
        "id": invitation.id,
        "restaurant_id": invitation.restaurant_id,
        "email": invitation.email,
        "role": {"id": role.id, "code": role.code, "name": role.name},
        "invited_by": inviter_name,
        "status": invitation.status,
        "created_at": iso_utc(invitation.created_at),
        "expires_at": iso_utc(invitation.expires_at),
    }


def expire_stale():
    """Las invitaciones pendientes que pasaron su fecha pasan a «caducada» (así se puede invitar de nuevo)."""
    Invitation.query.filter(Invitation.status == "pendiente", Invitation.expires_at <= utcnow()).update(
        {"status": "caducada"}, synchronize_session=False
    )
    db.session.commit()


def _names(user_ids):
    ids = {i for i in user_ids if i is not None}
    return {u.id: u.username for u in User.query.filter(User.id.in_(ids))} if ids else {}


def team(access):
    """Pantalla de equipo: quién trabaja aquí, las invitaciones pendientes y los roles que se pueden ofrecer."""
    expire_stale()
    rows = (
        db.session.query(Membership, User, Role)
        .join(User, User.id == Membership.user_id)
        .join(Role, Role.id == Membership.role_id)
        .filter(Membership.restaurant_id == access.restaurant_id, Membership.ended_at.is_(None))
        .order_by(Membership.id)
        .all()
    )
    pending = (
        db.session.query(Invitation, Role)
        .join(Role, Role.id == Invitation.role_id)
        .filter(Invitation.restaurant_id == access.restaurant_id, Invitation.status == "pendiente")
        .order_by(Invitation.id)
        .all()
    )
    names = _names([m.assigned_by_user_id for m, _u, _r in rows] + [i.invited_by_user_id for i, _r in pending])
    return {
        "members": [_member_json(m, u, r, names.get(m.assigned_by_user_id), access) for m, u, r in rows],
        "invitations": [invitation_json(i, r, names.get(i.invited_by_user_id)) for i, r in pending],
        "roles": list_roles(access),
    }


def _membership(restaurant_id, membership_id):
    membership = db.session.get(Membership, membership_id)
    if membership is None or membership.restaurant_id != restaurant_id or membership.ended_at is not None:
        raise ApiError("Esa persona no trabaja en este restaurante.", 404)
    return membership


def _commit_membership():
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ApiError("Esa persona ya trabaja en este restaurante.", 409)


def add_existing_member(access, restaurant, data):
    """SOLO PARA DESARROLLAR (sin login no se pueden aceptar invitaciones de punta a punta): añade directamente una
    cuenta que ya existe, como si hubiera aceptado una invitación."""
    role = get_role(id_field(data, "role_id", "El rol"), restaurant.id)
    if not can_grant(access, role):
        raise ApiError("No puedes dar un rol con más privilegios de los que tú tienes.", 403)
    user = db.session.get(User, id_field(data, "user_id", "El usuario"))
    if user is None or user.deleted_at is not None:
        raise ApiError("Ese usuario no existe.", 404)
    if access_of(user, restaurant.id) is not None:
        raise ApiError("Esa persona ya trabaja en este restaurante.", 409)
    membership = Membership(user_id=user.id, restaurant_id=restaurant.id, role_id=role.id, assigned_by_user_id=access.user.id)
    db.session.add(membership)
    _commit_membership()
    return membership


def _lock_restaurant(restaurant_id):
    """Los cambios del equipo de un restaurante se hacen de uno en uno: así dos propietarios que se degraden a la vez no
    pueden dejar el restaurante sin ninguno (la regla 1 se comprueba con el estado que dejó el anterior)."""
    lock_row(db.session.get(Restaurant, restaurant_id))


def change_role(access, membership_id, data):
    _lock_restaurant(access.restaurant_id)
    membership = _membership(access.restaurant_id, membership_id)
    current = db.session.get(Role, membership.role_id)
    new_role = get_role(id_field(data, "role_id", "El rol"), access.restaurant_id)
    if current.id == new_role.id:
        return membership
    if not can_grant(access, current) or not can_grant(access, new_role):
        raise ApiError("No puedes cambiar a esta persona a ese rol: necesitas tener todos los privilegios de ambos roles.", 403)
    _protect_last_owner(membership, current, new_role)
    membership.role_id = new_role.id
    membership.assigned_by_user_id = access.user.id
    db.session.commit()
    return membership


def remove_member(access, membership_id):
    _lock_restaurant(access.restaurant_id)
    membership = _membership(access.restaurant_id, membership_id)
    role = db.session.get(Role, membership.role_id)
    if not can_grant(access, role):
        raise ApiError("No puedes quitar a alguien con un rol que no podrías otorgar.", 403)
    _protect_last_owner(membership, role)
    membership.ended_at = utcnow()
    db.session.commit()


def leave(access):
    """Dejar el restaurante uno mismo (cualquier rol), salvo el último propietario."""
    _lock_restaurant(access.restaurant_id)
    db.session.refresh(access.membership)
    if access.membership.ended_at is not None:
        raise ApiError("Ya no trabajas en este restaurante.", 409)
    _protect_last_owner(access.membership, access.role)
    access.membership.ended_at = utcnow()
    db.session.commit()


# --- Invitaciones ---------------------------------------------------------------------------------------------------


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def create_invitation(access, restaurant, data):
    """Invita por email. Devuelve la invitación y el código secreto del enlace (solo se conoce ahora: se guarda su
    huella). Quien invita solo puede ofrecer roles que podría otorgar."""
    email = email_field(data)
    if email is None:
        raise ApiError("El email es obligatorio.")
    role = get_role(id_field(data, "role_id", "El rol"), restaurant.id)
    if not can_grant(access, role):
        raise ApiError("No puedes ofrecer un rol con más privilegios de los que tú tienes.", 403)
    expire_stale()
    already = (
        Membership.query.join(User, User.id == Membership.user_id)
        .filter(Membership.restaurant_id == restaurant.id, Membership.ended_at.is_(None), User.email == email)
        .first()
    )
    if already is not None:
        raise ApiError("Esa persona ya trabaja en este restaurante.", 409)
    token = secrets.token_urlsafe(24)
    invitation = Invitation(
        restaurant_id=restaurant.id,
        role_id=role.id,
        email=email,
        invited_by_user_id=access.user.id,
        token_hash=_hash(token),
        expires_at=utcnow() + timedelta(days=INVITATION_DAYS),
    )
    db.session.add(invitation)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ApiError("Ya hay una invitación pendiente para ese email.", 409)
    return invitation, role, token


def get_invitation(invitation_id):
    invitation = db.session.get(Invitation, invitation_id)
    if invitation is None:
        raise ApiError("No encontrado.", 404)
    return invitation


def revoke_invitation(access, invitation):
    role = db.session.get(Role, invitation.role_id)
    if not can_grant(access, role):
        raise ApiError("No puedes revocar una invitación a un rol que no podrías otorgar.", 403)
    _require_pending(invitation)
    invitation.status = "revocada"
    invitation.responded_at = utcnow()
    db.session.commit()


def _require_pending(invitation):
    expire_stale()
    db.session.refresh(invitation)
    if invitation.status != "pendiente":
        raise ApiError(f"Esta invitación {STATUS_TEXT.get(invitation.status, invitation.status)}.", 409)


def _check_recipient(invitation, user):
    if not user.email or user.email != invitation.email:
        raise ApiError("Esta invitación es para otra cuenta (otro email).", 403)


def accept_invitation(invitation, user):
    _require_pending(invitation)
    _check_recipient(invitation, user)
    restaurant = db.session.get(Restaurant, invitation.restaurant_id)
    if restaurant is None or restaurant.deleted_at is not None:
        raise ApiError("Ese restaurante ya no existe.", 404)
    if access_of(user, restaurant.id) is not None:
        raise ApiError("Ya trabajas en este restaurante.", 409)
    # Sin escalada: quien invitó debe seguir pudiendo ofrecer ese rol (si lo han quitado o degradado, ya no vale)
    role = db.session.get(Role, invitation.role_id)
    inviter = db.session.get(User, invitation.invited_by_user_id) if invitation.invited_by_user_id else None
    inviter_access = access_of(inviter, restaurant.id) if inviter is not None and inviter.deleted_at is None else None
    if inviter_access is None or not inviter_access.can("team.manage") or not can_grant(inviter_access, role):
        invitation.status = "revocada"
        invitation.responded_at = utcnow()
        db.session.commit()
        raise ApiError("La invitación ya no es válida: quien la hizo ya no puede ofrecer ese rol.", 409)
    db.session.add(Membership(user_id=user.id, restaurant_id=restaurant.id, role_id=role.id, assigned_by_user_id=invitation.invited_by_user_id))
    invitation.status = "aceptada"
    invitation.responded_at = utcnow()
    invitation.accepted_by_user_id = user.id
    _commit_membership()
    return restaurant, role


def decline_invitation(invitation, user):
    _require_pending(invitation)
    _check_recipient(invitation, user)
    invitation.status = "rechazada"
    invitation.responded_at = utcnow()
    db.session.commit()


def invitation_by_token(token):
    invitation = Invitation.query.filter_by(token_hash=_hash(token or "")).first()
    if invitation is None:
        raise ApiError("No encontrado.", 404)
    return invitation


def invitation_preview(invitation):
    """Lo que ve quien abre el enlace: a qué restaurante y con qué rol se le invita."""
    expire_stale()
    db.session.refresh(invitation)
    restaurant = db.session.get(Restaurant, invitation.restaurant_id)
    role = db.session.get(Role, invitation.role_id)
    inviter = db.session.get(User, invitation.invited_by_user_id) if invitation.invited_by_user_id else None
    data = invitation_json(invitation, role, inviter.username if inviter and inviter.deleted_at is None else None)
    data["restaurant"] = restaurant.name if restaurant is not None and restaurant.deleted_at is None else None
    return data


def invitations_for(user):
    """Invitaciones pendientes dirigidas al email de esta cuenta."""
    if not user.email:
        return []
    expire_stale()
    rows = (
        db.session.query(Invitation, Role, Restaurant)
        .join(Role, Role.id == Invitation.role_id)
        .join(Restaurant, Restaurant.id == Invitation.restaurant_id)
        .filter(Invitation.email == user.email, Invitation.status == "pendiente", Restaurant.deleted_at.is_(None))
        .order_by(Invitation.id)
        .all()
    )
    names = _names([i.invited_by_user_id for i, _r, _x in rows])
    result = []
    for invitation, role, restaurant in rows:
        data = invitation_json(invitation, role, names.get(invitation.invited_by_user_id))
        data["restaurant"] = restaurant.name
        result.append(data)
    return result
