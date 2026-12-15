"""Facility and RestaurantTable ORM models."""

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import JSON_PORTABLE, Base
from app.core.mixins import SoftDelete, Timestamps


class Facility(Base, Timestamps, SoftDelete):
    """Restaurant zone (terrace, dining room, etc.)."""

    __tablename__ = "facilities"

    id: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(sa.Integer, sa.ForeignKey("restaurants.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(sa.String(80), nullable=False)
    location_type: Mapped[str | None] = mapped_column(sa.String(40), nullable=True)
    description: Mapped[str | None] = mapped_column(sa.String(200), nullable=True)


class RestaurantTable(Base, Timestamps, SoftDelete):
    """Physical table inside a restaurant."""

    __tablename__ = "tables"

    id: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(sa.Integer, sa.ForeignKey("restaurants.id"), nullable=False, index=True)
    facility_id: Mapped[int | None] = mapped_column(
        sa.Integer, sa.ForeignKey("facilities.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(sa.String(40), nullable=False)
    capacity: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    additional_details_jsonb: Mapped[dict[str, object] | None] = mapped_column(JSON_PORTABLE, nullable=True)
