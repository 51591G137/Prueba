"""Categorías de la carta, sus horarios de visibilidad y la carta que ven los clientes.

Tres cosas distintas (ver docs/schema.dbml): archivada = retirada para siempre; active = disponible ahora o agotada;
visible_menu = se enseña o no en la carta. Visibilidad efectiva en la carta = sin archivar, visible_menu y dentro de
su horario (una categoría sin horarios se enseña siempre)."""
from sqlalchemy.exc import IntegrityError

from ..core.errors import ApiError
from ..core.extensions import db
from ..core.queries import get_active
from ..core.utils import utcnow
from ..core.validation import bool_field, int_field, parse_time, text_field
from ..menu.availability import category_ids_by_item
from ..menu.models import Category, Item, ItemCategory, MenuSchedule
from ..reservations.service import local_now
from ..restaurants.models import Restaurant

NAME_TAKEN = "Ya hay una categoría con ese nombre."
WEEKDAYS = range(7)  # 0 = lunes ... 6 = domingo


def get_category(category_id):
    category = get_active(Category, category_id)
    get_active(Restaurant, category.restaurant_id)
    return category


# --- Horarios --------------------------------------------------------------------------------------------------------


def days_to_mask(days):
    if not isinstance(days, list) or not days:
        raise ApiError("Elige al menos un día de la semana.")
    mask = 0
    for day in days:
        if isinstance(day, bool) or not isinstance(day, int) or day not in WEEKDAYS:
            raise ApiError("Los días van del 0 (lunes) al 6 (domingo).")
        mask |= 1 << day
    return mask


def mask_to_days(mask):
    return [day for day in WEEKDAYS if mask & (1 << day)]


def _hhmm(value):
    return value.strftime("%H:%M") if value is not None else None


def schedule_json(schedule):
    return {"id": schedule.id, "days": mask_to_days(schedule.days), "starts_at": _hhmm(schedule.starts_at), "ends_at": _hhmm(schedule.ends_at)}


def schedule_matches(schedule, weekday, now):
    return (
        bool(schedule.days & (1 << weekday))
        and (schedule.starts_at is None or now >= schedule.starts_at)
        and (schedule.ends_at is None or now < schedule.ends_at)
    )


def _time_or_none(value):
    return parse_time(value) if value not in (None, "") else None


def set_schedules(category, data):
    """Reemplaza los horarios de la categoría (data['schedules'] = [{days, starts_at?, ends_at?}]). Vacío = siempre."""
    raw = data.get("schedules")
    if not isinstance(raw, list):
        raise ApiError("Los horarios deben ser una lista (vacía si la categoría se enseña siempre).")
    if len(raw) > 20:
        raise ApiError("Demasiados horarios (máximo 20).")
    new = []
    for entry in raw:
        if not isinstance(entry, dict):
            raise ApiError("Cada horario debe indicar días y, si quieres, horas.")
        starts, ends = _time_or_none(entry.get("starts_at")), _time_or_none(entry.get("ends_at"))
        if starts is not None and ends is not None and starts >= ends:
            raise ApiError("La hora de inicio debe ser anterior a la de fin.")
        new.append(MenuSchedule(category_id=category.id, days=days_to_mask(entry.get("days")), starts_at=starts, ends_at=ends))
    MenuSchedule.query.filter_by(category_id=category.id).delete()
    db.session.add_all(new)
    db.session.commit()
    return category


def _schedules_by_category(category_ids):
    result = {}
    if category_ids:
        for schedule in MenuSchedule.query.filter(MenuSchedule.category_id.in_(list(category_ids))).order_by(MenuSchedule.id):
            result.setdefault(schedule.category_id, []).append(schedule)
    return result


def visible_in_menu(category, schedules, weekday, now):
    return (
        category.deleted_at is None
        and category.visible_menu
        and (not schedules or any(schedule_matches(s, weekday, now) for s in schedules))
    )


# --- Categorías -------------------------------------------------------------------------------------------------------


def category_json(category, item_ids=(), schedules=(), visible_now=None):
    return {
        "id": category.id,
        "restaurant_id": category.restaurant_id,
        "name": category.name,
        "position": category.position,
        "active": category.active,
        "visible_menu": category.visible_menu,
        "archived": category.deleted_at is not None,
        "item_ids": list(item_ids),
        "schedules": [schedule_json(s) for s in schedules],
        "visible_now": visible_now,
    }


def _links_by_category(category_ids):
    result = {}
    if category_ids:
        rows = (
            db.session.query(ItemCategory.category_id, ItemCategory.item_id)
            .join(Item, Item.id == ItemCategory.item_id)
            .filter(ItemCategory.category_id.in_(list(category_ids)), Item.deleted_at.is_(None))
            .order_by(ItemCategory.position, Item.name)
        )
        for category_id, item_id in rows:
            result.setdefault(category_id, []).append(item_id)
    return result


def categories_json(restaurant, categories):
    ids = [c.id for c in categories]
    links, schedules = _links_by_category(ids), _schedules_by_category(ids)
    day, now = local_now(restaurant)
    return [
        category_json(c, links.get(c.id, ()), schedules.get(c.id, ()), visible_in_menu(c, schedules.get(c.id, ()), day.weekday(), now))
        for c in categories
    ]


def list_categories(restaurant, archived=False):
    condition = Category.deleted_at.isnot(None) if archived else Category.deleted_at.is_(None)
    categories = Category.query.filter(Category.restaurant_id == restaurant.id, condition).order_by(Category.position, Category.name).all()
    return categories_json(restaurant, categories)


