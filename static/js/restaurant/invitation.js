/* Enlace de invitación (#/invitacion/CÓDIGO): a qué restaurante y con qué rol te invitan, y aceptar o rechazar.
   Sin login se elige con qué cuenta (en el futuro será la cuenta con la que hayas entrado). El servidor comprueba que el
   email de la cuenta es el de la invitación. */
import { api, setActor } from '../core/api.js';
import { field, h, loading } from '../core/dom.js';
import { formatDateTime } from '../core/format.js';
import { navigate } from '../core/router.js';
import { setScreen, toast } from '../core/ui.js';

export async function viewInvitation({ params, stale }) {
  const { token } = params;
  setScreen('Invitación', '#/', loading());
  const [invitation, users] = await Promise.all([api.get(`/api/invitations/by-token/${encodeURIComponent(token)}`), api.get('/api/users')]);
  if (stale()) return;

  if (invitation.status !== 'pendiente' || !invitation.restaurant) {
    const reason = !invitation.restaurant ? 'ese restaurante ya no existe' : { aceptada: 'ya se aceptó', rechazada: 'ya se rechazó', revocada: 'se revocó', caducada: 'ha caducado' }[invitation.status];
    setScreen('Invitación', '#/', h('div', { class: 'notice' }, h('p', null, `Esta invitación ya no se puede usar: ${reason}.`), h('a', { class: 'btn', href: '#/' }, 'Ir al inicio')));
    return;
  }

  const select = h('select', { name: 'user_id', required: true }, users.map((user) => h('option', { value: user.id }, user.username)));
  const answer = (path, doneText) => async () => {
    setActor(select.value);
    try {
      const result = await api.post(`/api/invitations/${path}`, { token });
      toast(doneText);
      navigate(`#/u/${select.value}`, { replace: true });
      return result;
    } catch (err) {
      toast(err.message, true);
    }
  };

  setScreen(
    'Invitación',
    '#/',
    h('div', { class: 'panel' }, h('h2', null, invitation.restaurant), h('p', null, `${invitation.invited_by || 'Alguien'} te invita a trabajar aquí como `, h('strong', null, invitation.role.name), '.'), h('p', { class: 'muted small' }, `Es para el email ${invitation.email} y caduca el ${formatDateTime(invitation.expires_at)}.`)),
    h(
      'div',
      { class: 'panel' },
      h('p', { class: 'muted small' }, 'Elige con qué cuenta respondes (sin inicio de sesión todavía). Tiene que ser la cuenta que usa ese email.'),
      field('Cuenta', select),
      h('div', { class: 'actions' }, h('button', { class: 'btn', type: 'button', onclick: answer('accept', 'Invitación aceptada') }, 'Aceptar'), h('button', { class: 'btn secondary', type: 'button', onclick: answer('decline', 'Invitación rechazada') }, 'Rechazar')),
    ),
  );
}
