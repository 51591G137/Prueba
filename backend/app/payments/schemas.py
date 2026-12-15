"""Pydantic v2 schemas for payment methods."""

from pydantic import BaseModel, ConfigDict, Field

from app.core.utils import RequiredStr


class PaymentMethodCreate(BaseModel):
    """Payment method creation payload."""

    model_config = ConfigDict(extra="ignore")

    name: RequiredStr = Field(max_length=60)


class PaymentMethodResponse(BaseModel):
    """Payment method JSON representation."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    restaurant_id: int
    name: str
