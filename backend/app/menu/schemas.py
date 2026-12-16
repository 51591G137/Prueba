"""Pydantic v2 schemas for menu items and categories."""

from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.core.utils import (
    MoneyInput,
    MoneyOutput,
    OptionalHttpUrl,
    OptionalStr,
    RequiredStr,
    TaxRateInput,
    TaxRateOutput,
)


class CategoryCreate(BaseModel):
    """Menu category creation payload."""

    model_config = ConfigDict(extra="ignore")

    name: RequiredStr = Field(max_length=80)
    position: int = Field(default=0, ge=0, le=10_000)
    active: bool = True
    visible_menu: bool = True


class CategoryUpdate(BaseModel):
    """Menu category partial update payload."""

    model_config = ConfigDict(extra="ignore")

    name: RequiredStr | None = Field(default=None, max_length=80)
    position: int | None = Field(default=None, ge=0, le=10_000)
    active: bool | None = None
    visible_menu: bool | None = None


class CategoryResponse(BaseModel):
    """Menu category JSON representation."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    restaurant_id: int
    name: str
    position: int
    active: bool
    visible_menu: bool


class ItemCreate(BaseModel):
    """Menu item creation payload."""

    model_config = ConfigDict(extra="ignore")

    name: RequiredStr = Field(max_length=120)
    description: OptionalStr = Field(default=None, max_length=300)
    price: MoneyInput
    tax_rate: TaxRateInput = Decimal("10.00")
    necesita_cocina: bool = True
    imagen_url: OptionalHttpUrl = None
    active: bool = True
    category_ids: list[int] = Field(default_factory=list)


class ItemUpdate(BaseModel):
    """Menu item partial update payload."""

    model_config = ConfigDict(extra="ignore")

    name: RequiredStr | None = Field(default=None, max_length=120)
    description: OptionalStr = Field(default=None, max_length=300)
    price: MoneyInput | None = None
    tax_rate: TaxRateInput | None = None
    necesita_cocina: bool | None = None
    imagen_url: OptionalHttpUrl = None
    active: bool | None = None
    category_ids: list[int] | None = None


class ItemResponse(BaseModel):
    """Menu item JSON representation with exact Decimal string price and tax_rate."""

    id: int
    restaurant_id: int
    name: str
    description: str | None
    price: MoneyOutput
    tax_rate: TaxRateOutput
    necesita_cocina: bool
    imagen_url: str | None
    active: bool
    archived: bool
    category_ids: list[int] = Field(default_factory=list)
