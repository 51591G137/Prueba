"""Business rules for menu items."""

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.billing.service import open_lines_query
from app.core.errors import ConflictError, NotFoundError
from app.core.queries import get_active
from app.core.utils import utcnow
from app.menu.models import Item
from app.menu.schemas import ItemCreate, ItemResponse, ItemUpdate
from app.orders.models import OrderItem
from app.restaurants.models import Restaurant

NAME_TAKEN = "Ya hay un plato con ese nombre en el menú."


def item_response(item: Item) -> ItemResponse:
    """Convert an Item ORM instance to ItemResponse."""
    return ItemResponse(
        id=item.id,
        restaurant_id=item.restaurant_id,
        name=item.name,
        description=item.description,
        price=item.price,
        active=item.active,
        archived=item.deleted_at is not None,
    )


def get_item(db: Session, item_id: int) -> Item:
    """Fetch an active menu item belonging to an active restaurant."""
    item = get_active(db, Item, item_id)
    get_active(db, Restaurant, item.restaurant_id)
    return item


def list_menu(db: Session, restaurant_id: int, archived: bool = False) -> list[Item]:
    """List active or archived menu items for a restaurant."""
    condition = Item.deleted_at.isnot(None) if archived else Item.deleted_at.is_(None)
    return list(db.scalars(sa.select(Item).where(Item.restaurant_id == restaurant_id, condition).order_by(Item.id)))


def _check_name_free(db: Session, restaurant_id: int, name: str, exclude_id: int | None = None) -> None:
    for other in list_menu(db, restaurant_id, archived=False):
        if other.id != exclude_id and other.name.casefold() == name.casefold():
            raise ConflictError(NAME_TAKEN)


def _commit_item(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(NAME_TAKEN) from exc


def create_item(db: Session, restaurant: Restaurant, payload: ItemCreate) -> Item:
    """Create a menu item."""
    _check_name_free(db, restaurant.id, payload.name)
    item = Item(
        restaurant_id=restaurant.id,
        name=payload.name,
        description=payload.description,
        price=payload.price,
        active=payload.active,
    )
    db.add(item)
    _commit_item(db)
    return item


def update_item(db: Session, item: Item, payload: ItemUpdate) -> Item:
    """Update menu item attributes without affecting existing order/bill snapshots."""
    fields = payload.model_fields_set
    if "name" in fields and payload.name is not None:
        _check_name_free(db, item.restaurant_id, payload.name, exclude_id=item.id)
        item.name = payload.name
    if "description" in fields:
        item.description = payload.description
    if "price" in fields and payload.price is not None:
        item.price = payload.price
    if "active" in fields and payload.active is not None:
        item.active = payload.active
    _commit_item(db)
    return item


def archive_item(db: Session, item: Item) -> None:
    """Soft-delete a menu item unless it has unpaid open order lines."""
    pending = db.scalar(
        open_lines_query().where(OrderItem.item_id == item.id).with_only_columns(sa.func.count(OrderItem.id))
    )
    if pending:
        raise ConflictError(
            f"Este plato está en {pending} plato(s) de comandas sin cobrar. Cóbralos o cancélalos antes de retirarlo."
        )
    item.deleted_at = utcnow()
    db.commit()


def restore_item(db: Session, item: Item) -> Item:
    """Restore an archived menu item if no active item shares its name."""
    _check_name_free(db, item.restaurant_id, item.name)
    item.deleted_at = None
    _commit_item(db)
    return item


def get_archived_item(db: Session, item_id: int) -> Item:
    """Fetch an archived menu item from an active restaurant or raise 404."""
    item = db.get(Item, item_id)
    restaurant = db.get(Restaurant, item.restaurant_id) if item else None
    if item is None or item.deleted_at is None or restaurant is None or restaurant.deleted_at is not None:
        raise NotFoundError("No encontrado.")
    return item
