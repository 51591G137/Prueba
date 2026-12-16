"""Shared UTC date helpers, exact Decimal money utilities, and Pydantic v2 field types."""

from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Annotated
from urllib.parse import urlparse

from pydantic import BeforeValidator, PlainSerializer, WithJsonSchema

CENT = Decimal("0.01")
MAX_PRICE = Decimal("10000.00")
MAX_TAX_RATE = Decimal("100.00")


def utcnow() -> datetime:
    """Return the current timezone-aware UTC datetime."""
    return datetime.now(UTC)


def iso_utc(moment: datetime | None) -> str | None:
    """Format a datetime as ISO 8601 UTC ending in 'Z'."""
    if moment is None:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC).isoformat().replace("+00:00", "Z")


def money(value: Decimal | int | str) -> Decimal:
    """Quantize a numeric value to 2 decimal places using ROUND_HALF_UP."""
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def line_total(unit_price: Decimal | int | str, quantity: int) -> Decimal:
    """Compute exact line subtotal as Decimal."""
    return money(money(unit_price) * quantity)


def _reject_control_chars(text: str) -> None:
    if "\x00" in text or any(ord(ch) < 32 and ch not in ("\t", "\n", "\r") for ch in text):
        raise ValueError("El texto contiene caracteres no permitidos.")


def _parse_money_input(value: object) -> Decimal:
    """Parse monetary inputs (supports Spanish comma) into a bounded 2-decimal Decimal."""
    if isinstance(value, bool) or value is None:
        raise ValueError("El precio debe ser un número, por ejemplo 12.50.")
    raw = str(value).replace(",", ".").strip()
    try:
        parsed = Decimal(raw)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("El precio debe ser un número, por ejemplo 12.50.") from exc
    if not parsed.is_finite() or parsed < Decimal("0.00") or parsed > MAX_PRICE:
        raise ValueError("El precio debe estar entre 0 y 10000.")
    return parsed.quantize(CENT, rounding=ROUND_HALF_UP)


def _parse_tax_rate_input(value: object) -> Decimal:
    """Parse tax percentage (0.00..100.00) into a 2-decimal Decimal."""
    if isinstance(value, bool) or value is None:
        raise ValueError("El tipo de IVA debe ser un número, por ejemplo 10.00.")
    raw = str(value).replace(",", ".").strip()
    try:
        parsed = Decimal(raw)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("El tipo de IVA debe ser un número, por ejemplo 10.00.") from exc
    if not parsed.is_finite() or parsed < Decimal("0.00") or parsed > MAX_TAX_RATE:
        raise ValueError("El tipo de IVA debe estar entre 0 y 100.")
    return parsed.quantize(CENT, rounding=ROUND_HALF_UP)


def _normalize_email(value: object) -> str:
    """Normalize and validate an email address (lowercase, <=254 chars)."""
    if not isinstance(value, str):
        raise ValueError("El email es obligatorio.")
    _reject_control_chars(value)
    cleaned = value.strip().lower()
    if not cleaned:
        raise ValueError("El email es obligatorio.")
    if len(cleaned) > 254 or " " in cleaned or cleaned.count("@") != 1:
        raise ValueError("El email no es válido.")
    local, domain = cleaned.split("@", 1)
    if not local or not domain:
        raise ValueError("El email no es válido.")
    return cleaned


def _strip_required_str(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("El campo es obligatorio.")
    _reject_control_chars(value)
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("El campo es obligatorio.")
    return cleaned


def _strip_optional_str(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        return None
    _reject_control_chars(value)
    cleaned = value.strip()
    return cleaned or None


def _validate_optional_http_url(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("La URL no es válida.")
    _reject_control_chars(value)
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > 500:
        raise ValueError("La URL no puede superar 500 caracteres.")
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("La URL debe usar http:// o https://.")
    return cleaned


MoneyInput = Annotated[
    Decimal,
    BeforeValidator(_parse_money_input),
    WithJsonSchema({"type": "string", "format": "decimal", "examples": ["12.50"]}),
]

MoneyOutput = Annotated[
    Decimal,
    PlainSerializer(lambda v: f"{money(v):.2f}", return_type=str, when_used="json"),
    WithJsonSchema({"type": "string", "format": "decimal", "examples": ["12.50"]}),
]

TaxRateInput = Annotated[
    Decimal,
    BeforeValidator(_parse_tax_rate_input),
    WithJsonSchema({"type": "string", "format": "decimal", "examples": ["10.00"]}),
]

TaxRateOutput = Annotated[
    Decimal,
    PlainSerializer(lambda v: f"{money(v):.2f}", return_type=str, when_used="json"),
    WithJsonSchema({"type": "string", "format": "decimal", "examples": ["10.00"]}),
]

NormalizedEmail = Annotated[str, BeforeValidator(_normalize_email)]
RequiredStr = Annotated[str, BeforeValidator(_strip_required_str)]
OptionalStr = Annotated[str | None, BeforeValidator(_strip_optional_str)]
OptionalHttpUrl = Annotated[str | None, BeforeValidator(_validate_optional_http_url)]
