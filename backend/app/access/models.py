"""ORM models for roles, privileges, memberships, and invitations."""

from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, partial_unique
from app.core.mixins import SoftDelete, Timestamps
from app.core.utils import utcnow


class Role(Base, Timestamps, SoftDelete):
    """System role (restaurant_id=None) or restaurant-specific custom role."""

    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    restaurant_id: Mapped[int | None] = mapped_column(
        sa.Integer, sa.ForeignKey("restaurants.id"), nullable=True, index=True
    )
    code: Mapped[str | None] = mapped_column(sa.String(30), unique=True, nullable=True)
    name: Mapped[str] = mapped_column(sa.String(60), nullable=False)
    description: Mapped[str | None] = mapped_column(sa.String(200), nullable=True)
    all_privileges: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=False, server_default=sa.false())
    kitchen_only: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=False, server_default=sa.false())

    __table_args__ = (partial_unique("uq_roles_restaurant_name", "restaurant_id", "name", where="deleted_at IS NULL"),)


class Privilege(Base):
    """Closed catalog of permission codes checked by the API."""

    __tablename__ = "privileges"

    id: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    code: Mapped[str] = mapped_column(sa.String(50), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(sa.String(80), nullable=False)
    description: Mapped[str | None] = mapped_column(sa.String(200), nullable=True)
    category: Mapped[str | None] = mapped_column(sa.String(30), nullable=True)


class PrivilegeRole(Base):
    """Many-to-many join between privileges and roles."""

    __tablename__ = "privilege_role"

    id: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    privilege_id: Mapped[int] = mapped_column(
        sa.Integer, sa.ForeignKey("privileges.id", ondelete="CASCADE"), nullable=False
    )
    role_id: Mapped[int] = mapped_column(sa.Integer, sa.ForeignKey("roles.id", ondelete="CASCADE"), nullable=False)

    __table_args__ = (sa.UniqueConstraint("privilege_id", "role_id", name="uq_privilege_role_pair"),)


class Membership(Base):
    """Active or ended staff membership linking a user, restaurant, and role."""

    __tablename__ = "users_restaurants_roles"

    id: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True)
    restaurant_id: Mapped[int] = mapped_column(sa.Integer, sa.ForeignKey("restaurants.id"), nullable=False, index=True)
    role_id: Mapped[int] = mapped_column(sa.Integer, sa.ForeignKey("roles.id"), nullable=False)
    assigned_by_user_id: Mapped[int | None] = mapped_column(
        sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    assigned_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        server_default=sa.func.current_timestamp(),
    )
    ended_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True), nullable=True)

    __table_args__ = (
        partial_unique(
            "uq_users_restaurants_roles_active",
            "user_id",
            "restaurant_id",
            where="ended_at IS NULL",
        ),
    )


class Invitation(Base):
    """Staff invitation to join a restaurant with a specific role."""

    __tablename__ = "invitations"

    id: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(sa.Integer, sa.ForeignKey("restaurants.id"), nullable=False, index=True)
    role_id: Mapped[int] = mapped_column(sa.Integer, sa.ForeignKey("roles.id"), nullable=False)
    email: Mapped[str] = mapped_column(sa.String(254), nullable=False)
    invited_by_user_id: Mapped[int | None] = mapped_column(
        sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    token_hash: Mapped[str] = mapped_column(sa.String(64), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(sa.String(12), nullable=False, default="pendiente", server_default="pendiente")
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        server_default=sa.func.current_timestamp(),
    )
    expires_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False)
    responded_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True), nullable=True)
    accepted_by_user_id: Mapped[int | None] = mapped_column(
        sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    __table_args__ = (partial_unique("uq_invitations_pending", "restaurant_id", "email", where="status = 'pendiente'"),)
