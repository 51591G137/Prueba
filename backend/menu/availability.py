"""Cuándo se puede pedir un plato.

Un plato se puede pedir si está activo (disponible ahora) y, cuando está en categorías, al menos una de ellas
(sin archivar) está activa: marcar una categoría como no disponible (agotada) avisa de que todo lo que solo está en
ella se ha acabado. Los horarios de la carta no cuentan aquí: el personal puede pedir un plato fuera de su horario."""
from ..core.extensions import db
from .models import Category, ItemCategory


def category_ids_by_item(item_ids):
    """{id del plato: [ids de sus categorías sin archivar]}"""
    if not item_ids:
        return {}
    rows = (
        db.session.query(ItemCategory.item_id, ItemCategory.category_id)
        .join(Category, Category.id == ItemCategory.category_id)
        .filter(ItemCategory.item_id.in_(list(item_ids)), Category.deleted_at.is_(None))
        .order_by(Category.position, Category.name)
    )
    result = {}
    for item_id, category_id in rows:
        result.setdefault(item_id, []).append(category_id)
    return result


def unavailable_by_category(item_ids):
    """Ids de los platos que están en categorías (sin archivar) y en ninguna de ellas disponible."""
    if not item_ids:
        return set()
    active = {
        item_id
        for (item_id,) in db.session.query(ItemCategory.item_id)
        .join(Category, Category.id == ItemCategory.category_id)
        .filter(ItemCategory.item_id.in_(list(item_ids)), Category.deleted_at.is_(None), Category.active.is_(True))
    }
    return set(category_ids_by_item(item_ids)) - active


def availability(items):
    """{id del plato: ¿se puede pedir ahora?}"""
    ids = [item.id for item in items]
    blocked = unavailable_by_category(ids)
    return {item.id: bool(item.active) and item.id not in blocked for item in items}
