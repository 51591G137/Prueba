"""Customer ORM model."""

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, partial_unique
from app.core.mixins import SoftDelete, Timestamps


class Customer(Base, Timestamps, SoftDelete):
    """Diner profile optionally linked to a user account."""

    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(sa.String(80), nullable=False)

    __table_args__ = (partial_unique("uq_customers_user_active", "user_id", where="deleted_at IS NULL"),)
