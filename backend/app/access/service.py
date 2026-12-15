"""Role, membership, and RBAC privilege enforcement services."""

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.access.models import Membership, Privilege, PrivilegeRole, Role
from app.core.errors import PermissionDeniedError
from app.core.utils import utcnow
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
        another_owner = db.scalar(
            sa.select(Membership.id)
            .join(Role, Role.id == Membership.role_id)
            .join(User, User.id == Membership.user_id)
            .where(
                Membership.restaurant_id == restaurant.id,
                Membership.user_id != user.id,
                Membership.ended_at.is_(None),
                Role.code == "owner",
                User.deleted_at.is_(None),
            )
            .limit(1)
        )
        if another_owner is None:
            sole_owned.append(restaurant)
    return sole_owned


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
