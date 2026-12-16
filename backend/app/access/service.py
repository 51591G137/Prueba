"""Role, membership, invitation, and RBAC privilege enforcement services."""

from datetime import timedelta
from typing import Literal

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.access.models import Invitation, Membership, Privilege, PrivilegeRole, Role
from app.access.schemas import InvitationResponse, MemberResponse, MyAccessResponse, RoleResponse
from app.core.config import Settings
from app.core.email import send_email
from app.core.errors import ConflictError, NotFoundError, PermissionDeniedError, ValidationAppError
from app.core.security import generate_invitation_token, hash_invitation_token
from app.core.utils import iso_utc, utcnow
from app.restaurants.models import Restaurant
from app.users.models import User


def system_role(db: Session, code: str) -> Role:
    """Fetch an active system-wide role by code."""
    role = db.scalar(
        sa.select(Role).where(
            Role.code == code,
            Role.restaurant_id.is_(None),
            Role.deleted_at.is_(None),
        )
    )
    if role is None:
        raise RuntimeError(f"Missing system role '{code}': were migrations applied?")
    return role


def resolve_restaurant_role(db: Session, restaurant_id: int, role_code: str) -> Role:
    """Fetch an active system role or restaurant-scoped role by code."""
    role = db.scalar(
        sa.select(Role).where(
            Role.code == role_code,
            sa.or_(Role.restaurant_id.is_(None), Role.restaurant_id == restaurant_id),
            Role.deleted_at.is_(None),
        )
    )
    if role is None:
        raise NotFoundError("El rol indicado no existe.")
    return role


def add_member(
    db: Session,
    user: User,
    restaurant: Restaurant,
    role_code: str,
    assigned_by: User | None = None,
) -> Membership:
    """Create a restaurant membership with a system role (caller commits)."""
    membership = Membership(
        user_id=user.id,
        restaurant_id=restaurant.id,
        role_id=system_role(db, role_code).id,
        assigned_by_user_id=(assigned_by or user).id,
    )
    db.add(membership)
    return membership


def active_memberships(db: Session, user_id: int) -> list[Membership]:
    """Return all active memberships for a user."""
    return list(
        db.scalars(
            sa.select(Membership).where(
                Membership.user_id == user_id,
                Membership.ended_at.is_(None),
            )
        )
    )


def end_memberships(db: Session, user: User) -> None:
    """Mark all active memberships of a user as ended (caller commits)."""
    now = utcnow()
    for membership in active_memberships(db, user.id):
        membership.ended_at = now


def last_owner_restaurants(db: Session, user: User) -> list[Restaurant]:
    """Return active restaurants where the user is the sole active owner."""
    owned = list(
        db.scalars(
            sa.select(Restaurant)
            .join(Membership, Membership.restaurant_id == Restaurant.id)
            .join(Role, Role.id == Membership.role_id)
            .where(
                Membership.user_id == user.id,
                Membership.ended_at.is_(None),
                Role.code == "owner",
                Restaurant.deleted_at.is_(None),
            )
            .order_by(Restaurant.id)
        )
    )
    sole_owned: list[Restaurant] = []
    for restaurant in owned:
        if not has_other_active_owner(db, restaurant.id, user.id):
            sole_owned.append(restaurant)
    return sole_owned


def has_other_active_owner(db: Session, restaurant_id: int, exclude_user_id: int) -> bool:
    """Return True if another active non-deleted owner exists in restaurant_id."""
    another_owner = db.scalar(
        sa.select(Membership.id)
        .join(Role, Role.id == Membership.role_id)
        .join(User, User.id == Membership.user_id)
        .where(
            Membership.restaurant_id == restaurant_id,
            Membership.user_id != exclude_user_id,
            Membership.ended_at.is_(None),
            Role.code == "owner",
            User.deleted_at.is_(None),
        )
        .limit(1)
    )
    return another_owner is not None


