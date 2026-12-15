"""Restaurant endpoints."""

from fastapi import APIRouter, status

from app.access.service import require_privilege
from app.core.dependencies import CurrentUserDep, DbDep
from app.core.errors import PermissionDeniedError
from app.core.queries import get_active
from app.restaurants import service
from app.restaurants.models import Restaurant
from app.restaurants.schemas import RestaurantCreate, RestaurantResponse, RestaurantUpdate
from app.users.models import User
from app.users.schemas import DeletedResponse

router = APIRouter(tags=["restaurants"])


@router.get("/api/users/{user_id}/restaurants", response_model=list[RestaurantResponse])
def list_user_restaurants(
    user_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> list[RestaurantResponse]:
    """List restaurants where the authenticated user holds an active membership."""
    target = get_active(db, User, user_id)
    if target.id != current_user.id:
        raise PermissionDeniedError("Solo puedes consultar tus propios restaurantes.")
    return [RestaurantResponse.model_validate(r) for r in service.user_restaurants(db, target.id)]


@router.post(
    "/api/users/{user_id}/restaurants",
    response_model=RestaurantResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_restaurant(
    user_id: int,
    payload: RestaurantCreate,
    db: DbDep,
    current_user: CurrentUserDep,
) -> RestaurantResponse:
    """Create a restaurant owned by the authenticated user."""
    target = get_active(db, User, user_id)
    if target.id != current_user.id:
        raise PermissionDeniedError("Solo puedes crear restaurantes en tu propia cuenta.")
    restaurant = service.create_restaurant(db, target, payload)
    return RestaurantResponse.model_validate(restaurant)


@router.get("/api/restaurants", response_model=list[RestaurantResponse])
def list_restaurants(db: DbDep) -> list[RestaurantResponse]:
    """List all active restaurants (public diner endpoint)."""
    return [RestaurantResponse.model_validate(r) for r in service.list_restaurants(db)]


@router.get("/api/restaurants/{restaurant_id}", response_model=RestaurantResponse)
def get_restaurant(restaurant_id: int, db: DbDep) -> RestaurantResponse:
    """Fetch an active restaurant by ID (public diner endpoint)."""
    return RestaurantResponse.model_validate(get_active(db, Restaurant, restaurant_id))


@router.patch("/api/restaurants/{restaurant_id}", response_model=RestaurantResponse)
def update_restaurant(
    restaurant_id: int,
    payload: RestaurantUpdate,
    db: DbDep,
    current_user: CurrentUserDep,
) -> RestaurantResponse:
    """Update restaurant details (requires restaurant.manage)."""
    restaurant = get_active(db, Restaurant, restaurant_id)
    require_privilege(db, current_user, restaurant.id, "restaurant.manage")
    updated = service.update_restaurant(db, restaurant, payload)
    return RestaurantResponse.model_validate(updated)


@router.delete("/api/restaurants/{restaurant_id}", response_model=DeletedResponse)
def delete_restaurant(
    restaurant_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> DeletedResponse:
    """Soft-delete a restaurant (requires restaurant.manage; 409 if occupied tables)."""
    restaurant = get_active(db, Restaurant, restaurant_id)
    require_privilege(db, current_user, restaurant.id, "restaurant.manage")
    service.archive_restaurant(db, restaurant)
    return DeletedResponse()
