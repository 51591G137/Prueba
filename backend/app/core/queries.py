"""Common active-record query helpers."""

from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import NotFoundError


def get_active[T](db: Session, model: type[T], ident: int, message: str = "No encontrado.") -> T:
    """Return an active (non-soft-deleted) row by primary key or raise NotFoundError."""
    obj: Any = db.get(model, ident)
    if obj is None or getattr(obj, "deleted_at", None) is not None:
        raise NotFoundError(message)
    return obj  # type: ignore[no-any-return]
