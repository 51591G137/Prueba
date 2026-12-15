"""Row-level locking for concurrent financial and inventory operations."""

from sqlalchemy.orm import Session


def lock_row[T](db: Session, obj: T) -> T:
    """Acquire a row-level FOR UPDATE lock (PostgreSQL) and reload the object."""
    db.refresh(obj, with_for_update=True)
    return obj
