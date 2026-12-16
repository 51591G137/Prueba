"""Business rules and authorization helpers for customer profiles."""

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.access.models import Membership, Privilege, PrivilegeRole, Role
from app.core.errors import AuthenticationError, PermissionDeniedError
from app.core.security import verify_manage_token
from app.core.utils import utcnow
from app.customers.models import Customer
from app.customers.schemas import CustomerCreate
from app.reservations.models import Reservation
from app.reservations.service import cancel_future_for_customer
from app.restaurants.models import Restaurant
from app.tables.models import RestaurantTable
from app.users.models import User

DELETED_NAME = "Cliente eliminado"


def _staff_reservation_restaurant_ids(db: Session, user_id: int) -> set[int]:
    """Return active restaurant IDs where user_id holds reservations.manage."""
    rows = db.execute(
        sa.select(Membership.restaurant_id, Role.all_privileges, Privilege.code)
        .join(Role, Role.id == Membership.role_id)
        .join(Restaurant, Restaurant.id == Membership.restaurant_id)
        .outerjoin(PrivilegeRole, PrivilegeRole.role_id == Role.id)
        .outerjoin(Privilege, Privilege.id == PrivilegeRole.privilege_id)
        .where(
            Membership.user_id == user_id,
            Membership.ended_at.is_(None),
            Role.deleted_at.is_(None),
            Restaurant.deleted_at.is_(None),
        )
    ).all()
    return {int(row[0]) for row in rows if row[1] or row[2] == "reservations.manage"}


def list_customers_for_user(db: Session, user: User) -> list[Customer]:
    """List active customers owned by user or having reservations at restaurants user manages."""
    managed_rids = _staff_reservation_restaurant_ids(db, user.id)
    if not managed_rids:
        return list(
            db.scalars(
                sa.select(Customer)
                .where(Customer.deleted_at.is_(None), Customer.user_id == user.id)
                .order_by(Customer.id)
            )
        )
    reserved_customer_ids = (
        sa.select(Reservation.customer_id)
        .join(RestaurantTable, RestaurantTable.id == Reservation.table_id)
        .where(RestaurantTable.restaurant_id.in_(managed_rids))
    )
    return list(
        db.scalars(
            sa.select(Customer)
            .where(
                Customer.deleted_at.is_(None),
                sa.or_(Customer.user_id == user.id, Customer.id.in_(reserved_customer_ids)),
            )
            .order_by(Customer.id)
        )
    )


def customer_has_reservation_in_restaurants(
    db: Session,
    customer_id: int,
    restaurant_ids: set[int],
) -> bool:
    """Return True if customer has any reservation at a restaurant in restaurant_ids."""
    if not restaurant_ids:
        return False
    found = db.scalar(
        sa.select(Reservation.id)
        .join(RestaurantTable, RestaurantTable.id == Reservation.table_id)
        .where(
            Reservation.customer_id == customer_id,
            RestaurantTable.restaurant_id.in_(restaurant_ids),
        )
        .limit(1)
    )
    return found is not None


def authorize_customer_access(
    db: Session,
    customer: Customer,
    *,
    user: User | None,
    manage_token: str | None,
    secret_key: str,
    allow_staff: bool = True,
) -> None:
    """Authorize access via manage_token, owning user account, or managing restaurant staff."""
    if manage_token is not None:
        token_cid = verify_manage_token(manage_token, "customer", secret_key)
        if token_cid == customer.id:
            return
        if user is None:
            raise PermissionDeniedError("Token de gestión de cliente no válido.")

    if user is None:
        raise AuthenticationError("Autenticación o token de gestión requerido.")

    if customer.user_id == user.id:
        return

    if allow_staff:
        managed_rids = _staff_reservation_restaurant_ids(db, user.id)
        if customer_has_reservation_in_restaurants(db, customer.id, managed_rids):
            return

    raise PermissionDeniedError("No tienes permiso para acceder a este perfil de cliente.")


def get_or_create_customer_for_user(db: Session, user: User, name: str | None = None) -> Customer:
    """Return the active Customer profile linked to user, or create one."""
    existing = db.scalar(sa.select(Customer).where(Customer.user_id == user.id, Customer.deleted_at.is_(None)))
    if existing is not None:
        return existing
    customer = Customer(user_id=user.id, name=(name or user.username)[:80])
    db.add(customer)
    db.commit()
    return customer


def create_customer(db: Session, payload: CustomerCreate) -> Customer:
    """Create a new guest customer profile."""
    customer = Customer(name=payload.name)
    db.add(customer)
    db.commit()
    return customer


def anonymize_customer(db: Session, customer: Customer) -> None:
    """Anonymize a customer profile and cancel future reservations (caller commits)."""
    cancel_future_for_customer(db, customer)
    customer.name = DELETED_NAME
    customer.deleted_at = utcnow()


def delete_customer(db: Session, customer: Customer) -> None:
    """Anonymize a customer profile and commit."""
    anonymize_customer(db, customer)
    db.commit()
