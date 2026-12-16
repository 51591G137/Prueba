"""Business rules for menu items, categories, visibility schedules, availability, and diner sections."""

from datetime import datetime, time

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.billing.service import open_lines_query
from app.core.errors import ConflictError, NotFoundError
from app.core.queries import get_active
from app.core.utils import money, utcnow
from app.menu.models import Category, Item, ItemCategory, MenuSchedule
from app.menu.schemas import (
    CategoryCreate,
    CategoryResponse,
    CategoryUpdate,
    ItemCategorySpec,
    ItemCreate,
    ItemResponse,
    ItemUpdate,
    MenuScheduleInput,
    MenuScheduleResponse,
    MenuSectionItemResponse,
    MenuSectionResponse,
    MenuSectionsResponse,
)
from app.orders.models import OrderItem
from app.reservations.service import local_now
from app.restaurants.models import Restaurant

NAME_TAKEN = "Ya hay un plato con ese nombre en el menú."
CATEGORY_NAME_TAKEN = "Ya hay una categoría con ese nombre en el menú."
WEEKDAYS = range(7)


def days_to_mask(days: list[int]) -> int:
    """Convert weekday indices (0=Monday..6=Sunday) into a 7-bit integer mask."""
    mask = 0
    for day in days:
        mask |= 1 << day
    return mask


def mask_to_days(mask: int) -> list[int]:
    """Convert a 7-bit weekday mask into sorted weekday indices (0..6)."""
    return [day for day in WEEKDAYS if mask & (1 << day)]


def _parse_time_str(value: str | None) -> time | None:
    if value is None:
        return None
    return datetime.strptime(value, "%H:%M").time()


def _schedule_response(schedule: MenuSchedule) -> MenuScheduleResponse:
    return MenuScheduleResponse(
        id=schedule.id,
        days=mask_to_days(schedule.days),
        starts_at=schedule.starts_at.strftime("%H:%M") if schedule.starts_at is not None else None,
        ends_at=schedule.ends_at.strftime("%H:%M") if schedule.ends_at is not None else None,
    )


def schedule_matches(schedule: MenuSchedule, weekday: int, now_time: time) -> bool:
    """Return True if weekday and local time fall inside the schedule window [starts_at, ends_at)."""
    return (
        bool(schedule.days & (1 << weekday))
        and (schedule.starts_at is None or now_time >= schedule.starts_at)
        and (schedule.ends_at is None or now_time < schedule.ends_at)
    )


def visible_in_menu(
    category: Category,
    schedules: list[MenuSchedule],
    weekday: int,
    now_time: time,
) -> bool:
    """Return True when a category is active-in-menu and within its schedule (or unscheduled)."""
    return (
        category.deleted_at is None
        and category.visible_menu
        and (not schedules or any(schedule_matches(s, weekday, now_time) for s in schedules))
    )


def _item_category_map(db: Session, item_ids: list[int]) -> dict[int, list[int]]:
    if not item_ids:
        return {}
    rows = db.execute(
        sa.select(ItemCategory.item_id, ItemCategory.category_id)
        .join(Category, Category.id == ItemCategory.category_id)
        .where(ItemCategory.item_id.in_(item_ids), Category.deleted_at.is_(None))
        .order_by(Category.position, Category.name)
    ).all()
    mapping: dict[int, list[int]] = {}
    for iid, cid in rows:
        mapping.setdefault(int(iid), []).append(int(cid))
    return mapping


def unavailable_by_category(db: Session, item_ids: list[int]) -> set[int]:
    """Return IDs of items belonging to >=1 active-record category where all linked categories are active=False."""
    if not item_ids:
        return set()
    categorised = set(
        db.scalars(
            sa.select(ItemCategory.item_id)
            .join(Category, Category.id == ItemCategory.category_id)
            .where(ItemCategory.item_id.in_(item_ids), Category.deleted_at.is_(None))
        )
    )
    if not categorised:
        return set()
    available_in_cat = set(
        db.scalars(
            sa.select(ItemCategory.item_id)
            .join(Category, Category.id == ItemCategory.category_id)
            .where(
                ItemCategory.item_id.in_(list(categorised)),
                Category.deleted_at.is_(None),
                Category.active.is_(True),
            )
        )
    )
    return categorised - available_in_cat


def item_availability(db: Session, items: list[Item]) -> dict[int, bool]:
    """Compute effective orderable availability for a batch of items."""
    blocked = unavailable_by_category(db, [item.id for item in items])
    return {item.id: bool(item.active) and item.id not in blocked for item in items}


def item_response(
    db: Session,
    item: Item,
    category_ids: list[int] | None = None,
    available: bool | None = None,
) -> ItemResponse:
    """Convert an Item ORM instance to ItemResponse."""
    if category_ids is None:
        category_ids = _item_category_map(db, [item.id]).get(item.id, [])
    if available is None:
        available = item_availability(db, [item])[item.id]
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
        available=available,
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


