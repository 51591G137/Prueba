from ..core.extensions import db
from ..core.utils import utcnow

LINE_STATUSES = ("pedido", "en_preparacion", "listo_para_servir", "servido", "cancelado")
CANCELLED = "cancelado"


class Order(db.Model):
    """Una comanda: lo que se pide para una mesa en un momento dado. No se borra: se cancelan sus platos.

    No guarda estado ni si está cobrada: el estado vive en cada plato y lo cobrado, en las facturas."""

    __tablename__ = "orders"

    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(db.Integer, db.ForeignKey("restaurants.id"), nullable=False, index=True)
    table_id = db.Column(db.Integer, db.ForeignKey("tables.id", ondelete="SET NULL"), index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.id", ondelete="SET NULL"))
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utcnow, server_default=db.func.current_timestamp()
    )
    requests = db.Column(db.String(300))

    lines = db.relationship("OrderItem", order_by="OrderItem.id", lazy="selectin")


class OrderItem(db.Model):
    """Una línea de la comanda: un plato, cuántos y en qué estado está."""

    __tablename__ = "orders_item"

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.id"), nullable=False, index=True)
    item_id = db.Column(db.Integer, db.ForeignKey("items.id", ondelete="SET NULL"), index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    # Copia del nombre y del precio en el momento de pedir: si luego cambia el menú, lo ya pedido no cambia.
    item_name = db.Column(db.String(120), nullable=False)
    unit_price = db.Column(db.Numeric(10, 2, asdecimal=False), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="pedido", server_default="pedido")
    status_updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utcnow, server_default=db.func.current_timestamp()
    )
    notes = db.Column(db.String(300))
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utcnow, server_default=db.func.current_timestamp()
    )
