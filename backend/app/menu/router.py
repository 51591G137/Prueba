"""Menu items and categories endpoints."""

from fastapi import APIRouter, Query, status

from app.access.service import require_privilege, require_restaurant_member
from app.core.dependencies import CurrentUserDep, DbDep, OptionalUserDep
from app.core.errors import AuthenticationError
from app.core.queries import get_active
from app.menu import service
from app.menu.schemas import (
    CategoryCreate,
    CategoryResponse,
    CategoryUpdate,
    ItemCreate,
    ItemResponse,
    ItemUpdate,
)
from app.restaurants.models import Restaurant
from app.users.schemas import DeletedResponse

router = APIRouter(tags=["menu"])


@router.get("/api/restaurants/{restaurant_id}/categories", response_model=list[CategoryResponse])
def list_categories(
    restaurant_id: int,
    db: DbDep,
    visible_only: str | None = Query(default=None),
) -> list[CategoryResponse]:
    """List active menu categories for a restaurant (public diner endpoint)."""
    get_active(db, Restaurant, restaurant_id)
    only_visible = visible_only in ("1", "true")
    return [
        CategoryResponse.model_validate(c)
        for c in service.list_categories(db, restaurant_id, visible_only=only_visible)
    ]


@router.post(
    "/api/restaurants/{restaurant_id}/categories",
    response_model=CategoryResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_category(
    restaurant_id: int,
    payload: CategoryCreate,
    db: DbDep,
    current_user: CurrentUserDep,
) -> CategoryResponse:
    """Create a menu category (requires menu.manage)."""
    restaurant = get_active(db, Restaurant, restaurant_id)
    require_privilege(db, current_user, restaurant.id, "menu.manage")
    return CategoryResponse.model_validate(service.create_category(db, restaurant, payload))


@router.patch("/api/categories/{category_id}", response_model=CategoryResponse)
def update_category(
    category_id: int,
    payload: CategoryUpdate,
    db: DbDep,
    current_user: CurrentUserDep,
) -> CategoryResponse:
    """Update a menu category (requires menu.manage)."""
    category = service.get_category(db, category_id)
    require_privilege(db, current_user, category.restaurant_id, "menu.manage")
    return CategoryResponse.model_validate(service.update_category(db, category, payload))


@router.delete("/api/categories/{category_id}", response_model=DeletedResponse)
def delete_category(
    category_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> DeletedResponse:
    """Soft-delete a menu category (requires menu.manage)."""
    category = service.get_category(db, category_id)
    require_privilege(db, current_user, category.restaurant_id, "menu.manage")
    service.archive_category(db, category)
    return DeletedResponse()


@router.get("/api/restaurants/{restaurant_id}/menu", response_model=list[ItemResponse])
def list_menu(
    restaurant_id: int,
    db: DbDep,
    optional_user: OptionalUserDep,
    archived: str | None = Query(default=None),
) -> list[ItemResponse]:
    """List active menu items (public) or archived items (requires menu.manage)."""
    get_active(db, Restaurant, restaurant_id)
    show_archived = archived in ("1", "true")
    if show_archived:
        if optional_user is None:
            raise AuthenticationError("No autenticado. Inicia sesión.")
        require_privilege(db, optional_user, restaurant_id, "menu.manage")
    return service.list_menu(db, restaurant_id, show_archived)


@router.post(
    "/api/restaurants/{restaurant_id}/menu",
    response_model=ItemResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_item(
    restaurant_id: int,
    payload: ItemCreate,
    db: DbDep,
    current_user: CurrentUserDep,
) -> ItemResponse:
    """Create a menu item (requires menu.manage)."""
    restaurant = get_active(db, Restaurant, restaurant_id)
    require_privilege(db, current_user, restaurant.id, "menu.manage")
    return service.item_response(db, service.create_item(db, restaurant, payload))


@router.get("/api/menu/{item_id}", response_model=ItemResponse)
def get_item(
    item_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> ItemResponse:
    """Fetch a menu item (requires active membership)."""
    item = service.get_item(db, item_id)
    require_restaurant_member(db, current_user, item.restaurant_id)
    return service.item_response(db, item)


@router.patch("/api/menu/{item_id}", response_model=ItemResponse)
def update_item(
    item_id: int,
    payload: ItemUpdate,
    db: DbDep,
    current_user: CurrentUserDep,
) -> ItemResponse:
    """Update a menu item (requires menu.manage)."""
    item = service.get_item(db, item_id)
    require_privilege(db, current_user, item.restaurant_id, "menu.manage")
    return service.item_response(db, service.update_item(db, item, payload))


@router.delete("/api/menu/{item_id}", response_model=DeletedResponse)
def delete_item(
    item_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> DeletedResponse:
    """Soft-delete a menu item (requires menu.manage; 409 if unpaid open order lines)."""
    item = service.get_item(db, item_id)
    require_privilege(db, current_user, item.restaurant_id, "menu.manage")
    service.archive_item(db, item)
    return DeletedResponse()


@router.post("/api/menu/{item_id}/restore", response_model=ItemResponse)
def restore_item(
    item_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> ItemResponse:
    """Restore an archived menu item (requires menu.manage)."""
    item = service.get_archived_item(db, item_id)
    require_privilege(db, current_user, item.restaurant_id, "menu.manage")
    return service.item_response(db, service.restore_item(db, item))
