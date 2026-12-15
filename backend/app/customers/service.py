"""Business rules for customer profiles."""

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.core.utils import utcnow
from app.customers.models import Customer
from app.customers.schemas import CustomerCreate
from app.reservations.service import cancel_future_for_customer

DELETED_NAME = "Cliente eliminado"


def list_customers(db: Session) -> list[Customer]:
    """List active customer profiles ordered by ID."""
    return list(db.scalars(sa.select(Customer).where(Customer.deleted_at.is_(None)).order_by(Customer.id)))


def create_customer(db: Session, payload: CustomerCreate) -> Customer:
    """Create a new customer profile."""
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