def get_archived_category(db: Session, category_id: int) -> Category:
    """Fetch an archived category belonging to an active restaurant or raise 404."""
    category = db.get(Category, category_id)
    restaurant = db.get(Restaurant, category.restaurant_id) if category else None
    if category is None or category.deleted_at is None or restaurant is None or restaurant.deleted_at is not None:
        raise NotFoundError("No encontrado.")
    return category


def list_menu(db: Session, restaurant_id: int, archived: bool = False) -> list[ItemResponse]:
    """List active or archived menu items for a restaurant."""
    condition = Item.deleted_at.isnot(None) if archived else Item.deleted_at.is_(None)
    items = list(db.scalars(sa.select(Item).where(Item.restaurant_id == restaurant_id, condition).order_by(Item.id)))
    cat_map = _item_category_map(db, [item.id for item in items])
    avail_map = item_availability(db, items)
    return [item_response(db, item, cat_map.get(item.id, []), avail_map[item.id]) for item in items]


def _schedules_by_category(db: Session, category_ids: list[int]) -> dict[int, list[MenuSchedule]]:
    if not category_ids:
        return {}
    rows = db.scalars(
        sa.select(MenuSchedule).where(MenuSchedule.category_id.in_(category_ids)).order_by(MenuSchedule.id)
    )
    mapping: dict[int, list[MenuSchedule]] = {}
    for schedule in rows:
        mapping.setdefault(schedule.category_id, []).append(schedule)
    return mapping


def _items_by_category(db: Session, category_ids: list[int]) -> dict[int, list[int]]:
    if not category_ids:
        return {}
    rows = db.execute(
        sa.select(ItemCategory.category_id, ItemCategory.item_id)
        .join(Item, Item.id == ItemCategory.item_id)
        .where(ItemCategory.category_id.in_(category_ids), Item.deleted_at.is_(None))
        .order_by(ItemCategory.position, Item.name)
    ).all()
    mapping: dict[int, list[int]] = {}
    for cid, iid in rows:
        mapping.setdefault(int(cid), []).append(int(iid))
    return mapping


def categories_response(db: Session, restaurant: Restaurant, categories: list[Category]) -> list[CategoryResponse]:
    """Serialize categories with item_ids, schedules, archived flag, and local visible_now."""
    cids = [c.id for c in categories]
    links = _items_by_category(db, cids)
    schedules_map = _schedules_by_category(db, cids)
    day, now_time = local_now(restaurant)
    weekday = day.weekday()
    return [
        CategoryResponse(
            id=c.id,
            restaurant_id=c.restaurant_id,
            name=c.name,
            position=c.position,
            active=c.active,
            visible_menu=c.visible_menu,
            archived=c.deleted_at is not None,
            item_ids=links.get(c.id, []),
            schedules=[_schedule_response(s) for s in schedules_map.get(c.id, [])],
            visible_now=visible_in_menu(c, schedules_map.get(c.id, []), weekday, now_time),
        )
        for c in categories
    ]


def category_response(db: Session, restaurant: Restaurant, category: Category) -> CategoryResponse:
    """Serialize a single Category."""
    return categories_response(db, restaurant, [category])[0]


def list_categories(
    db: Session,
    restaurant_id: int,
    *,
    archived: bool = False,
    visible_only: bool = False,
) -> list[Category]:
    """List active or archived categories for a restaurant ordered by position and name."""
    condition = Category.deleted_at.isnot(None) if archived else Category.deleted_at.is_(None)
    stmt = sa.select(Category).where(Category.restaurant_id == restaurant_id, condition)
    if visible_only and not archived:
        stmt = stmt.where(Category.active.is_(True), Category.visible_menu.is_(True))
    return list(db.scalars(stmt.order_by(Category.position, Category.name)))


def _check_name_free(db: Session, restaurant_id: int, name: str, exclude_id: int | None = None) -> None:
    active_items = db.scalars(sa.select(Item).where(Item.restaurant_id == restaurant_id, Item.deleted_at.is_(None)))
    for other in active_items:
        if other.id != exclude_id and other.name.casefold() == name.casefold():
            raise ConflictError(NAME_TAKEN)


def _check_category_name_free(db: Session, restaurant_id: int, name: str, exclude_id: int | None = None) -> None:
    for other in list_categories(db, restaurant_id):
        if other.id != exclude_id and other.name.casefold() == name.casefold():
            raise ConflictError(CATEGORY_NAME_TAKEN)


