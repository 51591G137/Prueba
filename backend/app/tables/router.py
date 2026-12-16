"""Table and facility endpoints."""

from fastapi import APIRouter, Query, status

from app.access.service import require_privilege, require_restaurant_member
from app.core.dependencies import CurrentUserDep, DbDep
from app.core.queries import get_active
from app.reservations.service import parse_date_str, parse_time_str, reserved_table_ids
from app.restaurants.models import Restaurant
from app.tables import service
from app.tables.schemas import (
    FacilityCreate,
    FacilityResponse,
    FacilityUpdate,
    TableCreate,
    TableDetailResponse,
    TableResponse,
    TableUpdate,
)
from app.users.schemas import DeletedResponse

router = APIRouter(tags=["tables"])


@router.get("/api/restaurants/{restaurant_id}/facilities", response_model=list[FacilityResponse])
def list_facilities(restaurant_id: int, db: DbDep) -> list[FacilityResponse]:
    """List active zones/facilities for a restaurant (public diner endpoint)."""
    get_active(db, Restaurant, restaurant_id)
    return [FacilityResponse.model_validate(f) for f in service.list_facilities(db, restaurant_id)]


@router.post(
    "/api/restaurants/{restaurant_id}/facilities",
    response_model=FacilityResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_facility(
    restaurant_id: int,
    payload: FacilityCreate,
    db: DbDep,
    current_user: CurrentUserDep,
) -> FacilityResponse:
    """Create a restaurant zone/facility (requires tables.manage)."""
    restaurant = get_active(db, Restaurant, restaurant_id)
    require_privilege(db, current_user, restaurant.id, "tables.manage")
    return FacilityResponse.model_validate(service.create_facility(db, restaurant, payload))


@router.patch("/api/facilities/{facility_id}", response_model=FacilityResponse)
def update_facility(
    facility_id: int,
    payload: FacilityUpdate,
    db: DbDep,
    current_user: CurrentUserDep,
) -> FacilityResponse:
    """Update a restaurant zone/facility (requires tables.manage)."""
    facility = service.get_facility(db, facility_id)
    require_privilege(db, current_user, facility.restaurant_id, "tables.manage")
    return FacilityResponse.model_validate(service.update_facility(db, facility, payload))


@router.delete("/api/facilities/{facility_id}", response_model=DeletedResponse)
def delete_facility(
    facility_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> DeletedResponse:
    """Soft-delete a restaurant zone/facility (requires tables.manage)."""
    facility = service.get_facility(db, facility_id)
    require_privilege(db, current_user, facility.restaurant_id, "tables.manage")
    service.archive_facility(db, facility)
    return DeletedResponse()


@router.get(
    "/api/restaurants/{restaurant_id}/tables",
    response_model=list[TableResponse],
    response_model_exclude_none=True,
)
def list_tables(
    restaurant_id: int,
    db: DbDep,
    date: str | None = Query(default=None),
    time: str | None = Query(default=None),
    duration_minutes: int = Query(default=90, ge=30, le=480),
    exclude_reservation: int | None = Query(default=None),
) -> list[TableResponse]:
    """List tables of a restaurant with computed free/occupied status (public diner endpoint)."""
    get_active(db, Restaurant, restaurant_id)
    tables = service.list_tables(db, restaurant_id)
    occupied = service.occupied_table_ids(db, restaurant_id)

    reserved: set[int] | None = None
    if date and time:
        reserved = reserved_table_ids(
            db,
            [table.id for table in tables],
            parse_date_str(date),
            parse_time_str(time),
            duration_minutes=duration_minutes,
            exclude_id=exclude_reservation,
        )

    return [
        service.table_response(
            table,
            table.id in occupied,
            reserved=(table.id in reserved) if reserved is not None else None,
        )
        for table in tables
    ]


@router.post(
    "/api/restaurants/{restaurant_id}/tables",
    response_model=TableResponse,
    response_model_exclude_none=True,
    status_code=status.HTTP_201_CREATED,
)
def create_table(
    restaurant_id: int,
    payload: TableCreate,
    db: DbDep,
    current_user: CurrentUserDep,
) -> TableResponse:
    """Create a table (requires tables.manage)."""
    restaurant = get_active(db, Restaurant, restaurant_id)
    require_privilege(db, current_user, restaurant.id, "tables.manage")
    table = service.create_table(db, restaurant, payload)
    return service.table_response(table, False)


@router.get(
    "/api/tables/{table_id}",
    response_model=TableDetailResponse,
    response_model_exclude_none=True,
)
def get_table(
    table_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> TableDetailResponse:
    """Get table detail with pending bills and future reservations (requires active membership)."""
    table = service.get_table(db, table_id)
    require_restaurant_member(db, current_user, table.restaurant_id)
    return service.table_detail_response(db, table)


@router.patch(
    "/api/tables/{table_id}",
    response_model=TableDetailResponse,
    response_model_exclude_none=True,
)
def update_table(
    table_id: int,
    payload: TableUpdate,
    db: DbDep,
    current_user: CurrentUserDep,
) -> TableDetailResponse:
    """Update table details (requires tables.manage)."""
    table = service.get_table(db, table_id)
    require_privilege(db, current_user, table.restaurant_id, "tables.manage")
    updated = service.update_table(db, table, payload)
    return service.table_detail_response(db, updated)


@router.delete("/api/tables/{table_id}", response_model=DeletedResponse)
def delete_table(
    table_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> DeletedResponse:
    """Soft-delete a free table (requires tables.manage; 409 if occupied)."""
    table = service.get_table(db, table_id)
    require_privilege(db, current_user, table.restaurant_id, "tables.manage")
    service.archive_table(db, table)
    return DeletedResponse()
