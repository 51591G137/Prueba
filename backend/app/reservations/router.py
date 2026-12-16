"""Reservation endpoints with capability token and RBAC authorization."""

from fastapi import APIRouter, Depends, Query, status

from app.access.service import has_privilege, require_privilege
from app.core.dependencies import CurrentUserDep, DbDep, ManageTokenDep, OptionalUserDep, SettingsDep
from app.core.errors import AuthenticationError, NotFoundError, PermissionDeniedError
from app.core.queries import get_active
from app.core.ratelimit import rate_limit
from app.core.security import create_manage_token, verify_manage_token
from app.customers.models import Customer
from app.customers.service import authorize_customer_access
from app.reservations import service
from app.reservations.models import Reservation
from app.reservations.schemas import ReservationCreate, ReservationResponse, ReservationUpdate
from app.restaurants.models import Restaurant
from app.tables.models import RestaurantTable
from app.users.models import User

router = APIRouter(tags=["reservations"])


def _get_reservation(db: DbDep, reservation_id: int) -> Reservation:
    reservation = db.get(Reservation, reservation_id)
    if reservation is None:
        raise NotFoundError("No encontrado.")
    return reservation


def _authorize_reservation_creation(
    db: DbDep,
    customer_id: int,
    table_id: int,
    *,
    user: User | None,
    manage_token: str | None,
    secret_key: str,
) -> None:
    if manage_token is not None:
        token_cid = verify_manage_token(manage_token, "customer", secret_key)
        if token_cid == customer_id:
            return
        if user is None:
            raise PermissionDeniedError("Token de gestión de cliente no válido.")

    if user is None:
        raise AuthenticationError("Autenticación o token de gestión requerido.")

    customer = db.get(Customer, customer_id)
    if customer is not None and customer.deleted_at is None and customer.user_id == user.id:
        return

    table = db.get(RestaurantTable, table_id)
    if table is not None and table.deleted_at is None:
        require_privilege(db, user, table.restaurant_id, "reservations.manage")
        return

    raise PermissionDeniedError("No tienes permiso para crear esta reserva.")


def _authorize_reservation_access(
    db: DbDep,
    reservation: Reservation,
    *,
    user: User | None,
    manage_token: str | None,
    secret_key: str,
) -> None:
    if manage_token is not None:
        if verify_manage_token(manage_token, "reservation", secret_key) == reservation.id:
            return
        if verify_manage_token(manage_token, "customer", secret_key) == reservation.customer_id:
            return
        if user is None:
            raise PermissionDeniedError("Token de gestión de reserva no válido.")

    if user is None:
        raise AuthenticationError("Autenticación o token de gestión requerido.")

    customer = db.get(Customer, reservation.customer_id)
    if customer is not None and customer.user_id == user.id:
        return

    table = db.get(RestaurantTable, reservation.table_id)
    if table is not None:
        from app.access.service import get_active_membership

        membership = get_active_membership(db, user.id, table.restaurant_id)
        if membership is not None and has_privilege(db, membership[1], "reservations.manage"):
            return

    raise PermissionDeniedError("No tienes permiso para acceder a esta reserva.")


@router.post(
    "/api/reservations",
    response_model=ReservationResponse,
    response_model_exclude_none=True,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("diner_reservations_create", 30, 60))],
)
def create_reservation(
    payload: ReservationCreate,
    db: DbDep,
    settings: SettingsDep,
    optional_user: OptionalUserDep,
    manage_token: ManageTokenDep,
) -> ReservationResponse:
    """Create a table reservation (requires customer manage_token, owner account, or staff)."""
    _authorize_reservation_creation(
        db,
        payload.customer_id,
        payload.table_id,
        user=optional_user,
        manage_token=manage_token,
        secret_key=settings.resolved_secret_key(),
    )
    reservation = service.create_reservation(db, payload)
    resp = service.full_response(db, reservation.id)
    resp.manage_token = create_manage_token("reservation", reservation.id, settings.resolved_secret_key())
    return resp


