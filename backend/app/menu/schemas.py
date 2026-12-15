"""Pydantic v2 schemas for menu items."""

from pydantic import BaseModel, ConfigDict, Field

from app.core.utils import MoneyInput, MoneyOutput, OptionalStr, RequiredStr


class ItemCreate(BaseModel):
    """Menu item creation payload."""

    model_config = ConfigDict(extra="ignore")

    name: RequiredStr = Field(max_length=120)
    description: OptionalStr = Field(default=None, max_length=300)
    price: MoneyInput
    active: bool = True


class ItemUpdate(BaseModel):
    """Menu item partial update payload."""

    model_config = ConfigDict(extra="ignore")

    name: RequiredStr | None = Field(default=None, max_length=120)
    description: OptionalStr = Field(default=None, max_length=300)
    price: MoneyInput | None = None
    active: bool | None = None


class ItemResponse(BaseModel):
    """Menu item JSON representation with exact Decimal string price."""

    id: int
    restaurant_id: int
    name: str
    description: str | None
    price: MoneyOutput
    active: bool
    archived: bool
