"""Permisos: qué puede hacer cada persona en cada restaurante.

Los privilegios son un catálogo cerrado (tabla privileges). Cada persona tiene un rol por restaurante
(users_restaurants_roles); el rol le da sus privilegios (privilege_role) y el propietario los tiene todos
(roles.all_privileges). Los permisos se evalúan SIEMPRE por restaurante, nunca de forma global."""
from ..core.errors import ApiError
from ..core.extensions import db
from .auth import current_user
from .models import Membership, Privilege, PrivilegeRole, Role


class Access:
    """Lo que una persona puede hacer en un restaurante concreto."""

    def __init__(self, user, membership, role, privileges):
        self.user = user
        self.membership = membership
        self.role = role
        self.privileges = frozenset(privileges)

    @property
    def restaurant_id(self):
        return self.membership.restaurant_id

    @property
    def all_privileges(self):
        return self.role.all_privileges

    @property
    def kitchen_only(self):
        return self.role.kitchen_only

    def can(self, code):
        return self.all_privileges or code in self.privileges

    def can_any(self, *codes):
        return any(self.can(code) for code in codes)


def all_codes():
    return {code for (code,) in db.session.query(Privilege.code)}


def role_privileges(role):
    """Códigos de los privilegios de un rol (todos, si el rol los tiene todos)."""
    if role.all_privileges:
        return all_codes()
    rows = (
        db.session.query(Privilege.code)
        .join(PrivilegeRole, PrivilegeRole.privilege_id == Privilege.id)
        .filter(PrivilegeRole.role_id == role.id)
    )
    return {code for (code,) in rows}


def access_of(user, restaurant_id):
    """Lo que puede hacer esta persona en este restaurante, o None si no trabaja en él."""
    membership = Membership.query.filter_by(user_id=user.id, restaurant_id=restaurant_id, ended_at=None).first()
    if membership is None:
        return None
    role = db.session.get(Role, membership.role_id)
    return Access(user, membership, role, role_privileges(role))


def require_member(restaurant_id):
    """Quien hace la petición debe trabajar en el restaurante (con cualquier rol)."""
    access = access_of(current_user(), restaurant_id)
    if access is None:
        raise ApiError("No trabajas en este restaurante.", 403)
    return access


def require(restaurant_id, *codes, any_of=False):
    """Quien hace la petición debe tener el privilegio (o todos los indicados; con any_of, alguno de ellos)."""
    access = require_member(restaurant_id)
    allowed = access.can_any(*codes) if any_of else all(access.can(code) for code in codes)
    if not allowed:
        raise ApiError("No tienes permiso para hacer esto en este restaurante.", 403)
    return access


def require_self(user_id):
    """Quien hace la petición debe ser esa misma persona."""
    user = current_user()
    if user.id != user_id:
        raise ApiError("Solo puedes hacer esto con tu propia cuenta.", 403)
    return user


def role_is_usable(role, restaurant_id):
    """Un rol de sistema o propio de este restaurante, no archivado."""
    return role is not None and role.deleted_at is None and role.restaurant_id in (None, restaurant_id)


def can_grant(access, role):
    """Regla de no escalada: solo se puede otorgar (o tocar) un rol si se tienen todos sus privilegios. El rol de
    propietario, que los tiene todos, solo lo otorga quien también los tiene."""
    if not role_is_usable(role, access.restaurant_id):
        return False
    if access.all_privileges:
        return True
    return not role.all_privileges and role_privileges(role) <= access.privileges


def me_json(access):
    return {
        "user_id": access.user.id,
        "restaurant_id": access.restaurant_id,
        "role": {"id": access.role.id, "code": access.role.code, "name": access.role.name},
        "all_privileges": access.all_privileges,
        "kitchen_only": access.kitchen_only,
        "privileges": sorted(access.privileges),
    }
