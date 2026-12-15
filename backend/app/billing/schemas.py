"""Pydantic v2 schemas for billing."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.utils import MoneyOutput


class BillItemSelectionInput(BaseModel):
    """Selection of an order line and quantity to include in a bill."""

    model_config = ConfigDict(extra="ignore")

    order_item_id: int = Field(ge=1, le=2**31 - 1)
    quantity: int = Field(ge=1, le=99)


class BillIssueRequest(BaseModel):
    """Bill issuance payload (acting user derived from auth token)."""

    model_config = ConfigDict(extra="ignore")

    items: list[BillItemSelectionInput] | None = None


class BillPayRequest(BaseModel):
    """Bill payment payload."""

    model_config = ConfigDict(extra="ignore")

    payment_method_id: int = Field(ge=1, le=2**31 - 1)


class BillVoidRequest(BaseModel):
    """Optional void payload (acting user derived from auth token)."""

    model_config = ConfigDict(extra="ignore")


class BillLineResponse(BaseModel):
    """Merged bill line item."""

    name: str
    unit_price: MoneyOutput
    quantity: int
    subtotal: MoneyOutput


class BillResponse(BaseModel):
    """Bill JSON representation with exact Decimal total."""

    id: int
    restaurant_id: int
    table_id: int | None
    table: str
    user_id: int | None
    status: Literal["pendiente", "pagada", "anulada"]
    open_datetime: str | None
    close_datetime: str | None
    voided_at: str | None
    total: MoneyOutput
    payment_method_id: int | None
    payment_method: str | None
    lines: list[BillLineResponse] | None = None
