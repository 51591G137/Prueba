"""Payment method endpoints."""

from fastapi import APIRouter, status

from app.access.service import require_privilege, require_restaurant_member
from app.core.dependencies import CurrentUserDep, DbDep
from app.core.queries import get_active
from app.payments import service
from app.payments.schemas import PaymentMethodCreate, PaymentMethodResponse
from app.restaurants.models import Restaurant
from app.users.schemas import DeletedResponse

router = APIRouter(tags=["payments"])


@router.get(
    "/api/restaurants/{restaurant_id}/payment-methods",
    response_model=list[PaymentMethodResponse],
)
def list_methods(
    restaurant_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> list[PaymentMethodResponse]:
    """List active payment methods (requires active restaurant membership)."""
    get_active(db, Restaurant, restaurant_id)
    require_restaurant_member(db, current_user, restaurant_id)
    return [PaymentMethodResponse.model_validate(m) for m in service.list_methods(db, restaurant_id)]


@router.post(
    "/api/restaurants/{restaurant_id}/payment-methods",
    response_model=PaymentMethodResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_method(
    restaurant_id: int,
    payload: PaymentMethodCreate,
    db: DbDep,
    current_user: CurrentUserDep,
) -> PaymentMethodResponse:
    """Create a payment method (requires payments.manage)."""
    restaurant = get_active(db, Restaurant, restaurant_id)
    require_privilege(db, current_user, restaurant.id, "payments.manage")
    return PaymentMethodResponse.model_validate(service.create_method(db, restaurant, payload))


@router.delete("/api/payment-methods/{method_id}", response_model=DeletedResponse)
def delete_method(
    method_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> DeletedResponse:
    """Soft-delete a payment method (requires payments.manage)."""
    method = service.get_method(db, method_id)
    require_privilege(db, current_user, method.restaurant_id, "payments.manage")
    service.archive_method(db, method)
    return DeletedResponse()
