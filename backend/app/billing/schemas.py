"""Pydantic v2 schemas for billing, bar bills, tax breakdown, and printable receipts."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.utils import MoneyOutput, OptionalStr, TaxRateOutput


class BillItemSelectionInput(BaseModel):
    """Selection of an order line and quantity to include in a bill."""

    model_config = ConfigDict(extra="ignore")

    order_item_id: int = Field(ge=1, le=2**31 - 1)
    quantity: int = Field(ge=1, le=99)


class BillIssueRequest(BaseModel):
    """Bill issuance payload (acting user derived from auth token)."""

    model_config = ConfigDict(extra="ignore")

    items: list[BillItemSelectionInput] | None = None


class BarBillIssueRequest(BaseModel):
    """Bar/counter bill issuance payload (P1.1)."""

    model_config = ConfigDict(extra="ignore")

    items: list[BillItemSelectionInput] | None = None
    order_id: int | None = Field(default=None, ge=1, le=2**31 - 1)
    table_name: OptionalStr = Field(default=None, max_length=40)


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
    tax_rate: TaxRateOutput
    quantity: int
    subtotal: MoneyOutput


class TaxBreakdownLine(BaseModel):
    """IVA/IGIC tax breakdown grouped by rate (P1.3)."""

    tax_rate: TaxRateOutput
    tax_base: MoneyOutput
    tax_amount: MoneyOutput
    gross_total: MoneyOutput


class BillResponse(BaseModel):
    """Bill JSON representation with exact Decimal total and tax breakdown."""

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
    tax_breakdown: list[TaxBreakdownLine] | None = None


class ReceiptRestaurantHeader(BaseModel):
    """Restaurant header block for printable receipts (P1.5)."""

    id: int
    name: str
    address: str | None
    phone: str | None
    timezone: str


class BillReceiptResponse(BaseModel):
    """Structured printable receipt payload (P1.5)."""

    restaurant: ReceiptRestaurantHeader
    bill_id: int
    status: Literal["pendiente", "pagada", "anulada"]
    table: str
    issued_by_username: str | None
    open_datetime: str | None
    close_datetime: str | None
    voided_at: str | None
    payment_method: str | None
    lines: list[BillLineResponse]
    tax_breakdown: list[TaxBreakdownLine]
    total: MoneyOutput
    fiscal_qr_placeholder: str | None = None
