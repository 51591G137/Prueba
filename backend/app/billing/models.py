"""Bill and BillItem ORM models."""

from datetime import datetime
from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.utils import utcnow


class Bill(Base):
    """Item-by-item bill; status is derived from close_datetime and voided_at."""

    __tablename__ = "bills"

    id: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(sa.Integer, sa.ForeignKey("restaurants.id"), nullable=False, index=True)
    table_id: Mapped[int | None] = mapped_column(
        sa.Integer, sa.ForeignKey("tables.id", ondelete="SET NULL"), nullable=True, index=True
    )
    table_name: Mapped[str] = mapped_column(sa.String(40), nullable=False)
    user_id: Mapped[int | None] = mapped_column(
        sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    customer_id: Mapped[int | None] = mapped_column(
        sa.Integer, sa.ForeignKey("customers.id", ondelete="SET NULL"), nullable=True
    )
    payment_method_id: Mapped[int | None] = mapped_column(
        sa.Integer, sa.ForeignKey("payment_methods.id", ondelete="SET NULL"), nullable=True
    )
    open_datetime: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        server_default=sa.func.current_timestamp(),
    )
    close_datetime: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True), nullable=True)
    voided_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True), nullable=True)
    voided_by_user_id: Mapped[int | None] = mapped_column(
        sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    total: Mapped[Decimal] = mapped_column(sa.Numeric(10, 2, asdecimal=True), nullable=False)


class BillItem(Base):
    """Bill line item with snapshot of item_name and exact Decimal unit_price."""

    __tablename__ = "bill_items"

    id: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    bill_id: Mapped[int] = mapped_column(sa.Integer, sa.ForeignKey("bills.id"), nullable=False, index=True)
    order_item_id: Mapped[int | None] = mapped_column(
        sa.Integer, sa.ForeignKey("orders_item.id", ondelete="SET NULL"), nullable=True, index=True
    )
    item_name: Mapped[str] = mapped_column(sa.String(120), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(sa.Numeric(10, 2, asdecimal=True), nullable=False)
    tax_rate: Mapped[Decimal] = mapped_column(
        sa.Numeric(5, 2, asdecimal=True),
        nullable=False,
        default=Decimal("10.00"),
        server_default=sa.text("10.00"),
    )
    quantity: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        server_default=sa.func.current_timestamp(),
    )
