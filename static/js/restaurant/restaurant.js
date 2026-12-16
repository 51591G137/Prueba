/* Un restaurante: cabecera y pestañas. Cada pestaña vive en su propio archivo y solo aparece si el rol de quien usa la
   app puede hacer algo en ella. */
import { api } from '../core/api.js';
import { forgetAccess, getAccess } from '../core/access.js';
import { h, loading } from '../core/dom.js';
import { setScreen, tabBar } from '../core/ui.js';
import { kitchenTab } from './kitchen.js';
import { menuTab } from './menu.js';
import { paymentsTab } from './payments.js';
import { reservationsTab } from './reservations.js';
import { tablesTab } from './tables.js';
import { teamTab } from './team.js';

/* [clave, texto, función que pinta la pestaña, ¿la ve este rol?] */
const TABS = [
  ['mesas', 'Mesas', tablesTab, (a) => !a.kitchenOnly],
  ['cocina', 'Cocina', kitchenTab, (a) => a.can('orders.view')],
  ['menu', 'Menú', menuTab, (a) => !a.kitchenOnly],
  ['reservas', 'Reservas', reservationsTab, (a) => a.can('reservations.manage')],
  ['cobros', 'Cobros', paymentsTab, (a) => a.canAny('bills.view_history', 'payments.manage')],
  ['equipo', 'Equipo', teamTab, (a) => a.can('team.manage')],
];

export async function viewRestaurant({ params, stale }) {
  const { uid, rid } = params;
  const back = `#/u/${uid}`;
  setScreen('Cargando…', back, loading());
  forgetAccess(); // al entrar se vuelven a pedir los permisos: pueden haber cambiado
  const [restaurant, access] = await Promise.all([api.get(`/api/restaurants/${rid}`), getAccess(uid, rid)]);
  if (stale()) return;

  const visible = TABS.filter(([, , , allowed]) => allowed(access));
  const wanted = visible.find(([key]) => key === params.tab) || visible.find(([key]) => key === (access.kitchenOnly ? 'cocina' : 'mesas')) || visible[0];
  const box = h('div');
  setScreen(
    restaurant.name,
    back,
    restaurant.address && h('p', { class: 'muted address' }, restaurant.address),
    h('p', { class: 'muted small' }, `Tu rol aquí: ${access.role.name}`),
    tabBar(`#/u/${uid}/r/${rid}`, visible.map(([key, label]) => [key, label]), wanted[0]),
    box,
  );
  await wanted[2]({ uid, rid, box, stale, access });
}
