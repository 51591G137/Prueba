"""Business rules for menu items and categories."""

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.billing.service import open_lines_query
from app.core.errors import ConflictError, NotFoundError
from app.core.queries import get_active
from app.core.utils import money, utcnow
from app.menu.models import Category, Item, ItemCategory
from app.menu.schemas import CategoryCreate, CategoryUpdate, ItemCreate, ItemResponse, ItemUpdate
from app.orders.models import OrderItem
from app.restaurants.models import Restaurant

NAME_TAKEN = "Ya hay un plato con ese nombre en el menú."
CATEGORY_NAME_TAKEN = "Ya hay una categoría con ese nombre en el menú."


def _item_category_map(db: Session, item_ids: list[int]) -> dict[int, list[int]]:
    if not item_ids:
        return {}
    rows = db.execute(
        sa.select(ItemCategory.item_id, ItemCategory.category_id)
        .join(Category, Category.id == ItemCategory.category_id)
        .where(ItemCategory.item_id.in_(item_ids), Category.deleted_at.is_(None))
        .order_by(ItemCategory.position, ItemCategory.category_id)
    ).all()
    mapping: dict[int, list[int]] = {}
    for iid, cid in rows:
        mapping.setdefault(int(iid), []).append(int(cid))
    return mapping


def item_response(db: Session, item: Item, category_ids: list[int] | None = None) -> ItemResponse:
    """Convert an Item ORM instance to ItemResponse."""
    if category_ids is None:
        category_ids = _item_category_map(db, [item.id]).get(item.id, [])
    return ItemResponse(
        id=item.id,
        restaurant_id=item.restaurant_id,
        name=item.name,
        description=item.description,
        price=item.price,
        tax_rate=money(item.tax_rate),
        necesita_cocina=item.necesita_cocina,
        imagen_url=item.imagen_url,
        active=item.active,
        archived=item.deleted_at is not None,
        category_ids=category_ids,
    )


def get_item(db: Session, item_id: int) -> Item:
    """Fetch an active menu item belonging to an active restaurant."""
    item = get_active(db, Item, item_id)
    get_active(db, Restaurant, item.restaurant_id)
    return item


def get_category(db: Session, category_id: int) -> Category:
    """Fetch an active category belonging to an active restaurant."""
    category = get_active(db, Category, category_id)
    get_active(db, Restaurant, category.restaurant_id)
    return category


def list_menu(db: Session, restaurant_id: int, archived: bool = False) -> list[ItemResponse]:
    """List active or archived menu items for a restaurant."""
    condition = Item.deleted_at.isnot(None) if archived else Item.deleted_at.is_(None)
    items = list(db.scalars(sa.select(Item).where(Item.restaurant_id == restaurant_id, condition).order_by(Item.id)))
    cat_map = _item_category_map(db, [item.id for item in items])
    return [item_response(db, item, cat_map.get(item.id, [])) for item in items]


def list_categories(db: Session, restaurant_id: int, visible_only: bool = False) -> list[Category]:
    """List active categories for a restaurant ordered by position and ID."""
    stmt = sa.select(Category).where(
        Category.restaurant_id == restaurant_id,
        Category.deleted_at.is_(None),
    )
    if visible_only:
        stmt = stmt.where(Category.active.is_(True), Category.visible_menu.is_(True))
    return list(db.scalars(stmt.order_by(Category.position, Category.id)))


def _check_name_free(db: Session, restaurant_id: int, name: str, exclude_id: int | None = None) -> None:
    active_items = db.scalars(sa.select(Item).where(Item.restaurant_id == restaurant_id, Item.deleted_at.is_(None)))
    for other in active_items:
        if other.id != exclude_id and other.name.casefold() == name.casefold():
            raise ConflictError(NAME_TAKEN)


def _check_category_name_free(db: Session, restaurant_id: int, name: str, exclude_id: int | None = None) -> None:
    for other in list_categories(db, restaurant_id):
        if other.id != exclude_id and other.name.casefold() == name.casefold():
            raise ConflictError(CATEGORY_NAME_TAKEN)


