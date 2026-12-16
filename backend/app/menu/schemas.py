"""Pydantic v2 schemas for menu items, categories, visibility schedules, and diner sections."""

from datetime import datetime
from decimal import Decimal
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.utils import (
    MoneyInput,
    MoneyOutput,
    OptionalHttpUrl,
    OptionalStr,
    RequiredStr,
    TaxRateInput,
    TaxRateOutput,
)

MAX_SCHEDULES = 20


def _parse_hhmm(value: object) -> str | None:
    if value is None:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    try:
        parsed = datetime.strptime(raw, "%H:%M").time()
    except ValueError as exc:
        raise ValueError("La hora no es válida. Usa el formato HH:MM.") from exc
    return parsed.strftime("%H:%M")


class MenuScheduleInput(BaseModel):
    """Single weekday/time visibility window for a menu category."""

    model_config = ConfigDict(extra="ignore")

    days: list[int]
    starts_at: str | None = None
    ends_at: str | None = None

    @field_validator("days", mode="before")
    @classmethod
    def check_days(cls, value: object) -> list[int]:
        if not isinstance(value, list) or not value:
            raise ValueError("Elige al menos un día de la semana.")
        cleaned: list[int] = []
        for day in value:
            if isinstance(day, bool) or not isinstance(day, int) or day not in range(7):
                raise ValueError("Los días van del 0 (lunes) al 6 (domingo).")
            if day not in cleaned:
                cleaned.append(day)
        return sorted(cleaned)

    @field_validator("starts_at", "ends_at", mode="before")
    @classmethod
    def check_time(cls, value: object) -> str | None:
        return _parse_hhmm(value)

    @model_validator(mode="after")
    def check_window(self) -> Self:
        if self.starts_at is not None and self.ends_at is not None and self.starts_at >= self.ends_at:
            raise ValueError("La hora de inicio debe ser anterior a la de fin.")
        return self


class MenuScheduleResponse(BaseModel):
    """Visibility schedule window returned on categories."""

    id: int
    days: list[int]
    starts_at: str | None
    ends_at: str | None


class CategorySchedulesPut(BaseModel):
    """Payload to replace all visibility schedules of a category."""

    model_config = ConfigDict(extra="ignore")

    schedules: list[MenuScheduleInput] = Field(max_length=MAX_SCHEDULES)


class CategoryCreate(BaseModel):
    """Menu category creation payload."""

    model_config = ConfigDict(extra="ignore")

    name: RequiredStr = Field(max_length=80)
    position: int = Field(default=0, ge=0, le=9999)
    active: bool = True
    visible_menu: bool = True
    schedules: list[MenuScheduleInput] | None = Field(default=None, max_length=MAX_SCHEDULES)


class CategoryUpdate(BaseModel):
    """Menu category partial update payload."""

    model_config = ConfigDict(extra="ignore")

    name: RequiredStr | None = Field(default=None, max_length=80)
    position: int | None = Field(default=None, ge=0, le=9999)
    active: bool | None = None
    visible_menu: bool | None = None


class CategoryResponse(BaseModel):
    """Menu category JSON representation."""

    id: int
    restaurant_id: int
    name: str
    position: int
    active: bool
    visible_menu: bool
    archived: bool = False
    item_ids: list[int] = Field(default_factory=list)
    schedules: list[MenuScheduleResponse] = Field(default_factory=list)
    visible_now: bool = True


class ItemCategorySpec(BaseModel):
    """Detailed item-to-category link specification."""

    model_config = ConfigDict(extra="ignore")

    category_id: int = Field(ge=1, le=2**31 - 1)
    position: int | None = Field(default=None, ge=0, le=9999)
    visible_menu: bool | None = None


class ItemCategoriesPut(BaseModel):
    """Payload to replace a dish's category assignments."""

    model_config = ConfigDict(extra="ignore")

    categories: list[int | ItemCategorySpec]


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
    available: bool
    archived: bool
    category_ids: list[int] = Field(default_factory=list)


class MenuSectionItemResponse(BaseModel):
    """Public diner menu item inside a section."""

    id: int
    name: str
    description: str | None
    price: MoneyOutput
    tax_rate: TaxRateOutput
    imagen_url: str | None
    available: bool


class MenuSectionResponse(BaseModel):
    """Public diner menu section (category or uncategorized 'Otros')."""

    id: int | None
    name: str | None
    available: bool
    items: list[MenuSectionItemResponse]


class MenuSectionsResponse(BaseModel):
    """Time-aware public diner menu grouped by sections."""

    sections: list[MenuSectionResponse]
    timezone: str
