"""Pydantic v2 schemas for customers."""

from pydantic import BaseModel, ConfigDict, Field

from app.core.utils import RequiredStr


class CustomerCreate(BaseModel):
    """Customer profile creation payload."""

    model_config = ConfigDict(extra="ignore")

    name: RequiredStr = Field(max_length=80)


class CustomerResponse(BaseModel):
    """Customer JSON representation."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class CustomerCreatedResponse(CustomerResponse):
    """Guest customer creation response including signed self-service manage_token."""

    manage_token: str
