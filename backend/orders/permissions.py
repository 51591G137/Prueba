"""Quién puede cambiar qué en una comanda (privilegios por restaurante).

  orders.edit_any   editar cualquier comanda: notas, añadir platos, bajar cantidades.
  orders.edit_own   editar las comandas que tomó uno mismo, mientras no tengan nada facturado.
  orders.cancel     cancelar platos (también bajar su cantidad a 0) y comandas enteras.
  orders.set_status cambiar el estado de un plato.
Un rol «solo cocina» (el cocinero) solo puede tocar platos que pasan por cocina."""
from ..billing.service import line_amounts
from ..core.errors import ApiError
from ..core.extensions import db
from ..menu.models import Item
from .models import CANCELLED

FORBIDDEN = "No tienes permiso para hacer esto en este restaurante."


def _need(access, code):
    if not access.can(code):
        raise ApiError(FORBIDDEN, 403)


def _can_edit(access, order):
    if access.can("orders.edit_any"):
        return True
    if access.can("orders.edit_own") and order.user_id == access.user.id:
        amounts = line_amounts([line.id for line in order.lines])
        return not any(amounts.get(line.id, (0, 0))[0] for line in order.lines)  # sin nada facturado
    return False


def _kitchen_only(access, lines):
    if not access.kitchen_only:
        return
    ids = {line.item_id for line in lines if line.item_id is not None}
    kitchen = {i for (i,) in db.session.query(Item.id).filter(Item.id.in_(ids), Item.necesita_cocina.is_(True))} if ids else set()
    if any(line.item_id not in kitchen for line in lines):
        raise ApiError("Solo puedes cambiar los platos que pasan por cocina.", 403)


def _kinds(change):
    """Qué tipo de cambio pide: edit (notas, bajar cantidad), cancel (cantidad 0 o estado cancelado) o status."""
    kinds = set()
    if "status" in change:
        kinds.add("cancel" if change["status"] == CANCELLED else "status")
    if "quantity" in change:
        try:
            kinds.add("cancel" if int(str(change["quantity"]).strip()) == 0 else "edit")
        except ValueError:
            kinds.add("edit")  # un valor no válido lo rechaza el servicio con un 400
    if "notes" in change:
        kinds.add("edit")
    return kinds


def _authorize(access, order, kinds, touched):
    if "edit" in kinds and not _can_edit(access, order):
        raise ApiError(FORBIDDEN, 403)
    if "cancel" in kinds:
        _need(access, "orders.cancel")
    if "status" in kinds:
        _need(access, "orders.set_status")
    if touched:
        _kitchen_only(access, touched)


def authorize_order_update(access, order, data):
    """PATCH de una comanda: pide los privilegios de cada cosa que cambia."""
    kinds, touched = set(), []
    if "requests" in data or data.get("add"):
        kinds.add("edit")
    by_id = {line.id: line for line in order.lines}
    changes = data.get("lines")
    for change in changes if isinstance(changes, list) else []:
        if isinstance(change, dict):
            kinds |= _kinds(change)
            if change.get("id") in by_id:
                touched.append(by_id[change["id"]])
    _authorize(access, order, kinds, touched)


def authorize_line_update(access, order, line, data):
    _authorize(access, order, _kinds(data), [line])


def authorize_order_cancel(access):
    _need(access, "orders.cancel")


def scope_orders(access, orders):
    """Lo que ve cada rol: quien es «solo cocina» ve únicamente los platos de cocina (y no los importes)."""
    if not access.kitchen_only:
        return orders
    scoped = []
    for order in orders:
        lines = [line for line in order["lines"] if line["needs_kitchen"]]
        if lines:
            total = sum(line["subtotal"] for line in lines if line["status"] != CANCELLED)
            scoped.append({**order, "lines": lines, "total": round(total, 2)})
    return scoped
