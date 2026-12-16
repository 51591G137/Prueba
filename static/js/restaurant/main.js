/* App de restaurantes. Cada ruta apunta a la pantalla (vista) que la dibuja.
   El orden importa: las rutas más concretas van primero. */
import { setActor } from '../core/api.js';
import { startRouter } from '../core/router.js';
import { viewBillSelect } from './billing.js';
import { viewCategory } from './categories.js';
import { viewInvitation } from './invitation.js';
import { viewOrderEdit, viewOrderNew } from './orders.js';
import { viewBill } from './payments.js';
import { viewRestaurant } from './restaurant.js';
import { viewRestaurants } from './restaurants.js';
import { viewTableEdit } from './tables.js';
import { viewTableDetail } from './table-detail.js';
import { viewItemEdit } from './menu.js';
import { viewUserEdit, viewUsers } from './users.js';
import { viewZone } from './zones.js';

/* Todas las pantallas con :uid actúan como ese usuario (sin login, así se dice quién hace las peticiones). */
const asUser = (view) => (ctx) => {
  setActor(ctx.params.uid ?? null);
  return view(ctx);
};

startRouter(
  [
    ['', viewUsers],
    ['invitacion/:token', viewInvitation],
    ['u/:uid/editar', viewUserEdit],
    ['u/:uid', viewRestaurants],
    ['u/:uid/r/:rid/mesa/:tid/editar', viewTableEdit],
    ['u/:uid/r/:rid/mesa/:tid/facturar', viewBillSelect],
    ['u/:uid/r/:rid/mesa/:tid/comanda/nueva', viewOrderNew],
    ['u/:uid/r/:rid/mesa/:tid/comanda/:oid', viewOrderEdit],
    ['u/:uid/r/:rid/mesa/:tid', viewTableDetail],
    ['u/:uid/r/:rid/plato/:iid', viewItemEdit],
    ['u/:uid/r/:rid/categoria/:cid', viewCategory],
    ['u/:uid/r/:rid/zona/:zid', viewZone],
    ['u/:uid/r/:rid/factura/:bid', viewBill],
    ['u/:uid/r/:rid/:tab?', viewRestaurant],
  ].map(([pattern, view]) => [pattern, asUser(view)]),
);