def get_active_membership(
    db: Session,
    user_id: int,
    restaurant_id: int,
) -> tuple[Membership, Role] | None:
    """Return (Membership, Role) for an active member of a restaurant, or None."""
    row = db.execute(
        sa.select(Membership, Role)
        .join(Role, Role.id == Membership.role_id)
        .where(
            Membership.user_id == user_id,
            Membership.restaurant_id == restaurant_id,
            Membership.ended_at.is_(None),
            Role.deleted_at.is_(None),
        )
        .limit(1)
    ).first()
    if row is None:
        return None
    return row[0], row[1]


def role_privilege_codes(db: Session, role: Role) -> set[str]:
    """Return the set of privilege codes granted to a role."""
    if role.all_privileges:
        return set(db.scalars(sa.select(Privilege.code)))
    return set(
        db.scalars(
            sa.select(Privilege.code)
            .join(PrivilegeRole, PrivilegeRole.privilege_id == Privilege.id)
            .where(PrivilegeRole.role_id == role.id)
        )
    )


def has_privilege(db: Session, role: Role, *any_of_codes: str) -> bool:
    """Return True if the role has all_privileges or at least one of any_of_codes."""
    if role.all_privileges:
        return True
    if not any_of_codes:
        return True
    codes = role_privilege_codes(db, role)
    return any(code in codes for code in any_of_codes)


def can_manage_role(db: Session, actor_role: Role, target_role: Role) -> bool:
    """Non-escalation rule: actor can manage target_role iff actor holds all its privileges."""
    if actor_role.all_privileges:
        return True
    if target_role.all_privileges:
        return False
    return role_privilege_codes(db, target_role) <= role_privilege_codes(db, actor_role)


def require_restaurant_member(db: Session, user: User, restaurant_id: int) -> Role:
    """Ensure the user is an active member of restaurant_id and return their Role."""
    found = get_active_membership(db, user.id, restaurant_id)
    if found is None:
        raise PermissionDeniedError("No perteneces a este restaurante.")
    return found[1]


def require_privilege(
    db: Session,
    user: User,
    restaurant_id: int,
    *any_of_codes: str,
) -> Role:
    """Ensure the user is an active member with at least one required privilege."""
    role = require_restaurant_member(db, user, restaurant_id)
    if not has_privilege(db, role, *any_of_codes):
        raise PermissionDeniedError("No tienes permiso para realizar esta acción.")
    return role


def get_my_access(db: Session, user: User, restaurant_id: int) -> MyAccessResponse:
    """Return the authenticated user's role and effective privilege codes for a restaurant."""
    role = require_restaurant_member(db, user, restaurant_id)
    return MyAccessResponse(
        restaurant_id=restaurant_id,
        role_id=role.id,
        role_code=role.code,
        role_name=role.name,
        privileges=sorted(role_privilege_codes(db, role)),
    )


def list_roles(db: Session, restaurant_id: int) -> list[RoleResponse]:
    """List system roles and restaurant-specific roles with their privileges."""
    roles = list(
        db.scalars(
            sa.select(Role)
            .where(
                sa.or_(Role.restaurant_id.is_(None), Role.restaurant_id == restaurant_id),
                Role.deleted_at.is_(None),
            )
            .order_by(Role.id)
        )
    )
    return [
        RoleResponse(
            id=role.id,
            restaurant_id=role.restaurant_id,
            code=role.code,
            name=role.name,
            description=role.description,
            all_privileges=role.all_privileges,
            privileges=sorted(role_privilege_codes(db, role)),
        )
        for role in roles
    ]


def _member_response(membership: Membership, user: User, role: Role) -> MemberResponse:
    return MemberResponse(
        user_id=user.id,
        username=user.username,
        role_id=role.id,
        role_code=role.code,
        role_name=role.name,
        assigned_at=iso_utc(membership.assigned_at),
    )


def list_members(db: Session, restaurant_id: int) -> list[MemberResponse]:
    """List active staff members of a restaurant."""
    rows = db.execute(
        sa.select(Membership, User, Role)
        .join(User, User.id == Membership.user_id)
        .join(Role, Role.id == Membership.role_id)
        .where(
            Membership.restaurant_id == restaurant_id,
            Membership.ended_at.is_(None),
            User.deleted_at.is_(None),
            Role.deleted_at.is_(None),
        )
        .order_by(Membership.id)
    ).all()
    return [_member_response(row[0], row[1], row[2]) for row in rows]


