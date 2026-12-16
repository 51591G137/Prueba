"""Pydantic v2 schemas for tables and facilities."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.utils import MoneyOutput, OptionalStr, RequiredStr


def _parse_capacity(value: object) -> int:
    if isinstance(value, bool):
        raise ValueError("La capacidad debe ser un número entero.")
    try:
        parsed = int(str(value).strip())
    except ValueError as exc:
        raise ValueError("La capacidad debe ser un número entero.") from exc
    if not 1 <= parsed <= 50:
        raise ValueError("La capacidad debe estar entre 1 y 50.")
    return parsed


class FacilityCreate(BaseModel):
    """Facility (restaurant zone) creation payload."""

    model_config = ConfigDict(extra="ignore")

    name: RequiredStr = Field(max_length=80)
    location_type: OptionalStr = Field(default=None, max_length=40)
    description: OptionalStr = Field(default=None, max_length=200)


class FacilityUpdate(BaseModel):
    """Facility partial update payload."""

    model_config = ConfigDict(extra="ignore")

    name: RequiredStr | None = Field(default=None, max_length=80)
    location_type: OptionalStr = Field(default=None, max_length=40)
    description: OptionalStr = Field(default=None, max_length=200)


class FacilityResponse(BaseModel):
    """Facility JSON representation."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    restaurant_id: int
    name: str
    location_type: str | None
    description: str | None


class TableCreate(BaseModel):
    """Table creation payload."""

    model_config = ConfigDict(extra="ignore")

    name: RequiredStr = Field(max_length=40)
    capacity: int
    facility_id: int | None = Field(default=None, ge=1, le=2**31 - 1)

    @field_validator("capacity", mode="before")
    @classmethod
    def check_capacity(cls, value: object) -> int:
        return _parse_capacity(value)


class TableUpdate(BaseModel):
    """Table partial update payload."""

    model_config = ConfigDict(extra="ignore")

    name: RequiredStr | None = Field(default=None, max_length=40)
    capacity: int | None = None
    facility_id: int | None = Field(default=None, ge=1, le=2**31 - 1)

    @field_validator("capacity", mode="before")
    @classmethod
    def check_capacity(cls, value: object) -> int | None:
        if value is None:
            return None
        return _parse_capacity(value)


class PendingBillSummary(BaseModel):
    """Compact pending bill reference shown in table detail."""

    id: int
    total: MoneyOutput


class TableResponse(BaseModel):
    """Table summary representation."""

    id: int
    restaurant_id: int
    facility_id: int | None = None
    name: str
    capacity: int
    status: Literal["libre", "ocupada"]
    reserved: bool | None = None


class TableDetailResponse(TableResponse):
    """Table detail including pending bills and future reservation count."""

    pending_bills: list[PendingBillSummary]
    reservations: int
