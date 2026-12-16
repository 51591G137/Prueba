/* Cocina: los platos que hay que preparar, por estado y por antigüedad. Se actualiza sola cada pocos segundos. */
import { api } from '../core/api.js';
import { h, replace } from '../core/dom.js';
import { toast } from '../core/ui.js';

const COLUMNS = [
  ['pedido', 'Por empezar'],
  ['en_preparacion', 'En preparación'],
  ['listo_para_servir', 'Listos para servir'],
];
const NEXT = { pedido: ['en_preparacion', 'Empezar'], en_preparacion: ['listo_para_servir', 'Listo'], listo_para_servir: ['servido', 'Servido'] };
const BACK = { en_preparacion: 'pedido', listo_para_servir: 'en_preparacion' };
const REFRESH_MS = 10000;

const minutesSince = (iso, now) => (iso ? Math.max(0, Math.round((now - Date.parse(iso)) / 60000)) : 0);

export async function kitchenTab({ rid, box, stale, access }) {
  const canChange = access.can('orders.set_status');
  const area = h('div');
  box.append(area);

  const move = (line, status) => async () => {
    try {
      await api.patch(`/api/order-items/${line.id}`, { status });
    } catch (err) {
      toast(err.message, true);
    }
    await refresh();
  };

  function card(line, now) {
    const [next, nextLabel] = NEXT[line.status];
    const since = minutesSince(line.status === 'pedido' ? line.ordered_at : line.status_updated_at, now);
    return h(
      'li',
      { class: 'kitchen-card' },
      h('div', { class: 'oline-main' }, h('strong', null, `${line.quantity} × ${line.name}`), h('span', { class: since >= 15 ? 'chip warn' : 'muted small' }, `${since} min`)),
      h('div', { class: 'muted small' }, line.table || 'Sin mesa'),
      line.notes && h('p', { class: 'small' }, `Nota: ${line.notes}`),
      canChange &&
        h(
          'div',
          { class: 'btns' },
          BACK[line.status] && h('button', { class: 'btn small secondary', type: 'button', onclick: move(line, BACK[line.status]), 'aria-label': `Devolver ${line.name}` }, 'Atrás'),
          h('button', { class: 'btn small', type: 'button', onclick: move(line, next), 'aria-label': `${nextLabel}: ${line.name}` }, nextLabel),
        ),
    );
  }

  async function refresh() {
    const data = await api.get(`/api/restaurants/${rid}/kitchen`);
    if (stale()) return;
    const now = Date.parse(data.now);
    replace(
      area,
      data.lines.length === 0 && h('p', { class: 'notice info' }, 'No hay nada que preparar ahora.'),
      COLUMNS.map(([status, label]) => {
        const lines = data.lines.filter((line) => line.status === status);
        return h('section', null, h('h2', null, `${label} (${lines.length})`), lines.length ? h('ul', { class: 'list' }, lines.map((line) => card(line, now))) : h('p', { class: 'muted small' }, 'Nada.'));
      }),
    );
  }

  const timer = setInterval(() => {
    if (stale()) clearInterval(timer);
    else refresh().catch(() => {});
  }, REFRESH_MS);
  await refresh();
}
