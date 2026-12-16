"""Pydantic v2 schemas for table reservations."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ReservationCreate(BaseModel):
    """Reservation creation payload."""

    model_config = ConfigDict(extra="ignore")

    customer_id: int = Field(ge=1, le=2**31 - 1)
    table_id: int = Field(ge=1, le=2**31 - 1)
    date: str
    time: str
    duration_minutes: int = Field(default=90, ge=30, le=480)
    guests: int | None = Field(default=None, ge=1, le=50)


class ReservationUpdate(BaseModel):
    """Reservation rescheduling payload."""

    model_config = ConfigDict(extra="ignore")

    table_id: int | None = Field(default=None, ge=1, le=2**31 - 1)
    date: str | None = None
    time: str | None = None
    duration_minutes: int | None = Field(default=None, ge=30, le=480)
    guests: int | None = Field(default=None, ge=1, le=50)


class ReservationResponse(BaseModel):
    """Reservation JSON representation."""

    id: int
    date: str
    time: str
    duration_minutes: int
    guests: int | None = None
    status: Literal["confirmada", "cancelada"]
    table_id: int
    table: str
    capacity: int
    restaurant_id: int
    restaurant: str
    customer_id: int
    customer: str
    manage_token: str | None = None
