"""Reservation ORM model."""

from datetime import date, datetime, time

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, partial_unique
from app.core.utils import utcnow


class Reservation(Base):
    """Table reservation in restaurant wall-clock date/time."""

    __tablename__ = "reservations"

    id: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    table_id: Mapped[int] = mapped_column(sa.Integer, sa.ForeignKey("tables.id"), nullable=False, index=True)
    customer_id: Mapped[int] = mapped_column(sa.Integer, sa.ForeignKey("customers.id"), nullable=False, index=True)
    date: Mapped[date] = mapped_column(sa.Date, nullable=False)
    time: Mapped[time] = mapped_column(sa.Time, nullable=False)
    duration_minutes: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=90, server_default=sa.text("90"))
    guests: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    status: Mapped[str] = mapped_column(
        sa.String(12), nullable=False, default="confirmada", server_default="confirmada"
    )
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        server_default=sa.func.current_timestamp(),
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True), nullable=True)

    __table_args__ = (
        partial_unique(
            "uq_reservations_slot",
            "table_id",
            "date",
            "time",
            where="status = 'confirmada'",
        ),
    )
