"""Pydantic v2 schemas for restaurants."""

from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.utils import OptionalStr, RequiredStr

DEFAULT_TIMEZONE = "Europe/Madrid"


def _validate_iana_timezone(value: object) -> str:
    cleaned = value.strip() if isinstance(value, str) else ""
    if not cleaned:
        return DEFAULT_TIMEZONE
    try:
        ZoneInfo(cleaned)
    except Exception as exc:
        raise ValueError("La zona horaria no es válida. Usa un nombre como Europe/Madrid o Atlantic/Canary.") from exc
    return cleaned


class RestaurantCreate(BaseModel):
    """Restaurant creation payload."""

    model_config = ConfigDict(extra="ignore")

    name: RequiredStr = Field(max_length=120)
    address: OptionalStr = Field(default=None, max_length=200)
    phone: OptionalStr = Field(default=None, max_length=30)
    timezone: str = Field(default=DEFAULT_TIMEZONE, max_length=64)

    @field_validator("timezone", mode="before")
    @classmethod
    def check_timezone(cls, value: object) -> str:
        return _validate_iana_timezone(value)


class RestaurantUpdate(BaseModel):
    """Partial restaurant update payload."""

    model_config = ConfigDict(extra="ignore")

    name: RequiredStr | None = Field(default=None, max_length=120)
    address: OptionalStr = Field(default=None, max_length=200)
    phone: OptionalStr = Field(default=None, max_length=30)
    timezone: str | None = Field(default=None, max_length=64)

    @field_validator("timezone", mode="before")
    @classmethod
    def check_timezone(cls, value: object) -> str | None:
        if value is None:
            return None
        return _validate_iana_timezone(value)


class RestaurantResponse(BaseModel):
    """Restaurant JSON representation."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    address: str | None
    phone: str | None
    timezone: str
