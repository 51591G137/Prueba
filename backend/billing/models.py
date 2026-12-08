from ..core.extensions import db
from ..core.utils import utcnow


class Bill(db.Model):
    """Factura de una mesa. Estado: pendiente = ni close_datetime ni voided_at; pagada = close_datetime;
    anulada = voided_at. No se borra nunca: anularla no pierde lo que contenía."""

    __tablename__ = "bills"

    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(db.Integer, db.ForeignKey("restaurants.id"), nullable=False, index=True)
    table_id = db.Column(db.Integer, db.ForeignKey("tables.id", ondelete="SET NULL"), index=True)
    table_name = db.Column(db.String(40), nullable=False)  # copia: sigue legible si se renombra o archiva la mesa
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.id", ondelete="SET NULL"))
    payment_method_id = db.Column(db.Integer, db.ForeignKey("payment_methods.id", ondelete="SET NULL"))
    open_datetime = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utcnow, server_default=db.func.current_timestamp()
    )
    close_datetime = db.Column(db.DateTime(timezone=True))
    voided_at = db.Column(db.DateTime(timezone=True))
    voided_by_user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    total = db.Column(db.Numeric(10, 2, asdecimal=False), nullable=False)


class BillItem(db.Model):
    """Una línea de la factura: cuántas unidades de una línea de comanda se cobran en ella.
    La factura tiene sus propias líneas (como una factura real): una línea de comanda puede repartirse entre varias."""

    __tablename__ = "bill_items"

    id = db.Column(db.Integer, primary_key=True)
    bill_id = db.Column(db.Integer, db.ForeignKey("bills.id"), nullable=False, index=True)
    order_item_id = db.Column(db.Integer, db.ForeignKey("orders_item.id", ondelete="SET NULL"), index=True)
    item_name = db.Column(db.String(120), nullable=False)
    unit_price = db.Column(db.Numeric(10, 2, asdecimal=False), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utcnow, server_default=db.func.current_timestamp()
    )
