"""Order and OrderItem ORM models."""

from datetime import datetime
from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.utils import utcnow

LINE_STATUSES = ("pedido", "en_preparacion", "listo_para_servir", "servido", "cancelado")
CANCELLED = "cancelado"


class Order(Base):
    """Table order whose effective status is derived from its live OrderItem lines."""

    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(sa.Integer, sa.ForeignKey("restaurants.id"), nullable=False, index=True)
    table_id: Mapped[int | None] = mapped_column(
        sa.Integer, sa.ForeignKey("tables.id", ondelete="SET NULL"), nullable=True, index=True
    )
    user_id: Mapped[int | None] = mapped_column(
        sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    customer_id: Mapped[int | None] = mapped_column(
        sa.Integer, sa.ForeignKey("customers.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        server_default=sa.func.current_timestamp(),
    )
    requests: Mapped[str | None] = mapped_column(sa.String(300), nullable=True)

    lines: Mapped[list["OrderItem"]] = relationship(
        "OrderItem",
        order_by="OrderItem.id",
        lazy="selectin",
    )


class OrderItem(Base):
    """Order line item with snapshot of item_name and exact Decimal unit_price."""

    __tablename__ = "orders_item"

    id: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(sa.Integer, sa.ForeignKey("orders.id"), nullable=False, index=True)
    item_id: Mapped[int | None] = mapped_column(
        sa.Integer, sa.ForeignKey("items.id", ondelete="SET NULL"), nullable=True, index=True
    )
    user_id: Mapped[int | None] = mapped_column(
        sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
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
    status: Mapped[str] = mapped_column(sa.String(20), nullable=False, default="pedido", server_default="pedido")
    status_updated_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        server_default=sa.func.current_timestamp(),
    )
    notes: Mapped[str | None] = mapped_column(sa.String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        server_default=sa.func.current_timestamp(),
    )
