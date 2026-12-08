/* Formulario de comanda: elegir platos y cantidades de una mesa. Sirve para crear una comanda nueva y para añadir
   platos a una que ya existe (quitar o cancelar platos se hace desde la pantalla de la mesa). */
import { api } from '../core/api.js';
import { field, h, loading } from '../core/dom.js';
import { euro, formatTime } from '../core/format.js';
import { leave } from '../core/router.js';
import { onSubmit, setScreen, toast } from '../core/ui.js';
import { stepper } from '../components/stepper.js';

export const viewOrderNew = (ctx) => orderForm(ctx, null);
export const viewOrderEdit = (ctx) => orderForm(ctx, ctx.params.oid);

async function orderForm({ params, stale }, orderId) {
  const { uid, rid, tid } = params;
  const back = `#/u/${uid}/r/${rid}/mesa/${tid}`;
  const title = orderId ? 'Añadir platos' : 'Nueva comanda';
  setScreen(title, back, loading());
  const [table, menu, order] = await Promise.all([
    api.get(`/api/tables/${tid}`),
    api.get(`/api/restaurants/${rid}/menu`),
    orderId ? api.get(`/api/orders/${orderId}`) : null,
  ]);
  if (stale()) return;

  // Una comanda cancelada no admite más platos
  if (order && order.status === 'cancelada') {
    setScreen(
      title,
      back,
      h(
        'div',
        { class: 'notice' },
        h('p', null, 'Esta comanda está cancelada. Para pedir algo, crea una comanda nueva.'),
        h('a', { class: 'btn', href: `${back}/comanda/nueva` }, 'Nueva comanda'),
      ),
    );
    return;
  }

  if (!menu.length) {
    setScreen(
      title,
      back,
      h(
        'div',
        { class: 'notice info' },
        h('p', null, 'El menú de este restaurante está vacío. Añade platos para poder crear comandas.'),
        h('a', { class: 'btn', href: `#/u/${uid}/r/${rid}/menu` }, 'Ir al menú'),
      ),
    );
    return;
  }

  // Cantidades elegidas por plato. Siempre se parte de cero: lo que se elige se añade a la comanda.
  const quantities = new Map();
  let notesChanged = false;

  const totalEl = h('span', { class: 'total' });
  const submit = h('button', { class: 'btn', type: 'submit' }, order ? 'Añadir a la comanda' : 'Crear comanda');

  function repaint() {
    let cents = 0;
    let count = 0;
    for (const item of menu) {
      const quantity = quantities.get(item.id) || 0;
      count += quantity;
      cents += Math.round(item.price * 100) * quantity;
    }
    totalEl.textContent = euro.format(cents / 100);
    submit.disabled = count === 0 && !notesChanged;
  }

  const rows = menu.map((item) =>
    h(
      'li',
      null,
      h(
        'div',
        { class: item.active ? 'pick' : 'pick unavailable' },
        h(
          'div',
          { class: 'info' },
          h('span', { class: 'dish' }, item.name, !item.active && h('span', { class: 'chip' }, 'Agotado')),
          h('div', { class: 'muted small' }, euro.format(item.price)),
        ),
        item.active &&
          stepper({
            value: 0,
            label: item.name,
            onChange: (n) => {
              quantities.set(item.id, n);
              repaint();
            },
          }),
      ),
    ),
  );

  const form = h(
    'form',
    {
      onsubmit: onSubmit(async (data) => {
        const items = [...quantities].filter(([, quantity]) => quantity > 0).map(([item_id, quantity]) => ({ item_id, quantity }));
        if (order) {
          await api.patch(`/api/orders/${order.id}`, { user_id: uid, requests: data.requests, add: items });
        } else {
          await api.post(`/api/tables/${tid}/orders`, { user_id: uid, requests: data.requests, items });
        }
        toast(order ? 'Comanda actualizada' : 'Comanda creada');
        leave(back);
      }),
    },
    h('h2', null, `Platos para ${table.name}`),
    order && h('p', { class: 'muted small' }, `Lo que elijas se añade a la comanda de las ${formatTime(order.created_at)}. Para quitar o cancelar platos, usa los botones de la mesa.`),
    h('ul', { class: 'list' }, rows),
    h(
      'div',
      { class: 'panel' },
      field(
        'Notas (opcional)',
        h('input', {
          name: 'requests',
          type: 'text',
          value: order?.requests || '',
          maxlength: 300,
          placeholder: 'Por ejemplo: sin sal, para compartir',
          autocomplete: 'off',
          oninput: () => {
            notesChanged = true;
            repaint();
          },
        }),
      ),
    ),
    h('div', { class: 'action-bar' }, h('div', null, h('div', { class: 'muted small' }, 'Total'), totalEl), submit),
  );

  setScreen(title, back, form);
  repaint();
}