def _sync_item_categories(db: Session, item: Item, entries: list[int | ItemCategorySpec]) -> None:
    wanted: dict[int, ItemCategorySpec] = {}
    for entry in entries:
        spec = entry if isinstance(entry, ItemCategorySpec) else ItemCategorySpec(category_id=entry)
        wanted[spec.category_id] = spec

    if wanted:
        valid = set(
            db.scalars(
                sa.select(Category.id).where(
                    Category.id.in_(list(wanted)),
                    Category.restaurant_id == item.restaurant_id,
                    Category.deleted_at.is_(None),
                )
            )
        )
        if set(wanted) - valid:
            raise NotFoundError("Alguna categoría no existe en este restaurante.")

    existing = {
        link.category_id: link for link in db.scalars(sa.select(ItemCategory).where(ItemCategory.item_id == item.id))
    }
    for cid, link in existing.items():
        if cid not in wanted:
            db.delete(link)
    for cid, spec in wanted.items():
        existing_link = existing.get(cid)
        if existing_link is None:
            db.add(
                ItemCategory(
                    category_id=cid,
                    item_id=item.id,
                    position=spec.position if spec.position is not None else 0,
                    visible_menu=spec.visible_menu if spec.visible_menu is not None else True,
                )
            )
        else:
            if spec.position is not None:
                existing_link.position = spec.position
            if spec.visible_menu is not None:
                existing_link.visible_menu = spec.visible_menu


def set_item_categories(db: Session, item: Item, entries: list[int | ItemCategorySpec]) -> Item:
    """Replace a dish's category assignments while preserving kept link attributes."""
    _sync_item_categories(db, item, entries)
    db.commit()
    return item


def _commit_with_conflict(db: Session, message: str) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(message) from exc


def set_category_schedules(
    db: Session,
    category: Category,
    schedules: list[MenuScheduleInput],
) -> Category:
    """Atomically replace all visibility schedule windows for a category."""
    db.execute(sa.delete(MenuSchedule).where(MenuSchedule.category_id == category.id))
    for entry in schedules:
        db.add(
            MenuSchedule(
                category_id=category.id,
                days=days_to_mask(entry.days),
                starts_at=_parse_time_str(entry.starts_at),
                ends_at=_parse_time_str(entry.ends_at),
            )
        )
    db.commit()
    return category


def create_category(db: Session, restaurant: Restaurant, payload: CategoryCreate) -> Category:
    """Create a menu category and optional initial visibility schedules."""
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
    if payload.schedules is not None:
        set_category_schedules(db, category, payload.schedules)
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
    """Soft-delete a menu category, preserving ItemCategory links for restoration."""
    category.deleted_at = utcnow()
    db.commit()


def restore_category(db: Session, category: Category) -> Category:
    """Restore an archived menu category if no active category shares its name."""
    _check_category_name_free(db, category.restaurant_id, category.name)
    category.deleted_at = None
    _commit_with_conflict(db, CATEGORY_NAME_TAKEN)
    return category


def menu_sections(db: Session, restaurant: Restaurant) -> MenuSectionsResponse:
    """Build the time-aware public diner menu grouped by visible sections and 'Otros'."""
    day, now_time = local_now(restaurant)
    weekday = day.weekday()
    categories = list_categories(db, restaurant.id)
    schedules_map = _schedules_by_category(db, [c.id for c in categories])
    shown = [c for c in categories if visible_in_menu(c, schedules_map.get(c.id, []), weekday, now_time)]

    items_by_cat: dict[int, list[Item]] = {}
    if shown:
        rows = db.execute(
            sa.select(ItemCategory.category_id, Item)
            .join(Item, Item.id == ItemCategory.item_id)
            .where(
                ItemCategory.category_id.in_([c.id for c in shown]),
                ItemCategory.visible_menu.is_(True),
                Item.deleted_at.is_(None),
            )
            .order_by(ItemCategory.position, Item.name)
        ).all()
        for cid, item in rows:
            items_by_cat.setdefault(int(cid), []).append(item)

    sections: list[MenuSectionResponse] = []
    for cat in shown:
        cat_items = items_by_cat.get(cat.id, [])
        if not cat_items:
            continue
        sections.append(
            MenuSectionResponse(
                id=cat.id,
                name=cat.name,
                available=cat.active,
                items=[
                    MenuSectionItemResponse(
                        id=item.id,
                        name=item.name,
                        description=item.description,
                        price=item.price,
                        tax_rate=money(item.tax_rate),
                        imagen_url=item.imagen_url,
                        available=bool(item.active) and cat.active,
                    )
                    for item in cat_items
                ],
            )
        )

    all_items = list(
        db.scalars(
            sa.select(Item).where(Item.restaurant_id == restaurant.id, Item.deleted_at.is_(None)).order_by(Item.id)
        )
    )
    categorised = _item_category_map(db, [item.id for item in all_items])
    loose = [item for item in all_items if item.id not in categorised]
    if loose:
        sections.append(
            MenuSectionResponse(
                id=None,
                name="Otros" if sections else None,
                available=True,
                items=[
                    MenuSectionItemResponse(
                        id=item.id,
                        name=item.name,
                        description=item.description,
                        price=item.price,
                        tax_rate=money(item.tax_rate),
                        imagen_url=item.imagen_url,
                        available=bool(item.active),
                    )
                    for item in loose
                ],
            )
        )
    return MenuSectionsResponse(sections=sections, timezone=restaurant.timezone)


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
        _sync_item_categories(db, item, list(payload.category_ids))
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
        _sync_item_categories(db, item, list(payload.category_ids))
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