def _check_name_free(restaurant_id, name, exclude_id=None):
    others = Category.query.filter(Category.restaurant_id == restaurant_id, Category.deleted_at.is_(None))
    if any(c.id != exclude_id and c.name.casefold() == name.casefold() for c in others):
        raise ApiError(NAME_TAKEN, 409)


def _commit():
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ApiError(NAME_TAKEN, 409)


def create_category(restaurant, data):
    name = text_field(data, "name", "El nombre de la categoría", 80)
    _check_name_free(restaurant.id, name)
    category = Category(
        restaurant_id=restaurant.id,
        name=name,
        position=int_field(data, "position", "El orden", 0, 9999) if "position" in data else 0,
        active=bool_field(data, "active", "Disponible") if "active" in data else True,
        visible_menu=bool_field(data, "visible_menu", "Visible en la carta") if "visible_menu" in data else True,
    )
    db.session.add(category)
    _commit()
    if "schedules" in data:
        set_schedules(category, data)
    return category


def update_category(category, data):
    if "name" in data:
        name = text_field(data, "name", "El nombre de la categoría", 80)
        _check_name_free(category.restaurant_id, name, exclude_id=category.id)
        category.name = name
    if "position" in data:
        category.position = int_field(data, "position", "El orden", 0, 9999)
    if "active" in data:
        category.active = bool_field(data, "active", "Disponible")
    if "visible_menu" in data:
        category.visible_menu = bool_field(data, "visible_menu", "Visible en la carta")
    _commit()
    return category


def archive_category(category):
    """Retirar la categoría: se archiva (los platos no se tocan y sus enlaces se conservan por si se restaura)."""
    category.deleted_at = utcnow()
    db.session.commit()


def restore_category(category_id):
    category = db.session.get(Category, category_id)
    restaurant = db.session.get(Restaurant, category.restaurant_id) if category else None
    if category is None or category.deleted_at is None or restaurant.deleted_at is not None:
        raise ApiError("No encontrado.", 404)
    _check_name_free(category.restaurant_id, category.name)
    category.deleted_at = None
    _commit()
    return category


# --- Platos en categorías ---------------------------------------------------------------------------------------------


def set_item_categories(item, data):
    """Reemplaza las categorías de un plato. data['categories'] = lista de ids o de {category_id, position?, visible_menu?}.
    Los enlaces son puros: los que se quitan se borran de verdad (el plato y la categoría no se tocan)."""
    raw = data.get("categories")
    if not isinstance(raw, list):
        raise ApiError("Las categorías deben ser una lista (vacía si el plato no está en ninguna).")
    wanted = {}
    for entry in raw:
        spec = entry if isinstance(entry, dict) else {"category_id": entry}
        category_id = int_field(spec, "category_id", "La categoría", 1, 2**31 - 1)
        wanted[category_id] = spec
    valid = {
        c.id
        for c in Category.query.filter(Category.id.in_(list(wanted)), Category.restaurant_id == item.restaurant_id, Category.deleted_at.is_(None))
    }
    if set(wanted) - valid:
        raise ApiError("Alguna categoría no existe en este restaurante.", 404)
    existing = {link.category_id: link for link in ItemCategory.query.filter_by(item_id=item.id)}
    for category_id, link in existing.items():
        if category_id not in wanted:
            db.session.delete(link)
    for category_id, spec in wanted.items():
        link = existing.get(category_id) or ItemCategory(item_id=item.id, category_id=category_id)
        if "position" in spec:
            link.position = int_field(spec, "position", "El orden", 0, 9999)
        if "visible_menu" in spec:
            link.visible_menu = bool_field(spec, "visible_menu", "Visible en la carta")
        db.session.add(link)
    db.session.commit()
    return item


# --- La carta que ven los clientes ----------------------------------------------------------------------------------


def _public_item(item, available):
    return {"id": item.id, "name": item.name, "description": item.description, "price": float(item.price), "available": available}


def sections(restaurant):
    """La carta de ahora (hora local del restaurante): categorías visibles con sus platos y, al final, los platos que no
    están en ninguna categoría. Un plato agotado, o en una categoría agotada, se enseña como no disponible."""
    day, now = local_now(restaurant)
    categories = Category.query.filter(Category.restaurant_id == restaurant.id, Category.deleted_at.is_(None)).order_by(Category.position, Category.name).all()
    schedules = _schedules_by_category([c.id for c in categories])
    shown = [c for c in categories if visible_in_menu(c, schedules.get(c.id, ()), day.weekday(), now)]
    rows = (
        db.session.query(ItemCategory.category_id, ItemCategory.visible_menu, Item)
        .join(Item, Item.id == ItemCategory.item_id)
        .filter(ItemCategory.category_id.in_([c.id for c in shown] or [0]), Item.deleted_at.is_(None))
        .order_by(ItemCategory.position, Item.name)
    )
    items_of = {}
    for category_id, link_visible, item in rows:
        if link_visible:
            items_of.setdefault(category_id, []).append(item)
    result = [
        {
            "id": c.id,
            "name": c.name,
            "available": c.active,
            "items": [_public_item(item, bool(item.active) and c.active) for item in items_of.get(c.id, [])],
        }
        for c in shown
    ]
    result = [section for section in result if section["items"]]
    # Platos sin ninguna categoría (sin archivar): siempre se enseñan, al final
    all_items = Item.query.filter(Item.restaurant_id == restaurant.id, Item.deleted_at.is_(None)).order_by(Item.id).all()
    categorised = category_ids_by_item([i.id for i in all_items])
    loose = [i for i in all_items if i.id not in categorised]
    if loose:
        result.append({"id": None, "name": "Otros" if result else None, "available": True, "items": [_public_item(i, bool(i.active)) for i in loose]})
    return {"sections": result, "timezone": restaurant.timezone}
