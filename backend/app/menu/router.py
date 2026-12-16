"""Menu items, categories, visibility schedules, and diner sections endpoints."""

from fastapi import APIRouter, Query, status

from app.access.service import require_privilege, require_restaurant_member
from app.core.dependencies import CurrentUserDep, DbDep, OptionalUserDep
from app.core.errors import AuthenticationError
from app.core.queries import get_active
from app.menu import service
from app.menu.schemas import (
    CategoryCreate,
    CategoryResponse,
    CategorySchedulesPut,
    CategoryUpdate,
    ItemCategoriesPut,
    ItemCreate,
    ItemResponse,
    ItemUpdate,
    MenuSectionsResponse,
)
from app.restaurants.models import Restaurant
from app.users.schemas import DeletedResponse

router = APIRouter(tags=["menu"])


@router.get("/api/restaurants/{restaurant_id}/categories", response_model=list[CategoryResponse])
def list_categories(
    restaurant_id: int,
    db: DbDep,
    optional_user: OptionalUserDep,
    visible_only: str | None = Query(default=None),
    archived: str | None = Query(default=None),
) -> list[CategoryResponse]:
    """List active categories (public) or archived categories (requires menu.manage)."""
    restaurant = get_active(db, Restaurant, restaurant_id)
    show_archived = archived in ("1", "true")
    if show_archived:
        if optional_user is None:
            raise AuthenticationError("No autenticado. Inicia sesión.")
        require_privilege(db, optional_user, restaurant_id, "menu.manage")
    only_visible = visible_only in ("1", "true")
    categories = service.list_categories(db, restaurant_id, archived=show_archived, visible_only=only_visible)
    return service.categories_response(db, restaurant, categories)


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
    category = service.create_category(db, restaurant, payload)
    return service.category_response(db, restaurant, category)


@router.get("/api/categories/{category_id}", response_model=CategoryResponse)
def get_category(
    category_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> CategoryResponse:
    """Fetch a single menu category with its items and schedules (requires menu.manage)."""
    category = service.get_category(db, category_id)
    require_privilege(db, current_user, category.restaurant_id, "menu.manage")
    restaurant = get_active(db, Restaurant, category.restaurant_id)
    return service.category_response(db, restaurant, category)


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
    updated = service.update_category(db, category, payload)
    restaurant = get_active(db, Restaurant, updated.restaurant_id)
    return service.category_response(db, restaurant, updated)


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


@router.post("/api/categories/{category_id}/restore", response_model=CategoryResponse)
def restore_category(
    category_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> CategoryResponse:
    """Restore an archived menu category (requires menu.manage)."""
    category = service.get_archived_category(db, category_id)
    require_privilege(db, current_user, category.restaurant_id, "menu.manage")
    restored = service.restore_category(db, category)
    restaurant = get_active(db, Restaurant, restored.restaurant_id)
    return service.category_response(db, restaurant, restored)


@router.put("/api/categories/{category_id}/schedules", response_model=CategoryResponse)
def put_category_schedules(
    category_id: int,
    payload: CategorySchedulesPut,
    db: DbDep,
    current_user: CurrentUserDep,
) -> CategoryResponse:
    """Replace all visibility schedules of a category (requires menu.manage)."""
    category = service.get_category(db, category_id)
    require_privilege(db, current_user, category.restaurant_id, "menu.manage")
    updated = service.set_category_schedules(db, category, payload.schedules)
    restaurant = get_active(db, Restaurant, updated.restaurant_id)
    return service.category_response(db, restaurant, updated)


@router.put("/api/menu/{item_id}/categories", response_model=ItemResponse)
def put_item_categories(
    item_id: int,
    payload: ItemCategoriesPut,
    db: DbDep,
    current_user: CurrentUserDep,
) -> ItemResponse:
    """Replace a dish's category assignments (requires menu.manage)."""
    item = service.get_item(db, item_id)
    require_privilege(db, current_user, item.restaurant_id, "menu.manage")
    updated = service.set_item_categories(db, item, payload.categories)
    return service.item_response(db, updated)


@router.get("/api/restaurants/{restaurant_id}/menu/sections", response_model=MenuSectionsResponse)
def get_menu_sections(restaurant_id: int, db: DbDep) -> MenuSectionsResponse:
    """Return the time-aware public diner menu grouped by visible sections."""
    restaurant = get_active(db, Restaurant, restaurant_id)
    return service.menu_sections(db, restaurant)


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
