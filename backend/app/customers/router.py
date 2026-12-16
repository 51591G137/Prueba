"""Customer endpoints with capability token and account authorization."""

from typing import Annotated

from fastapi import APIRouter, Body, Depends, status

from app.core.dependencies import CurrentUserDep, DbDep, ManageTokenDep, OptionalUserDep, SettingsDep
from app.core.queries import get_active
from app.core.ratelimit import rate_limit
from app.core.security import create_manage_token
from app.customers import service
from app.customers.models import Customer
from app.customers.schemas import CustomerCreate, CustomerCreatedResponse, CustomerResponse
from app.users.schemas import DeletedResponse

router = APIRouter(tags=["customers"])


@router.get("/api/customers", response_model=list[CustomerResponse])
def list_customers(db: DbDep, current_user: CurrentUserDep) -> list[CustomerResponse]:
    """List active customer profiles visible to the authenticated user."""
    return [CustomerResponse.model_validate(c) for c in service.list_customers_for_user(db, current_user)]


@router.get("/api/customers/me", response_model=CustomerResponse)
def get_my_customer_profile(db: DbDep, current_user: CurrentUserDep) -> CustomerResponse:
    """Get or lazily create the authenticated user's linked customer profile."""
    customer = service.get_or_create_customer_for_user(db, current_user)
    return CustomerResponse.model_validate(customer)


@router.post(
    "/api/customers/me",
    response_model=CustomerResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_my_customer_profile(
    db: DbDep,
    current_user: CurrentUserDep,
    payload: Annotated[CustomerCreate | None, Body()] = None,
) -> CustomerResponse:
    """Get or create the authenticated user's linked customer profile."""
    customer = service.get_or_create_customer_for_user(
        db,
        current_user,
        name=payload.name if payload is not None else None,
    )
    return CustomerResponse.model_validate(customer)


@router.post(
    "/api/customers",
    response_model=CustomerCreatedResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("diner_customers_create", 30, 60))],
)
def create_customer(
    payload: CustomerCreate,
    db: DbDep,
    settings: SettingsDep,
) -> CustomerCreatedResponse:
    """Create a guest customer profile and issue a signed self-service manage_token."""
    customer = service.create_customer(db, payload)
    token = create_manage_token("customer", customer.id, settings.resolved_secret_key())
    return CustomerCreatedResponse(id=customer.id, name=customer.name, manage_token=token)


@router.get("/api/customers/{customer_id}", response_model=CustomerResponse)
def get_customer(
    customer_id: int,
    db: DbDep,
    settings: SettingsDep,
    optional_user: OptionalUserDep,
    manage_token: ManageTokenDep,
) -> CustomerResponse:
    """Fetch an active customer profile (requires customer manage_token, owner, or managing staff)."""
    customer = get_active(db, Customer, customer_id)
    service.authorize_customer_access(
        db,
        customer,
        user=optional_user,
        manage_token=manage_token,
        secret_key=settings.resolved_secret_key(),
        allow_staff=True,
    )
    return CustomerResponse.model_validate(customer)


@router.delete("/api/customers/{customer_id}", response_model=DeletedResponse)
def delete_customer(
    customer_id: int,
    db: DbDep,
    settings: SettingsDep,
    optional_user: OptionalUserDep,
    manage_token: ManageTokenDep,
) -> DeletedResponse:
    """Anonymize a customer profile (requires customer manage_token or owning user account)."""
    customer = get_active(db, Customer, customer_id)
    service.authorize_customer_access(
        db,
        customer,
        user=optional_user,
        manage_token=manage_token,
        secret_key=settings.resolved_secret_key(),
        allow_staff=False,
    )
    service.delete_customer(db, customer)
    return DeletedResponse()
