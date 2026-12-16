/* Restaurantes de un usuario: ver los suyos y crear uno nuevo (quien lo crea queda como propietario). */
import { api } from '../core/api.js';
import { forgetAccess } from '../core/access.js';
import { field, fill, h, loading, replace } from '../core/dom.js';
import { guarded, onSubmit, setScreen, toast } from '../core/ui.js';

const TIMEZONES = [
  'Europe/Madrid',
  'Atlantic/Canary',
  'Europe/Lisbon',
  'Europe/London',
  'Europe/Paris',
  'Europe/Rome',
  'Europe/Berlin',
  'America/Mexico_City',
  'America/Bogota',
  'America/Santiago',
  'America/Argentina/Buenos_Aires',
  'America/New_York',
];

export async function viewRestaurants({ params, stale }) {
  const { uid } = params;
  setScreen('Cargando…', '#/', loading());
  const user = await api.get(`/api/users/${uid}`);
  if (stale()) return;

  const list = h('ul', { class: 'list' });
  const invitations = h('div');

  const answer = (invitation, kind) =>
    guarded(async () => {
      await api.post(`/api/invitations/${invitation.id}/${kind}`);
      toast(kind === 'accept' ? `Ahora trabajas en ${invitation.restaurant}` : 'Invitación rechazada');
      forgetAccess();
      await Promise.all([refresh(), refreshInvitations()]);
    });

  async function refreshInvitations() {
    const pending = await api.get(`/api/users/${uid}/invitations`);
    if (stale()) return;
    replace(
      invitations,
      pending.length > 0 && [
        h('h2', null, 'Invitaciones para ti'),
        h(
          'ul',
          { class: 'list' },
          pending.map((invitation) =>
            h(
              'li',
              null,
              h(
                'div',
                { class: 'row' },
                h('div', { class: 'grow' }, h('strong', null, invitation.restaurant), h('div', { class: 'muted small' }, `${invitation.role.name}${invitation.invited_by ? ` · te invita ${invitation.invited_by}` : ''}`)),
                h('button', { class: 'btn small', type: 'button', onclick: answer(invitation, 'accept'), 'aria-label': `Aceptar la invitación a ${invitation.restaurant}` }, 'Aceptar'),
                h('button', { class: 'btn small secondary', type: 'button', onclick: answer(invitation, 'decline'), 'aria-label': `Rechazar la invitación a ${invitation.restaurant}` }, 'Rechazar'),
              ),
            ),
          ),
        ),
      ],
    );
  }

  async function refresh() {
    const restaurants = await api.get(`/api/users/${uid}/restaurants`);
    if (stale()) return;
    fill(
      list,
      restaurants,
      (restaurant) =>
        h(
          'li',
          null,
          h(
            'a',
            { class: 'row', href: `#/u/${uid}/r/${restaurant.id}/mesas` },
            h('div', { class: 'grow' }, h('strong', null, restaurant.name), restaurant.address && h('div', { class: 'muted small' }, restaurant.address)),
          ),
        ),
      'Todavía no tienes restaurantes. Crea el primero abajo.',
    );
  }

  const form = h(
    'form',
    {
      class: 'panel',
      onsubmit: onSubmit(async (data, f) => {
        await api.post(`/api/users/${uid}/restaurants`, data);
        f.reset();
        toast('Restaurante creado');
        await refresh();
      }),
    },
    h('h2', null, 'Nuevo restaurante'),
    field('Nombre', h('input', { name: 'name', type: 'text', required: true, maxlength: 120, autocomplete: 'off' })),
    field('Dirección (opcional)', h('input', { name: 'address', type: 'text', maxlength: 200, autocomplete: 'off' })),
    field(
      'Zona horaria',
      h('input', { name: 'timezone', type: 'text', value: 'Europe/Madrid', maxlength: 64, list: 'timezone-suggestions', autocomplete: 'off' }),
    ),
    h('datalist', { id: 'timezone-suggestions' }, TIMEZONES.map((value) => h('option', { value }))),
    h('p', { class: 'muted small' }, 'Sirve para saber qué reservas ya han pasado. Si no estás seguro, deja Europe/Madrid (Canarias: Atlantic/Canary).'),
    h('button', { class: 'btn', type: 'submit' }, 'Crear restaurante'),
  );

  setScreen(`Hola, ${user.username}`, '#/', invitations, h('h2', null, 'Tus restaurantes'), list, form);
  await Promise.all([refresh(), refreshInvitations()]);
}