def _sync_item_categories(db: Session, item: Item, category_ids: list[int]) -> None:
    unique_ids = list(dict.fromkeys(category_ids))
    if unique_ids:
        valid = set(
            db.scalars(
                sa.select(Category.id).where(
                    Category.id.in_(unique_ids),
                    Category.restaurant_id == item.restaurant_id,
                    Category.deleted_at.is_(None),
                )
            )
        )
        if len(valid) != len(unique_ids):
            raise NotFoundError("Alguna categoría no existe en este restaurante.")
    db.execute(sa.delete(ItemCategory).where(ItemCategory.item_id == item.id))
    for pos, cid in enumerate(unique_ids):
        db.add(ItemCategory(category_id=cid, item_id=item.id, position=pos))


def _commit_with_conflict(db: Session, message: str) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(message) from exc


def create_category(db: Session, restaurant: Restaurant, payload: CategoryCreate) -> Category:
    """Create a menu category."""
    _check_category_name_free(db, restaurant.id, payload.name)
    category = Category(
        restaurant_id=restaurant.id,
        name=payload.name,
        position=payload.position,
        active=payload.active,
        visible_menu=payload.visible_menu,
    )
    db.add(category)
    _commit_with_conflict(db, CATEGORY_NAME_TAKEN)
    return category


def update_category(db: Session, category: Category, payload: CategoryUpdate) -> Category:
    """Update a menu category."""
    fields = payload.model_fields_set
    if "name" in fields and payload.name is not None:
        _check_category_name_free(db, category.restaurant_id, payload.name, exclude_id=category.id)
        category.name = payload.name
    if "position" in fields and payload.position is not None:
        category.position = payload.position
    if "active" in fields and payload.active is not None:
        category.active = payload.active
    if "visible_menu" in fields and payload.visible_menu is not None:
        category.visible_menu = payload.visible_menu
    _commit_with_conflict(db, CATEGORY_NAME_TAKEN)
    return category


def archive_category(db: Session, category: Category) -> None:
    """Soft-delete a menu category and remove its item link rows."""
    db.execute(sa.delete(ItemCategory).where(ItemCategory.category_id == category.id))
    category.deleted_at = utcnow()
    db.commit()


def create_item(db: Session, restaurant: Restaurant, payload: ItemCreate) -> Item:
    """Create a menu item and optional category assignments."""
    _check_name_free(db, restaurant.id, payload.name)
    item = Item(
        restaurant_id=restaurant.id,
        name=payload.name,
        description=payload.description,
        price=payload.price,
        tax_rate=payload.tax_rate,
        necesita_cocina=payload.necesita_cocina,
        imagen_url=payload.imagen_url,
        active=payload.active,
    )
    db.add(item)
    db.flush()
    if payload.category_ids:
        _sync_item_categories(db, item, payload.category_ids)
    _commit_with_conflict(db, NAME_TAKEN)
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
    if "tax_rate" in fields and payload.tax_rate is not None:
        item.tax_rate = payload.tax_rate
    if "necesita_cocina" in fields and payload.necesita_cocina is not None:
        item.necesita_cocina = payload.necesita_cocina
    if "imagen_url" in fields:
        item.imagen_url = payload.imagen_url
    if "active" in fields and payload.active is not None:
        item.active = payload.active
    if "category_ids" in fields and payload.category_ids is not None:
        _sync_item_categories(db, item, payload.category_ids)
    _commit_with_conflict(db, NAME_TAKEN)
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
    _commit_with_conflict(db, NAME_TAKEN)
    return item


def get_archived_item(db: Session, item_id: int) -> Item:
    """Fetch an archived menu item from an active restaurant or raise 404."""
    item = db.get(Item, item_id)
    restaurant = db.get(Restaurant, item.restaurant_id) if item else None
    if item is None or item.deleted_at is None or restaurant is None or restaurant.deleted_at is not None:
        raise NotFoundError("No encontrado.")
    return item
