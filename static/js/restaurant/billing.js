/* Facturar plato a plato: elegir qué platos (y cuántas unidades de cada uno) entran en una factura.
   Lo que no se elige queda sin facturar y se puede cobrar después, en otra factura. */
import { api } from '../core/api.js';
import { h, loading, replace } from '../core/dom.js';
import { euro, formatTime } from '../core/format.js';
import { navigate } from '../core/router.js';
import { onSubmit, setScreen } from '../core/ui.js';
import { stepper } from '../components/stepper.js';

export async function viewBillSelect({ params, stale }) {
  const { uid, rid, tid } = params;
  const back = `#/u/${uid}/r/${rid}/mesa/${tid}`;
  setScreen('Facturar', back, loading());
  const [table, orders] = await Promise.all([api.get(`/api/tables/${tid}`), api.get(`/api/tables/${tid}/orders`)]);
  if (stale()) return;

  // Solo los platos con unidades sin facturar, agrupados por comanda
  const groups = orders
    .map((order) => ({ order, lines: order.lines.filter((line) => line.status !== 'cancelado' && line.unbilled_quantity > 0) }))
    .filter((group) => group.lines.length);

  if (!groups.length) {
    setScreen(
      'Facturar',
      back,
      h('div', { class: 'notice info' }, h('p', null, 'No queda ningún plato por facturar en esta mesa.'), h('a', { class: 'btn', href: back }, 'Volver a la mesa')),
    );
    return;
  }

  const allLines = groups.flatMap((group) => group.lines);
  const chosen = new Map(); // id del plato -> unidades elegidas
  const totalEl = h('span', { class: 'total' });
  const submit = h('button', { class: 'btn', type: 'submit' }, 'Emitir factura');
  const list = h('div');

  function repaintTotal() {
    let cents = 0;
    let count = 0;
    for (const line of allLines) {
      const quantity = chosen.get(line.id) || 0;
      count += quantity;
      cents += Math.round(line.unit_price * 100) * quantity;
    }
    totalEl.textContent = euro.format(cents / 100);
    submit.disabled = count === 0;
  }

  function paintList() {
    replace(
      list,
      groups.map(({ order, lines }) =>
        h(
          'section',
          null,
          h('h3', { class: 'group-title' }, `Comanda de las ${formatTime(order.created_at)}`),
          h(
            'ul',
            { class: 'list' },
            lines.map((line) =>
              h(
                'li',
                null,
                h(
                  'div',
                  { class: 'pick' },
                  h(
                    'div',
                    { class: 'info' },
                    h('span', { class: 'dish' }, line.name),
                    h('div', { class: 'muted small' }, `${euro.format(line.unit_price)} · quedan ${line.unbilled_quantity} por facturar`),
                  ),
                  stepper({
                    value: chosen.get(line.id) || 0,
                    max: line.unbilled_quantity,
                    label: line.name,
                    onChange: (n) => {
                      chosen.set(line.id, n);
                      repaintTotal();
                    },
                  }),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }

  const selectAll = () => {
    for (const line of allLines) chosen.set(line.id, line.unbilled_quantity);
    paintList();
    repaintTotal();
  };
  const clearAll = () => {
    chosen.clear();
    paintList();
    repaintTotal();
  };

  const form = h(
    'form',
    {
      onsubmit: onSubmit(async () => {
        const items = [...chosen].filter(([, quantity]) => quantity > 0).map(([order_item_id, quantity]) => ({ order_item_id, quantity }));
        const bill = await api.post(`/api/tables/${tid}/bills`, { user_id: uid, items });
        navigate(`#/u/${uid}/r/${rid}/factura/${bill.id}`, { replace: true }); // «Atrás» desde la factura vuelve a la mesa
      }),
    },
    h('p', { class: 'muted' }, `Elige los platos de ${table.name} que entran en esta factura. El resto queda pendiente de facturar.`),
    h(
      'div',
      { class: 'btns' },
      h('button', { class: 'btn small secondary', type: 'button', onclick: selectAll }, 'Seleccionar todo'),
      h('button', { class: 'btn small secondary', type: 'button', onclick: clearAll }, 'Quitar selección'),
    ),
    list,
    h('div', { class: 'action-bar' }, h('div', null, h('div', { class: 'muted small' }, 'Total de la factura'), totalEl), submit),
  );

  setScreen('Facturar', back, form);
  paintList();
  repaintTotal();
}