def update_member_role(
    db: Session,
    *,
    restaurant_id: int,
    target_user_id: int,
    new_role_code: str,
    actor: User,
    actor_role: Role,
) -> MemberResponse:
    """Change an active member's role enforcing non-escalation and last-owner protection."""
    found = get_active_membership(db, target_user_id, restaurant_id)
    target_user = db.get(User, target_user_id)
    if found is None or target_user is None or target_user.deleted_at is not None:
        raise NotFoundError("Esa persona no pertenece a este restaurante.")
    current_membership, current_role = found
    new_role = resolve_restaurant_role(db, restaurant_id, new_role_code)

    if not can_manage_role(db, actor_role, current_role) or not can_manage_role(db, actor_role, new_role):
        raise PermissionDeniedError("No tienes permiso para otorgar o modificar ese rol.")

    if current_role.code == "owner" and new_role.code != "owner":
        if not has_other_active_owner(db, restaurant_id, target_user_id):
            raise ConflictError("No se puede degradar al único propietario del restaurante.")

    if current_role.id == new_role.id:
        return _member_response(current_membership, target_user, current_role)

    current_membership.ended_at = utcnow()
    db.flush()
    new_membership = Membership(
        user_id=target_user_id,
        restaurant_id=restaurant_id,
        role_id=new_role.id,
        assigned_by_user_id=actor.id,
    )
    db.add(new_membership)
    db.commit()
    return _member_response(new_membership, target_user, new_role)


def remove_member(
    db: Session,
    *,
    restaurant_id: int,
    target_user_id: int,
    actor: User,
    actor_role: Role,
) -> None:
    """End a member's active membership (voluntary leave or team.manage)."""
    found = get_active_membership(db, target_user_id, restaurant_id)
    if found is None:
        raise NotFoundError("Esa persona no pertenece a este restaurante.")
    membership, current_role = found

    if target_user_id != actor.id:
        if not has_privilege(db, actor_role, "team.manage") or not can_manage_role(db, actor_role, current_role):
            raise PermissionDeniedError("No tienes permiso para quitar a esta persona del equipo.")

    if current_role.code == "owner" and not has_other_active_owner(db, restaurant_id, target_user_id):
        raise ConflictError("No se puede quitar al único propietario del restaurante.")

    membership.ended_at = utcnow()
    db.commit()


def _invitation_response(invitation: Invitation, role: Role) -> InvitationResponse:
    now = utcnow()
    expires = invitation.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=now.tzinfo)
    effective_status = invitation.status
    if effective_status == "pendiente" and expires <= now:
        effective_status = "caducada"
    status_val: Literal["pendiente", "aceptada", "rechazada", "revocada", "caducada"] = effective_status  # type: ignore[assignment]
    return InvitationResponse(
        id=invitation.id,
        restaurant_id=invitation.restaurant_id,
        role_id=role.id,
        role_code=role.code,
        role_name=role.name,
        email=invitation.email,
        status=status_val,
        created_at=iso_utc(invitation.created_at),
        expires_at=iso_utc(invitation.expires_at),
        responded_at=iso_utc(invitation.responded_at),
    )


