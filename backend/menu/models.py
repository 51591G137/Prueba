from ..core.extensions import db, partial_unique
from ..core.mixins import SoftDelete, Timestamps
from ..core.utils import utcnow


class Item(db.Model, Timestamps, SoftDelete):
    """Plato o bebida. Cambiar su precio o su nombre no afecta a lo ya pedido: las líneas guardan copia."""

    __tablename__ = "items"

    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(db.Integer, db.ForeignKey("restaurants.id"), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    description = db.Column(db.String(300))
    price = db.Column(db.Numeric(10, 2, asdecimal=False), nullable=False)
    necesita_cocina = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())
    imagen_url = db.Column(db.String(500))
    active = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())  # disponible ahora (false = agotado)

    __table_args__ = (partial_unique("uq_items_restaurant_name", "restaurant_id", "name", where="deleted_at IS NULL"),)


class Category(db.Model, Timestamps, SoftDelete):
    __tablename__ = "categories"

    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(db.Integer, db.ForeignKey("restaurants.id"), nullable=False, index=True)
    name = db.Column(db.String(80), nullable=False)
    position = db.Column(db.Integer, nullable=False, default=0, server_default=db.text("0"))
    active = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())
    visible_menu = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())

    __table_args__ = (
        partial_unique("uq_categories_restaurant_name", "restaurant_id", "name", where="deleted_at IS NULL"),
    )


class ItemCategory(db.Model):
    """Enlace puro: un plato puede estar en varias categorías (se borra de verdad)."""

    __tablename__ = "item_categories"

    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id", ondelete="CASCADE"), nullable=False)
    item_id = db.Column(db.Integer, db.ForeignKey("items.id", ondelete="CASCADE"), nullable=False)
    position = db.Column(db.Integer, nullable=False, default=0, server_default=db.text("0"))
    visible_menu = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())

    __table_args__ = (db.UniqueConstraint("category_id", "item_id", name="uq_item_categories_pair"),)


ALL_DAYS = 127  # los siete días: bit 0 = lunes ... bit 6 = domingo


class MenuSchedule(db.Model):
    """Ventana de tiempo en la que se enseña una categoría en la carta (desayunos hasta las 11:00...).
    Una categoría sin horarios se enseña siempre. Es configuración sin historial: al cambiar los horarios de una
    categoría se reemplazan, sin conservar los anteriores."""

    __tablename__ = "menu_schedules"

    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id"), nullable=False, index=True)
    days = db.Column(db.Integer, nullable=False, default=ALL_DAYS, server_default=db.text("127"))
    starts_at = db.Column(db.Time)  # vacío = desde el principio del día
    ends_at = db.Column(db.Time)  # vacío = hasta el final del día
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utcnow, server_default=db.func.current_timestamp()
    )

    __table_args__ = (
        db.CheckConstraint("days BETWEEN 1 AND 127", name="days_valid"),
        db.CheckConstraint("starts_at IS NULL OR ends_at IS NULL OR starts_at < ends_at", name="window_valid"),
    )
