"""Business rules for restaurants."""

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.access.models import Membership
from app.access.service import add_member
from app.billing.service import open_lines_query
from app.core.errors import ConflictError
from app.core.utils import utcnow
from app.orders.models import Order, OrderItem
from app.reservations.service import cancel_future_for_restaurant
from app.restaurants.models import Restaurant
from app.restaurants.schemas import RestaurantCreate, RestaurantUpdate
from app.users.models import User


def list_restaurants(db: Session) -> list[Restaurant]:
    """Return all active restaurants ordered by ID."""
    return list(db.scalars(sa.select(Restaurant).where(Restaurant.deleted_at.is_(None)).order_by(Restaurant.id)))


def user_restaurants(db: Session, user_id: int) -> list[Restaurant]:
    """Return active restaurants where user_id holds an active membership."""
    return list(
        db.scalars(
            sa.select(Restaurant)
            .join(Membership, Membership.restaurant_id == Restaurant.id)
            .where(
                Membership.user_id == user_id,
                Membership.ended_at.is_(None),
                Restaurant.deleted_at.is_(None),
            )
            .order_by(Restaurant.id)
        )
    )


def create_restaurant(db: Session, user: User, payload: RestaurantCreate) -> Restaurant:
    """Create a restaurant and assign the creator as active owner atomically."""
    restaurant = Restaurant(
        name=payload.name,
        address=payload.address,
        phone=payload.phone,
        timezone=payload.timezone,
    )
    db.add(restaurant)
    db.flush()
    add_member(db, user, restaurant, "owner")
    db.commit()
    return restaurant


def update_restaurant(db: Session, restaurant: Restaurant, payload: RestaurantUpdate) -> Restaurant:
    """Update restaurant attributes provided in the payload."""
    fields = payload.model_fields_set
    if "name" in fields and payload.name is not None:
        restaurant.name = payload.name
    if "address" in fields:
        restaurant.address = payload.address
    if "phone" in fields:
        restaurant.phone = payload.phone
    if "timezone" in fields and payload.timezone is not None:
        restaurant.timezone = payload.timezone
    db.commit()
    return restaurant


def archive_restaurant(db: Session, restaurant: Restaurant) -> None:
    """Soft-delete a restaurant if no tables or bar orders are unpaid, cancelling future reservations."""
    has_unpaid = db.scalar(
        open_lines_query()
        .join(Order, Order.id == OrderItem.order_id)
        .where(Order.restaurant_id == restaurant.id)
        .with_only_columns(OrderItem.id)
        .limit(1)
    )
    if has_unpaid is not None:
        raise ConflictError("Hay mesas ocupadas: cobra o cancela antes sus platos pendientes.")
    cancel_future_for_restaurant(db, restaurant)
    restaurant.deleted_at = utcnow()
    db.commit()