def create_invitation(
    db: Session,
    settings: Settings,
    *,
    restaurant: Restaurant,
    actor: User,
    actor_role: Role,
    email: str,
    role_code: str,
) -> InvitationResponse:
    """Create a pending restaurant invitation and email the tokenized link."""
    target_role = resolve_restaurant_role(db, restaurant.id, role_code)
    if not can_manage_role(db, actor_role, target_role):
        raise PermissionDeniedError("No tienes permiso para invitar con ese rol.")

    existing_user = db.scalar(sa.select(User).where(User.email == email, User.deleted_at.is_(None)))
    if existing_user is not None and get_active_membership(db, existing_user.id, restaurant.id) is not None:
        raise ConflictError("Esta persona ya forma parte del restaurante.")

    now = utcnow()
    pending = db.scalar(
        sa.select(Invitation).where(
            Invitation.restaurant_id == restaurant.id,
            Invitation.email == email,
            Invitation.status == "pendiente",
        )
    )
    if pending is not None:
        expires = pending.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=now.tzinfo)
        if expires > now:
            raise ConflictError("Ya existe una invitación pendiente para este email en el restaurante.")
        pending.status = "caducada"
        pending.responded_at = now
        db.flush()

    raw_token = generate_invitation_token()
    invitation = Invitation(
        restaurant_id=restaurant.id,
        role_id=target_role.id,
        email=email,
        invited_by_user_id=actor.id,
        token_hash=hash_invitation_token(raw_token),
        status="pendiente",
        expires_at=now + timedelta(days=7),
    )
    db.add(invitation)
    db.commit()

    invite_link = f"{settings.public_app_url.rstrip('/')}/invitations/accept?token={raw_token}"
    body_text = (
        f"Hola,\n\n"
        f"{actor.username} te ha invitado a unirte a «{restaurant.name}» con el rol «{target_role.name}».\n"
        f"Acepta la invitación en el siguiente enlace (válido 7 días):\n"
        f"{invite_link}\n"
    )
    send_email(email, f"Invitación a {restaurant.name} - Mi Restaurante", body_text, settings=settings)
    return _invitation_response(invitation, target_role)


def list_invitations(db: Session, restaurant_id: int) -> list[InvitationResponse]:
    """List invitations for a restaurant ordered newest first."""
    rows = db.execute(
        sa.select(Invitation, Role)
        .join(Role, Role.id == Invitation.role_id)
        .where(Invitation.restaurant_id == restaurant_id)
        .order_by(Invitation.id.desc())
    ).all()
    return [_invitation_response(row[0], row[1]) for row in rows]


def revoke_invitation(
    db: Session,
    *,
    restaurant_id: int,
    invitation_id: int,
    actor_role: Role,
) -> InvitationResponse:
    """Revoke a pending restaurant invitation."""
    invitation = db.get(Invitation, invitation_id)
    if invitation is None or invitation.restaurant_id != restaurant_id:
        raise NotFoundError("No encontrado.")
    role = db.get(Role, invitation.role_id)
    if role is None:
        raise NotFoundError("No encontrado.")
    if not can_manage_role(db, actor_role, role):
        raise PermissionDeniedError("No tienes permiso para revocar esta invitación.")
    if invitation.status != "pendiente":
        raise ConflictError("Solo se pueden revocar invitaciones pendientes.")
    invitation.status = "revocada"
    invitation.responded_at = utcnow()
    db.commit()
    return _invitation_response(invitation, role)


def accept_invitation(db: Session, *, user: User, raw_token: str) -> MemberResponse:
    """Accept a pending invitation matching the authenticated user's email."""
    token_hash = hash_invitation_token(raw_token)
    invitation = db.scalar(sa.select(Invitation).where(Invitation.token_hash == token_hash))
    now = utcnow()
    if invitation is None or invitation.status != "pendiente":
        raise ValidationAppError("La invitación no es válida o ya ha sido utilizada.")
    expires = invitation.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=now.tzinfo)
    if expires <= now:
        invitation.status = "caducada"
        invitation.responded_at = now
        db.commit()
        raise ValidationAppError("La invitación ha caducado.")

    restaurant = db.get(Restaurant, invitation.restaurant_id)
    if restaurant is None or restaurant.deleted_at is not None:
        raise NotFoundError("El restaurante ya no existe.")
    if (user.email or "").lower() != invitation.email.lower():
        raise PermissionDeniedError("Esta invitación pertenece a otro correo electrónico.")
    if get_active_membership(db, user.id, restaurant.id) is not None:
        raise ConflictError("Ya formas parte de este restaurante.")

    role = db.get(Role, invitation.role_id)
    if role is None or role.deleted_at is not None:
        raise NotFoundError("El rol de la invitación ya no existe.")

    membership = Membership(
        user_id=user.id,
        restaurant_id=restaurant.id,
        role_id=role.id,
        assigned_by_user_id=invitation.invited_by_user_id,
    )
    db.add(membership)
    invitation.status = "aceptada"
    invitation.accepted_by_user_id = user.id
    invitation.responded_at = now
    db.commit()
    return _member_response(membership, user, role)
