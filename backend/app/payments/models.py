"""PaymentMethod ORM model."""

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, partial_unique
from app.core.mixins import SoftDelete, Timestamps


class PaymentMethod(Base, Timestamps, SoftDelete):
    """Payment method configured for a restaurant (cash, card, Bizum, etc.)."""

    __tablename__ = "payment_methods"

    id: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(sa.Integer, sa.ForeignKey("restaurants.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(sa.String(60), nullable=False)

    __table_args__ = (partial_unique("uq_payment_methods_name", "restaurant_id", "name", where="deleted_at IS NULL"),)
