from ..core.extensions import db, partial_unique
from ..core.mixins import SoftDelete, Timestamps
from ..core.utils import utcnow


class Role(db.Model, Timestamps, SoftDelete):
    """Rol de sistema (restaurant_id vacío, igual en todos los restaurantes) o rol propio de un restaurante."""

    __tablename__ = "roles"

    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(db.Integer, db.ForeignKey("restaurants.id"), index=True)
    code = db.Column(db.String(30), unique=True)  # owner, manager, waiter, cook; nulo en los roles propios
    name = db.Column(db.String(60), nullable=False)
    description = db.Column(db.String(200))
    all_privileges = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    # Quien tiene este rol solo ve los platos que pasan por cocina (items.necesita_cocina): el cocinero.
    kitchen_only = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())

    __table_args__ = (partial_unique("uq_roles_restaurant_name", "restaurant_id", "name", where="deleted_at IS NULL"),)


class Privilege(db.Model):
    """Catálogo cerrado de privilegios: cada uno es algo que el código comprueba."""

    __tablename__ = "privileges"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(50), unique=True, nullable=False)
    name = db.Column(db.String(80), nullable=False)
    description = db.Column(db.String(200))
    category = db.Column(db.String(30))


class PrivilegeRole(db.Model):
    """Enlace puro: qué privilegios tiene cada rol (se borra de verdad)."""

    __tablename__ = "privilege_role"

    id = db.Column(db.Integer, primary_key=True)
    privilege_id = db.Column(db.Integer, db.ForeignKey("privileges.id", ondelete="CASCADE"), nullable=False)
    role_id = db.Column(db.Integer, db.ForeignKey("roles.id", ondelete="CASCADE"), nullable=False)

    __table_args__ = (db.UniqueConstraint("privilege_id", "role_id", name="uq_privilege_role_pair"),)


class Membership(db.Model):
    """Qué rol tiene una persona en un restaurante (tabla users_restaurants_roles)."""

    __tablename__ = "users_restaurants_roles"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    restaurant_id = db.Column(db.Integer, db.ForeignKey("restaurants.id"), nullable=False, index=True)
    role_id = db.Column(db.Integer, db.ForeignKey("roles.id"), nullable=False)
    assigned_by_user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    assigned_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utcnow, server_default=db.func.current_timestamp()
    )
    ended_at = db.Column(db.DateTime(timezone=True))  # vacío = sigue en el restaurante

    __table_args__ = (
        partial_unique("uq_users_restaurants_roles_active", "user_id", "restaurant_id", where="ended_at IS NULL"),
    )


class Invitation(db.Model):
    """Invitación de un propietario a una persona para que entre en su restaurante con un rol."""

    __tablename__ = "invitations"

    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(db.Integer, db.ForeignKey("restaurants.id"), nullable=False, index=True)
    role_id = db.Column(db.Integer, db.ForeignKey("roles.id"), nullable=False)
    email = db.Column(db.String(254), nullable=False)
    invited_by_user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    token_hash = db.Column(db.String(64), unique=True, nullable=False)
    status = db.Column(db.String(12), nullable=False, default="pendiente", server_default="pendiente")
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utcnow, server_default=db.func.current_timestamp()
    )
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False)
    responded_at = db.Column(db.DateTime(timezone=True))
    accepted_by_user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))

    __table_args__ = (
        partial_unique("uq_invitations_pending", "restaurant_id", "email", where="status = 'pendiente'"),
    )
