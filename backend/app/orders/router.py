"""Order, bar order, kitchen queue, and order-item endpoints."""

from typing import Annotated, Literal

from fastapi import APIRouter, Query, status

from app.access.service import has_privilege, require_privilege, require_restaurant_member
from app.core.dependencies import CurrentUserDep, DbDep
from app.core.errors import PermissionDeniedError
from app.core.queries import get_active
from app.orders import service
from app.orders.models import CANCELLED, Order
from app.orders.schemas import (
    KitchenItemResponse,
    LineStatusLiteral,
    OrderCreate,
    OrderLineUpdate,
    OrderResponse,
    OrderUpdate,
)
from app.restaurants.models import Restaurant
from app.tables.service import get_table
from app.users.models import User

router = APIRouter(tags=["orders"])


def _authorize_order_mutation(
    db: DbDep,
    user: User,
    order: Order,
    *,
    cancelling: bool,
    editing_order_content: bool,
) -> None:
    role = require_restaurant_member(db, user, order.restaurant_id)
    if cancelling and not has_privilege(db, role, "orders.cancel"):
        raise PermissionDeniedError("No tienes permiso para cancelar platos o comandas.")
    if editing_order_content:
        can_edit_any = has_privilege(db, role, "orders.edit_any")
        can_edit_own = has_privilege(db, role, "orders.edit_own") and order.user_id == user.id
        if not (can_edit_any or can_edit_own):
            raise PermissionDeniedError("No tienes permiso para editar esta comanda.")
    elif not cancelling:
        can_status = has_privilege(db, role, "orders.set_status", "orders.edit_any")
        can_own = has_privilege(db, role, "orders.edit_own") and order.user_id == user.id
        if not (can_status or can_own):
            raise PermissionDeniedError("No tienes permiso para actualizar platos.")


@router.get("/api/tables/{table_id}/orders", response_model=list[OrderResponse])
def list_orders(
    table_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> list[OrderResponse]:
    """List open orders of a table (requires orders.view)."""
    table = get_table(db, table_id)
    require_privilege(db, current_user, table.restaurant_id, "orders.view")
    return service.open_orders(db, table.id)


@router.post(
    "/api/tables/{table_id}/orders",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_order(
    table_id: int,
    payload: OrderCreate,
    db: DbDep,
    current_user: CurrentUserDep,
) -> OrderResponse:
    """Create a table order (requires orders.create; acting user derived from auth)."""
    table = get_table(db, table_id)
    require_privilege(db, current_user, table.restaurant_id, "orders.create")
    order = service.create_order(db, table, current_user, payload)
    return service.order_response(db, order)


@router.get("/api/restaurants/{restaurant_id}/bar/orders", response_model=list[OrderResponse])
def list_bar_orders(
    restaurant_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> list[OrderResponse]:
    """List open bar/counter orders without a table (requires orders.view; P1.1)."""
    get_active(db, Restaurant, restaurant_id)
    require_privilege(db, current_user, restaurant_id, "orders.view")
    return service.open_bar_orders(db, restaurant_id)


@router.post(
    "/api/restaurants/{restaurant_id}/bar/orders",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_bar_order(
    restaurant_id: int,
    payload: OrderCreate,
    db: DbDep,
    current_user: CurrentUserDep,
) -> OrderResponse:
    """Create a bar/counter order without a table (requires orders.create; P1.1)."""
    restaurant = get_active(db, Restaurant, restaurant_id)
    require_privilege(db, current_user, restaurant.id, "orders.create")
    order = service.create_bar_order(db, restaurant, current_user, payload)
    return service.order_response(db, order)


@router.get(
    "/api/restaurants/{restaurant_id}/kitchen/items",
    response_model=list[KitchenItemResponse],
)
def list_kitchen_items(
    restaurant_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
    station: Literal["cocina", "barra", "todos"] = Query(default="cocina"),
    line_status: Annotated[LineStatusLiteral | None, Query(alias="status")] = None,
) -> list[KitchenItemResponse]:
    """List kitchen or bar preparation queue items (requires orders.view; P1.4)."""
    get_active(db, Restaurant, restaurant_id)
    require_privilege(db, current_user, restaurant_id, "orders.view")
    return service.kitchen_queue(db, restaurant_id, station=station, status=line_status)


@router.get("/api/orders/{order_id}", response_model=OrderResponse)
def get_order(
    order_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> OrderResponse:
    """Get order details (requires orders.view)."""
    order = service.get_order(db, order_id)
    require_privilege(db, current_user, order.restaurant_id, "orders.view")
    return service.order_response(db, order)


@router.patch("/api/orders/{order_id}", response_model=OrderResponse)
def update_order(
    order_id: int,
    payload: OrderUpdate,
    db: DbDep,
    current_user: CurrentUserDep,
) -> OrderResponse:
    """Update order notes/lines or add new dishes atomically."""
    order = service.get_order(db, order_id)
    cancelling = any(change.quantity == 0 or change.status == CANCELLED for change in payload.lines)
    editing_content = (
        "requests" in payload.model_fields_set
        or bool(payload.add)
        or any(change.quantity is not None and change.quantity > 0 for change in payload.lines)
    )
    _authorize_order_mutation(
        db,
        current_user,
        order,
        cancelling=cancelling,
        editing_order_content=editing_content,
    )
    updated = service.update_order(db, order, current_user, payload)
    return service.order_response(db, updated)


@router.post("/api/orders/{order_id}/cancel", response_model=OrderResponse)
def cancel_order(
    order_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> OrderResponse:
    """Cancel an entire order (requires orders.cancel)."""
    order = service.get_order(db, order_id)
    require_privilege(db, current_user, order.restaurant_id, "orders.cancel")
    cancelled = service.cancel_order(db, order)
    return service.order_response(db, cancelled)


@router.patch("/api/order-items/{line_id}", response_model=OrderResponse)
def update_line(
    line_id: int,
    payload: OrderLineUpdate,
    db: DbDep,
    current_user: CurrentUserDep,
) -> OrderResponse:
    """Quick update of a dish line's status, notes, or lower quantity."""
    line = service.get_line(db, line_id)
    order = service.get_order(db, line.order_id)
    cancelling = payload.quantity == 0 or payload.status == CANCELLED
    editing_content = payload.quantity is not None and payload.quantity > 0
    _authorize_order_mutation(
        db,
        current_user,
        order,
        cancelling=cancelling,
        editing_order_content=editing_content,
    )
    updated_order = service.update_line(db, line, payload)
    return service.order_response(db, updated_order)
