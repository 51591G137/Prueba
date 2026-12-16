"""Order, bar order, kitchen queue, and order-item endpoints."""

from typing import Annotated, Literal

from fastapi import APIRouter, Query, status

from app.access.models import Role
from app.access.service import has_privilege, require_privilege, require_restaurant_member
from app.core.dependencies import CurrentUserDep, DbDep
from app.core.errors import NotFoundError, PermissionDeniedError
from app.core.queries import get_active
from app.orders import service
from app.orders.models import CANCELLED, Order, OrderItem
from app.orders.schemas import (
    KitchenItemResponse,
    LineStatusLiteral,
    OrderCreate,
    OrderLineChangeInput,
    OrderLineUpdate,
    OrderResponse,
    OrderUpdate,
)
from app.restaurants.models import Restaurant
from app.tables.service import get_table
from app.users.models import User

router = APIRouter(tags=["orders"])


def _line_change_kinds(change: OrderLineChangeInput | OrderLineUpdate) -> set[Literal["edit", "cancel", "status"]]:
    kinds: set[Literal["edit", "cancel", "status"]] = set()
    fields = change.model_fields_set
    if "status" in fields and change.status is not None:
        kinds.add("cancel" if change.status == CANCELLED else "status")
    if "quantity" in fields and change.quantity is not None:
        kinds.add("cancel" if change.quantity == 0 else "edit")
    if "notes" in fields:
        kinds.add("edit")
    return kinds


def _authorize_kinds(
    db: DbDep,
    user: User,
    order: Order,
    kinds: set[Literal["edit", "cancel", "status"]],
    touched: list[OrderItem],
) -> Role:
    role = require_restaurant_member(db, user, order.restaurant_id)
    if "edit" in kinds:
        can_edit_any = has_privilege(db, role, "orders.edit_any")
        can_edit_own = (
            has_privilege(db, role, "orders.edit_own")
            and order.user_id == user.id
            and not service.order_has_any_billed_lines(db, order)
        )
        if not (can_edit_any or can_edit_own):
            raise PermissionDeniedError("No tienes permiso para editar esta comanda.")
    if "cancel" in kinds and not has_privilege(db, role, "orders.cancel"):
        raise PermissionDeniedError("No tienes permiso para cancelar platos o comandas.")
    if "status" in kinds and not has_privilege(db, role, "orders.set_status"):
        raise PermissionDeniedError("No tienes permiso para cambiar el estado de un plato.")
    if touched:
        service.assert_kitchen_only_lines(db, role, touched)
    return role


def _scoped_single(db: DbDep, role: Role, order: Order) -> OrderResponse:
    scoped = service.scope_orders_for_role(role, [service.order_response(db, order)])
    if not scoped:
        raise NotFoundError("No encontrado.")
    return scoped[0]


@router.get("/api/tables/{table_id}/orders", response_model=list[OrderResponse])
def list_orders(
    table_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> list[OrderResponse]:
    """List open orders of a table (requires orders.view; scoped for kitchen_only roles)."""
    table = get_table(db, table_id)
    role = require_privilege(db, current_user, table.restaurant_id, "orders.view")
    return service.scope_orders_for_role(role, service.open_orders(db, table.id))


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
    role = require_privilege(db, current_user, restaurant_id, "orders.view")
    return service.scope_orders_for_role(role, service.open_bar_orders(db, restaurant_id))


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
    role = require_privilege(db, current_user, restaurant_id, "orders.view")
    return service.kitchen_queue(
        db,
        restaurant_id,
        station=station,
        status=line_status,
        kitchen_only=role.kitchen_only,
    )


@router.get("/api/orders/{order_id}", response_model=OrderResponse)
def get_order(
    order_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> OrderResponse:
    """Get order details (requires orders.view; scoped for kitchen_only roles)."""
    order = service.get_order(db, order_id)
    role = require_privilege(db, current_user, order.restaurant_id, "orders.view")
    return _scoped_single(db, role, order)


@router.patch("/api/orders/{order_id}", response_model=OrderResponse)
def update_order(
    order_id: int,
    payload: OrderUpdate,
    db: DbDep,
    current_user: CurrentUserDep,
) -> OrderResponse:
    """Update order notes/lines or add new dishes atomically."""
    order = service.get_order(db, order_id)
    kinds: set[Literal["edit", "cancel", "status"]] = set()
    if "requests" in payload.model_fields_set or payload.add:
        kinds.add("edit")
    by_id = {line.id: line for line in order.lines}
    touched: list[OrderItem] = []
    for change in payload.lines:
        kinds |= _line_change_kinds(change)
        if change.id in by_id:
            touched.append(by_id[change.id])
    role = _authorize_kinds(db, current_user, order, kinds, touched)
    updated = service.update_order(db, order, current_user, payload)
    return _scoped_single(db, role, updated)


@router.post("/api/orders/{order_id}/cancel", response_model=OrderResponse)
def cancel_order(
    order_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> OrderResponse:
    """Cancel an entire order (requires orders.cancel)."""
    order = service.get_order(db, order_id)
    role = require_privilege(db, current_user, order.restaurant_id, "orders.cancel")
    cancelled = service.cancel_order(db, order)
    return _scoped_single(db, role, cancelled)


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
    role = _authorize_kinds(db, current_user, order, _line_change_kinds(payload), [line])
    updated_order = service.update_line(db, line, payload)
    return _scoped_single(db, role, updated_order)
