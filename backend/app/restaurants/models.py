"""Restaurant ORM model."""

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import JSON_PORTABLE, Base
from app.core.mixins import SoftDelete, Timestamps


class Restaurant(Base, Timestamps, SoftDelete):
    """Tenant restaurant entity with IANA timezone."""

    __tablename__ = "restaurants"

    id: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    name: Mapped[str] = mapped_column(sa.String(120), nullable=False)
    phone: Mapped[str | None] = mapped_column(sa.String(30), nullable=True)
    address: Mapped[str | None] = mapped_column(sa.String(200), nullable=True)
    longitude: Mapped[float | None] = mapped_column(sa.Float, nullable=True)
    latitude: Mapped[float | None] = mapped_column(sa.Float, nullable=True)
    logotipo_url: Mapped[str | None] = mapped_column(sa.String(500), nullable=True)
    timezone: Mapped[str] = mapped_column(
        sa.String(64), nullable=False, default="Europe/Madrid", server_default="Europe/Madrid"
    )
    jsonb_data: Mapped[dict[str, object] | None] = mapped_column(JSON_PORTABLE, nullable=True)