@router.get(
    "/api/reservations/{reservation_id}",
    response_model=ReservationResponse,
    response_model_exclude_none=True,
)
def get_reservation(
    reservation_id: int,
    db: DbDep,
    settings: SettingsDep,
    optional_user: OptionalUserDep,
    manage_token: ManageTokenDep,
) -> ReservationResponse:
    """Fetch a reservation (requires reservation/customer manage_token, owner, or staff)."""
    reservation = _get_reservation(db, reservation_id)
    _authorize_reservation_access(
        db,
        reservation,
        user=optional_user,
        manage_token=manage_token,
        secret_key=settings.resolved_secret_key(),
    )
    return service.full_response(db, reservation.id)


@router.patch(
    "/api/reservations/{reservation_id}",
    response_model=ReservationResponse,
    response_model_exclude_none=True,
)
def update_reservation(
    reservation_id: int,
    payload: ReservationUpdate,
    db: DbDep,
    settings: SettingsDep,
    optional_user: OptionalUserDep,
    manage_token: ManageTokenDep,
) -> ReservationResponse:
    """Reschedule a reservation (requires reservation/customer manage_token, owner, or staff)."""
    reservation = _get_reservation(db, reservation_id)
    _authorize_reservation_access(
        db,
        reservation,
        user=optional_user,
        manage_token=manage_token,
        secret_key=settings.resolved_secret_key(),
    )
    updated = service.update_reservation(db, reservation, payload)
    return service.full_response(db, updated.id)


@router.post(
    "/api/reservations/{reservation_id}/cancel",
    response_model=ReservationResponse,
    response_model_exclude_none=True,
)
def cancel_reservation(
    reservation_id: int,
    db: DbDep,
    settings: SettingsDep,
    optional_user: OptionalUserDep,
    manage_token: ManageTokenDep,
) -> ReservationResponse:
    """Cancel a reservation without deleting the record."""
    reservation = _get_reservation(db, reservation_id)
    _authorize_reservation_access(
        db,
        reservation,
        user=optional_user,
        manage_token=manage_token,
        secret_key=settings.resolved_secret_key(),
    )
    cancelled = service.cancel_reservation(db, reservation)
    return service.full_response(db, cancelled.id)


@router.get(
    "/api/customers/{customer_id}/reservations",
    response_model=list[ReservationResponse],
    response_model_exclude_none=True,
)
def list_customer_reservations(
    customer_id: int,
    db: DbDep,
    settings: SettingsDep,
    optional_user: OptionalUserDep,
    manage_token: ManageTokenDep,
    from_date: str | None = Query(default=None, alias="from"),
) -> list[ReservationResponse]:
    """List confirmed reservations for a customer (requires manage_token, owner, or staff)."""
    customer = get_active(db, Customer, customer_id)
    authorize_customer_access(
        db,
        customer,
        user=optional_user,
        manage_token=manage_token,
        secret_key=settings.resolved_secret_key(),
        allow_staff=True,
    )
    from_day = service.parse_date_str(from_date) if from_date else None
    return service.customer_reservations(db, customer_id, from_day)


@router.get(
    "/api/restaurants/{restaurant_id}/reservations",
    response_model=list[ReservationResponse],
    response_model_exclude_none=True,
)
def list_restaurant_reservations(
    restaurant_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
    date: str | None = Query(default=None),
    time: str | None = Query(default=None),
) -> list[ReservationResponse]:
    """List confirmed restaurant reservations for a date (requires reservations.manage)."""
    get_active(db, Restaurant, restaurant_id)
    require_privilege(db, current_user, restaurant_id, "reservations.manage")
    day = service.parse_date_str(date)
    hour = service.parse_time_str(time) if time else None
    return service.restaurant_reservations(db, restaurant_id, day, hour)
