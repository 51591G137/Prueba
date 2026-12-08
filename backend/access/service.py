"""Roles y pertenencia a restaurantes.

En este paso solo se usa para que quien crea un restaurante quede como su propietario y para proteger al
último propietario. Las comprobaciones de permisos llegan en el paso siguiente."""
from ..core.extensions import db
from ..core.utils import utcnow
from ..restaurants.models import Restaurant
from ..users.models import User
from .models import Membership, Role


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
