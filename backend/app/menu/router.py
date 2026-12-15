"""Menu endpoints."""

from fastapi import APIRouter, Query, status

from app.access.service import require_privilege, require_restaurant_member
from app.core.dependencies import CurrentUserDep, DbDep, OptionalUserDep
from app.core.errors import AuthenticationError
from app.core.queries import get_active
from app.menu import service
from app.menu.schemas import ItemCreate, ItemResponse, ItemUpdate
from app.restaurants.models import Restaurant
from app.users.schemas import DeletedResponse

router = APIRouter(tags=["menu"])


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
    return [service.item_response(item) for item in service.list_menu(db, restaurant_id, show_archived)]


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
    return service.item_response(service.create_item(db, restaurant, payload))


@router.get("/api/menu/{item_id}", response_model=ItemResponse)
def get_item(
    item_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> ItemResponse:
    """Fetch a menu item (requires active membership)."""
    item = service.get_item(db, item_id)
    require_restaurant_member(db, current_user, item.restaurant_id)
    return service.item_response(item)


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
    return service.item_response(service.update_item(db, item, payload))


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
    return service.item_response(service.restore_item(db, item))
