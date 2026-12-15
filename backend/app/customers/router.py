"""Customer endpoints."""

from fastapi import APIRouter, status

from app.core.dependencies import CurrentUserDep, DbDep
from app.core.queries import get_active
from app.customers import service
from app.customers.models import Customer
from app.customers.schemas import CustomerCreate, CustomerResponse
from app.users.schemas import DeletedResponse

router = APIRouter(tags=["customers"])


@router.get("/api/customers", response_model=list[CustomerResponse])
def list_customers(db: DbDep) -> list[CustomerResponse]:
    """List active customer profiles (public diner endpoint)."""
    return [CustomerResponse.model_validate(c) for c in service.list_customers(db)]


@router.post(
    "/api/customers",
    response_model=CustomerResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_customer(payload: CustomerCreate, db: DbDep) -> CustomerResponse:
    """Create a customer profile (public diner endpoint)."""
    return CustomerResponse.model_validate(service.create_customer(db, payload))


@router.get("/api/customers/{customer_id}", response_model=CustomerResponse)
def get_customer(customer_id: int, db: DbDep) -> CustomerResponse:
    """Fetch an active customer profile (public diner endpoint)."""
    return CustomerResponse.model_validate(get_active(db, Customer, customer_id))


@router.delete("/api/customers/{customer_id}", response_model=DeletedResponse)
def delete_customer(
    customer_id: int,
    db: DbDep,
    _current_user: CurrentUserDep,
) -> DeletedResponse:
    """Anonymize a customer profile and cancel future reservations (requires auth)."""
    service.delete_customer(db, get_active(db, Customer, customer_id))
    return DeletedResponse()
