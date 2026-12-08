/* Una mesa: sus comandas con lo que falta por cobrar, el estado de cada plato, y facturar (todo o plato a plato). */
import { api } from '../core/api.js';
import { h, listOf, loading, replace } from '../core/dom.js';
import { euro, formatTime, people } from '../core/format.js';
import { navigate } from '../core/router.js';
import { confirmDialog, guarded, setScreen, toast } from '../core/ui.js';
import { LINE_STATUS, WORKING_STATUSES, lineChip, orderChip, tableChip } from './status.js';

/* Lo que se ve de un plato respecto al cobro: «2 cobrados · 1 en factura · 1 sin facturar». */
function billingSummary(line) {
  if (!line.billed_quantity) return '';
  const inBill = line.billed_quantity - line.paid_quantity;
  const parts = [
    line.paid_quantity && `${line.paid_quantity} cobrado${line.paid_quantity > 1 ? 's' : ''}`,
    inBill && `${inBill} en factura`,
    line.unbilled_quantity && `${line.unbilled_quantity} sin facturar`,
  ];
  return parts.filter(Boolean).join(' · ');
}

export async function viewTableDetail({ params, stale }) {
  const { uid, rid, tid } = params;
  const back = `#/u/${uid}/r/${rid}/mesas`;
  const base = `#/u/${uid}/r/${rid}/mesa/${tid}`;
  const billBase = `#/u/${uid}/r/${rid}/factura`;
  setScreen('Cargando…', back, loading());

  const box = h('div');
  let shown = false;

  async function refresh() {
    const [table, orders] = await Promise.all([api.get(`/api/tables/${tid}`), api.get(`/api/tables/${tid}/orders`)]);
    if (stale()) return;
    if (!shown) {
      setScreen(table.name, back, box);
      shown = true;
    }
    paint(table, orders);
  }

  const setStatus = (line) => async (event) => {
    const select = event.currentTarget;
    select.disabled = true;
    try {
      await api.patch(`/api/order-items/${line.id}`, { status: select.value });
    } catch (err) {
      toast(err.message, true);
    }
    await refresh(); // también deja el selector como estaba si el cambio falló
  };

  const lowerLine = (line) =>
    guarded(async () => {
      if (line.quantity === 1) {
        const confirmed = await confirmDialog({
          title: '¿Quitar el plato?',
          message: `Se cancelará «${line.name}» en esta comanda. No se borra: queda anotado como cancelado.`,
          confirmLabel: 'Quitar plato',
          danger: true,
        });
        if (!confirmed) return;
      }
      await api.patch(`/api/order-items/${line.id}`, { quantity: line.quantity - 1 });
      await refresh();
    });

  const cancelOrder = (order) =>
    guarded(async () => {
      const confirmed = await confirmDialog({
        title: '¿Cancelar la comanda?',
        message: `Se cancelarán todos sus platos (${euro.format(order.total)}). Queda anotada como cancelada; no se borra.`,
        confirmLabel: 'Cancelar comanda',
        danger: true,
      });
      if (!confirmed) return;
      await api.post(`/api/orders/${order.id}/cancel`);
      toast('Comanda cancelada');
      await refresh();
    });

  const billAll = guarded(async () => {
    const bill = await api.post(`/api/tables/${tid}/bills`, { user_id: uid });
    navigate(`${billBase}/${bill.id}`);
  });

  const lineRow = (line) => {
    const cancelled = line.status === 'cancelado';
    const paid = !cancelled && line.paid_quantity >= line.quantity;
    const canLower = !cancelled && line.quantity > line.billed_quantity;
    const summary = billingSummary(line);
    return h(
      'li',
      { class: `oline${cancelled ? ' cancelled' : ''}${paid ? ' done' : ''}` },
      h('div', { class: 'oline-main' }, h('span', null, `${line.quantity} × ${line.name}`), h('span', { class: 'amount' }, euro.format(line.subtotal))),
      line.notes && h('p', { class: 'muted small' }, `Nota: ${line.notes}`),
      h(
        'div',
        { class: 'oline-tools' },
        cancelled
          ? lineChip('cancelado')
          : h(
              'select',
              { class: 'compact', 'aria-label': `Estado de ${line.name}`, value: line.status, onchange: setStatus(line) },
              WORKING_STATUSES.map((value) => h('option', { value }, LINE_STATUS[value])),
            ),
        canLower && h('button', { class: 'btn small danger-outline', type: 'button', onclick: lowerLine(line) }, line.quantity > 1 ? 'Quitar 1' : 'Quitar'),
      ),
      summary && h('p', { class: 'muted small' }, summary),
    );
  };

  const orderRow = (order) => {
    const anyBilled = order.lines.some((line) => line.billed_quantity > 0);
    return h(
      'li',
      { class: 'order' },
      h('div', { class: 'order-head' }, h('span', { class: 'time' }, formatTime(order.created_at)), orderChip(order.status)),
      h('ul', { class: 'olines' }, order.lines.map(lineRow)),
      order.requests && h('p', { class: 'muted small' }, `Notas: ${order.requests}`),
      h(
        'div',
        { class: 'order-foot' },
        h('strong', { class: 'amount' }, euro.format(order.total)),
        h(
          'span',
          { class: 'btns' },
          h('a', { class: 'btn small secondary', href: `${base}/comanda/${order.id}` }, 'Añadir platos'),
          !anyBilled && h('button', { class: 'btn small danger-outline', type: 'button', onclick: cancelOrder(order) }, 'Cancelar'),
        ),
      ),
    );
  };

  function paint(table, orders) {
    const unbilledCents = orders
      .flatMap((order) => order.lines.filter((line) => line.status !== 'cancelado'))
      .reduce((sum, line) => sum + Math.round(line.unit_price * 100) * line.unbilled_quantity, 0);
    const canBill = unbilledCents > 0;
    replace(
      box,
      h('p', { class: 'summary' }, tableChip(table.status), h('span', { class: 'muted' }, people(table.capacity))),
      table.pending_bills.map((bill) =>
        h(
          'div',
          { class: 'notice info' },
          h('p', null, `Factura pendiente de cobro: ${euro.format(bill.total)}.`),
          h('a', { class: 'btn', href: `${billBase}/${bill.id}` }, 'Ver factura y cobrar'),
        ),
      ),
      h('h2', null, 'Comandas'),
      listOf(orders, orderRow, 'No hay platos sin cobrar. Cuando la mesa pida algo, crea una comanda.'),
      h(
        'div',
        { class: 'actions' },
        h('a', { class: 'btn', href: `${base}/comanda/nueva` }, 'Nueva comanda'),
        h('button', { class: 'btn secondary', type: 'button', disabled: !canBill, onclick: billAll }, canBill ? `Facturar todo (${euro.format(unbilledCents / 100)})` : 'Facturar todo'),
        h('a', { class: 'btn secondary', href: canBill ? `${base}/facturar` : false, 'aria-disabled': canBill ? false : 'true' }, 'Elegir platos para facturar'),
      ),
      !canBill && orders.length > 0 && h('p', { class: 'muted small' }, 'Todo lo pedido ya está en una factura. Cobra las facturas pendientes para liberar la mesa.'),
    );
  }

  await refresh();
}
