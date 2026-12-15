"""Reservation endpoints."""

from fastapi import APIRouter, Query, status

from app.access.service import require_privilege
from app.core.dependencies import CurrentUserDep, DbDep
from app.core.errors import NotFoundError
from app.core.queries import get_active
from app.customers.models import Customer
from app.reservations import service
from app.reservations.models import Reservation
from app.reservations.schemas import ReservationCreate, ReservationResponse, ReservationUpdate
from app.restaurants.models import Restaurant

router = APIRouter(tags=["reservations"])


def _get_reservation(db: DbDep, reservation_id: int) -> Reservation:
    reservation = db.get(Reservation, reservation_id)
    if reservation is None:
        raise NotFoundError("No encontrado.")
    return reservation


@router.post(
    "/api/reservations",
    response_model=ReservationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_reservation(payload: ReservationCreate, db: DbDep) -> ReservationResponse:
    """Create a table reservation (public diner endpoint)."""
    reservation = service.create_reservation(db, payload)
    return service.full_response(db, reservation.id)


@router.get("/api/reservations/{reservation_id}", response_model=ReservationResponse)
def get_reservation(reservation_id: int, db: DbDep) -> ReservationResponse:
    """Fetch a reservation (public diner endpoint)."""
    reservation = _get_reservation(db, reservation_id)
    return service.full_response(db, reservation.id)


@router.patch("/api/reservations/{reservation_id}", response_model=ReservationResponse)
def update_reservation(
    reservation_id: int,
    payload: ReservationUpdate,
    db: DbDep,
) -> ReservationResponse:
    """Reschedule a reservation (public diner endpoint)."""
    reservation = _get_reservation(db, reservation_id)
    updated = service.update_reservation(db, reservation, payload)
    return service.full_response(db, updated.id)


@router.post("/api/reservations/{reservation_id}/cancel", response_model=ReservationResponse)
def cancel_reservation(reservation_id: int, db: DbDep) -> ReservationResponse:
    """Cancel a reservation without deleting the record (public diner endpoint)."""
    reservation = _get_reservation(db, reservation_id)
    cancelled = service.cancel_reservation(db, reservation)
    return service.full_response(db, cancelled.id)


@router.get("/api/customers/{customer_id}/reservations", response_model=list[ReservationResponse])
def list_customer_reservations(
    customer_id: int,
    db: DbDep,
    from_date: str | None = Query(default=None, alias="from"),
) -> list[ReservationResponse]:
    """List confirmed reservations for a customer (public diner endpoint)."""
    get_active(db, Customer, customer_id)
    from_day = service.parse_date_str(from_date) if from_date else None
    return service.customer_reservations(db, customer_id, from_day)


@router.get("/api/restaurants/{restaurant_id}/reservations", response_model=list[ReservationResponse])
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
