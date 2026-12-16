/* Un restaurante visto por un cliente: mesas (por zonas) con reserva y la carta de ahora, por secciones. */
import { api } from '../core/api.js';
import { empty, fill, h, loading, replace } from '../core/dom.js';
import { formatDate, people } from '../core/format.js';
import { setScreen, tabBar, toast } from '../core/ui.js';
import { menuList } from '../components/menu-list.js';
import { whenPanel } from '../components/when-panel.js';

const TABS = [
  ['mesas', 'Mesas'],
  ['menu', 'Menú'],
];
const TAB_VIEWS = { mesas: tablesTab, menu: menuTab };

export async function viewRestaurant({ params, stale }) {
  const { cid, rid } = params;
  const tab = TAB_VIEWS[params.tab] ? params.tab : 'mesas';
  const back = `#/c/${cid}`;
  setScreen('Cargando…', back, loading());
  const restaurant = await api.get(`/api/restaurants/${rid}`);
  if (stale()) return;

  const box = h('div');
  setScreen(
    restaurant.name,
    back,
    restaurant.address && h('p', { class: 'muted address' }, restaurant.address),
    tabBar(`#/c/${cid}/r/${rid}`, TABS, tab),
    box,
  );
  await TAB_VIEWS[tab]({ cid, rid, box, stale });
}

/* Se elige fecha y hora, se ven las mesas libres y reservadas en esa franja y se reserva. */
async function tablesTab({ cid, rid, box, stale }) {
  const list = h('ul', { class: 'list' });
  let latest = 0;
  const zones = await api.get(`/api/restaurants/${rid}/facilities`);
  if (stale()) return;

  async function refresh() {
    if (!when.date.value) {
      latest++; // descarta cualquier consulta anterior que aún esté en curso
      list.removeAttribute('aria-busy');
      list.replaceChildren(empty('Elige una fecha para ver las mesas libres.'));
      return;
    }
    const request = ++latest;
    // Mientras se recarga, la lista se atenúa y no admite toques: así nunca se reserva
    // una mesa de la lista antigua con la fecha u hora nuevas.
    list.setAttribute('aria-busy', 'true');
    let tables;
    try {
      const params = new URLSearchParams({ date: when.date.value, time: when.time.value });
      tables = await api.get(`/api/restaurants/${rid}/tables?${params}`);
    } finally {
      if (request === latest) list.removeAttribute('aria-busy');
    }
    if (request !== latest || stale()) return; // llegó tarde: ya se cambió la fecha u hora
    // Con zonas, las mesas se agrupan bajo el nombre de su zona (y, al final, las que no tienen)
    const rows = [];
    if (zones.length) {
      for (const zone of zones) {
        const inside = tables.filter((table) => table.facility_id === zone.id);
        if (inside.length) rows.push({ heading: zone.name }, ...inside);
      }
      const loose = tables.filter((table) => !zones.some((zone) => zone.id === table.facility_id));
      if (loose.length) rows.push({ heading: 'Otras mesas' }, ...loose);
    } else {
      rows.push(...tables);
    }
    fill(
      list,
      rows,
      (table) =>
        table.heading
          ? h('li', { class: 'zone-title' }, table.heading)
          : h(
          'li',
          null,
          h(
            'div',
            { class: table.reserved ? 'row taken' : 'row' },
            h('div', { class: 'grow' }, h('strong', null, table.name), h('div', { class: 'muted small' }, people(table.capacity))),
            table.reserved
              ? h('span', { class: 'status' }, 'Reservada')
              : h('button', { class: 'btn small', type: 'button', onclick: (event) => reserve(table, event.currentTarget) }, 'Reservar'),
          ),
        ),
      'Este restaurante aún no ha añadido mesas.',
    );
  }

  async function reserve(table, button) {
    button.disabled = true;
    try {
      await api.post('/api/reservations', { customer_id: cid, table_id: table.id, date: when.date.value, time: when.time.value });
      toast(`Reserva confirmada: ${table.name}, ${formatDate(when.date.value)} a las ${when.time.value}.`);
    } catch (err) {
      toast(err.message, true);
    }
    await refresh().catch((err) => toast(err.message, true)); // actualiza el estado de las mesas en ambos casos
  }

  const when = whenPanel({ onChange: () => refresh().catch((err) => toast(err.message, true)) });
  box.append(when.panel, list);
  await refresh();
}

/* La carta de ahora: las categorías que se enseñan a esta hora y sus platos; lo agotado sale marcado. */
async function menuTab({ rid, box, stale }) {
  const { sections } = await api.get(`/api/restaurants/${rid}/menu/sections`);
  if (stale()) return;
  if (!sections.length) {
    box.append(menuList([], 'Este restaurante aún no ha publicado su menú.'));
    return;
  }
  replace(
    box,
    sections.map((section) =>
      h(
        'section',
        null,
        section.name && h('h2', null, section.name, !section.available && h('span', { class: 'chip' }, 'No disponible ahora')),
        menuList(section.items, ''),
      ),
    ),
  );
}
