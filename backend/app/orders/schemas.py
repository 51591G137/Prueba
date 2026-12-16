"""Pydantic v2 schemas for orders, order items, bar orders, and kitchen queue."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.utils import MoneyOutput, OptionalStr, TaxRateOutput

LineStatusLiteral = Literal["pedido", "en_preparacion", "listo_para_servir", "servido", "cancelado"]
OrderStatusLiteral = Literal["pedido", "en_preparacion", "listo_para_servir", "servido", "cancelada"]


class OrderEntryInput(BaseModel):
    """Dish entry when creating or adding lines to an order."""

    model_config = ConfigDict(extra="ignore")

    item_id: int = Field(ge=1, le=2**31 - 1)
    quantity: int = Field(ge=1, le=99)
    notes: OptionalStr = Field(default=None, max_length=300)


class OrderCreate(BaseModel):
    """Order creation payload (acting user is derived from auth token, not body)."""

    model_config = ConfigDict(extra="ignore")

    items: list[OrderEntryInput] = Field(min_length=1, max_length=50)
    requests: OptionalStr = Field(default=None, max_length=300)


class OrderLineChangeInput(BaseModel):
    """Single line modification inside PATCH /api/orders/{id}."""

    model_config = ConfigDict(extra="ignore")

    id: int = Field(ge=1, le=2**31 - 1)
    quantity: int | None = Field(default=None, ge=0, le=99)
    status: LineStatusLiteral | None = None
    notes: OptionalStr = Field(default=None, max_length=300)


class OrderUpdate(BaseModel):
    """Atomic order update payload."""

    model_config = ConfigDict(extra="ignore")

    requests: OptionalStr = Field(default=None, max_length=300)
    lines: list[OrderLineChangeInput] = Field(default_factory=list)
    add: list[OrderEntryInput] = Field(default_factory=list, max_length=50)


class OrderLineUpdate(BaseModel):
    """Quick single-line update payload."""

    model_config = ConfigDict(extra="ignore")

    quantity: int | None = Field(default=None, ge=0, le=99)
    status: LineStatusLiteral | None = None
    notes: OptionalStr = Field(default=None, max_length=300)


class OrderLineResponse(BaseModel):
    """Order line JSON representation."""

    id: int
    item_id: int | None
    name: str
    unit_price: MoneyOutput
    tax_rate: TaxRateOutput
    quantity: int
    status: LineStatusLiteral
    notes: str | None
    needs_kitchen: bool = True
    billed_quantity: int
    paid_quantity: int
    unbilled_quantity: int
    subtotal: MoneyOutput


class OrderResponse(BaseModel):
    """Order JSON representation with derived status and exact Decimal total."""

    id: int
    restaurant_id: int
    table_id: int | None
    user_id: int | None
    customer_id: int | None
    created_at: str | None
    requests: str | None
    status: OrderStatusLiteral
    lines: list[OrderLineResponse]
    total: MoneyOutput


class KitchenItemResponse(BaseModel):
    """Kitchen or bar station queue item (P1.4)."""

    line_id: int
    order_id: int
    table_id: int | None
    table_name: str
    item_id: int | None
    item_name: str
    quantity: int
    status: LineStatusLiteral
    notes: str | None
    order_requests: str | None
    necesita_cocina: bool
    created_at: str | None
    status_updated_at: str | None
