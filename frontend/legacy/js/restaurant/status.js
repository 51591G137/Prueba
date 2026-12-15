/* Etiquetas de estado de los platos, las comandas, las facturas y las mesas. */
import { h } from '../core/dom.js';

/* Estado de cada plato de una comanda, en el orden en que avanza. */
export const LINE_STATUS = {
  pedido: 'Pedido',
  en_preparacion: 'En preparación',
  listo_para_servir: 'Listo para servir',
  servido: 'Servido',
  cancelado: 'Cancelado',
};

/* Los estados que se pueden elegir (cancelar un plato es otra acción). */
export const WORKING_STATUSES = ['pedido', 'en_preparacion', 'listo_para_servir', 'servido'];

/* La comanda no tiene estado propio: el servidor lo deduce del plato menos avanzado. */
export const ORDER_STATUS = { ...LINE_STATUS, cancelada: 'Cancelada' };

export const BILL_STATUS = { pendiente: 'Pendiente de cobro', pagada: 'Pagada', anulada: 'Anulada' };

export const lineChip = (status) => h('span', { class: `chip status-${status}` }, LINE_STATUS[status] || status);
export const orderChip = (status) => h('span', { class: `chip status-${status}` }, ORDER_STATUS[status] || status);
export const billChip = (status) => h('span', { class: `chip bill-${status}` }, BILL_STATUS[status] || status);

export const tableChip = (status) =>
  status === 'ocupada' ? h('span', { class: 'chip busy' }, 'Ocupada') : h('span', { class: 'chip free' }, 'Libre');
