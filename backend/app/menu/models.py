"""Item, Category, ItemCategory, and MenuSchedule ORM models."""

from datetime import datetime, time
from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, partial_unique
from app.core.mixins import SoftDelete, Timestamps
from app.core.utils import utcnow


class Item(Base, Timestamps, SoftDelete):
    """Menu dish or beverage priced in exact Decimal."""

    __tablename__ = "items"

    id: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(sa.Integer, sa.ForeignKey("restaurants.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(sa.String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(sa.String(300), nullable=True)
    price: Mapped[Decimal] = mapped_column(sa.Numeric(10, 2, asdecimal=True), nullable=False)
    tax_rate: Mapped[Decimal] = mapped_column(
        sa.Numeric(5, 2, asdecimal=True),
        nullable=False,
        default=Decimal("10.00"),
        server_default=sa.text("10.00"),
    )
    necesita_cocina: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=True, server_default=sa.true())
    imagen_url: Mapped[str | None] = mapped_column(sa.String(500), nullable=True)
    active: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=True, server_default=sa.true())

    __table_args__ = (partial_unique("uq_items_restaurant_name", "restaurant_id", "name", where="deleted_at IS NULL"),)


class Category(Base, Timestamps, SoftDelete):
    """Menu category."""

    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(sa.Integer, sa.ForeignKey("restaurants.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(sa.String(80), nullable=False)
    position: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0, server_default=sa.text("0"))
    active: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=True, server_default=sa.true())
    visible_menu: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=True, server_default=sa.true())

    __table_args__ = (
        partial_unique("uq_categories_restaurant_name", "restaurant_id", "name", where="deleted_at IS NULL"),
    )


class ItemCategory(Base):
    """Many-to-many join between categories and items."""

    __tablename__ = "item_categories"

    id: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    category_id: Mapped[int] = mapped_column(
        sa.Integer, sa.ForeignKey("categories.id", ondelete="CASCADE"), nullable=False
    )
    item_id: Mapped[int] = mapped_column(sa.Integer, sa.ForeignKey("items.id", ondelete="CASCADE"), nullable=False)
    position: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0, server_default=sa.text("0"))
    visible_menu: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=True, server_default=sa.true())

    __table_args__ = (sa.UniqueConstraint("category_id", "item_id", name="uq_item_categories_pair"),)


ALL_DAYS = 127


class MenuSchedule(Base):
    """Visibility schedule window for a menu category (days bitmask and local time window)."""

    __tablename__ = "menu_schedules"

    id: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    category_id: Mapped[int] = mapped_column(sa.Integer, sa.ForeignKey("categories.id"), nullable=False, index=True)
    days: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=ALL_DAYS, server_default=sa.text("127"))
    starts_at: Mapped[time | None] = mapped_column(sa.Time, nullable=True)
    ends_at: Mapped[time | None] = mapped_column(sa.Time, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        server_default=sa.func.current_timestamp(),
    )

    __table_args__ = (
        sa.CheckConstraint("days BETWEEN 1 AND 127", name="days_valid"),
        sa.CheckConstraint("starts_at IS NULL OR ends_at IS NULL OR starts_at < ends_at", name="window_valid"),
    )
