"""Business rules for payment methods."""

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.core.errors import ConflictError
from app.core.queries import get_active
from app.core.utils import utcnow
from app.payments.models import PaymentMethod
from app.payments.schemas import PaymentMethodCreate
from app.restaurants.models import Restaurant


def list_methods(db: Session, restaurant_id: int) -> list[PaymentMethod]:
    """List active payment methods for a restaurant."""
    return list(
        db.scalars(
            sa.select(PaymentMethod)
            .where(
                PaymentMethod.restaurant_id == restaurant_id,
                PaymentMethod.deleted_at.is_(None),
            )
            .order_by(PaymentMethod.id)
        )
    )


def create_method(db: Session, restaurant: Restaurant, payload: PaymentMethodCreate) -> PaymentMethod:
    """Create a payment method ensuring case-insensitive uniqueness among active methods."""
    if any(m.name.casefold() == payload.name.casefold() for m in list_methods(db, restaurant.id)):
        raise ConflictError("Ya existe un método de pago con ese nombre.")
    method = PaymentMethod(restaurant_id=restaurant.id, name=payload.name)
    db.add(method)
    db.commit()
    return method


def get_method(db: Session, method_id: int) -> PaymentMethod:
    """Fetch an active payment method from an active restaurant."""
    method = get_active(db, PaymentMethod, method_id)
    get_active(db, Restaurant, method.restaurant_id)
    return method


def archive_method(db: Session, method: PaymentMethod) -> None:
    """Soft-delete a payment method."""
    method.deleted_at = utcnow()
    db.commit()
