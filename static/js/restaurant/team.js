/* Equipo: quién trabaja en el restaurante y con qué rol, invitaciones y cambios de rol. Solo para quien puede gestionar
   el equipo. Cada persona solo puede dar, cambiar o quitar roles que podría otorgar (el servidor lo comprueba). */
import { api } from '../core/api.js';
import { forgetAccess } from '../core/access.js';
import { field, h, replace } from '../core/dom.js';
import { formatDateTime } from '../core/format.js';
import { confirmDialog, guarded, onSubmit, toast } from '../core/ui.js';

export async function teamTab({ uid, rid, box, stale }) {
  let lastInvitation = null; // para enseñar el enlace de la última invitación creada

  const changeRole = (member) => async (event) => {
    const select = event.currentTarget;
    select.disabled = true;
    try {
      await api.patch(`/api/restaurants/${rid}/team/${member.id}`, { role_id: Number(select.value) });
      toast('Rol cambiado');
      forgetAccess();
    } catch (err) {
      toast(err.message, true);
    }
    await refresh();
  };

  const remove = (member) =>
    guarded(async () => {
      const confirmed = await confirmDialog({
        title: `¿Quitar a ${member.username}?`,
        message: 'Dejará de trabajar en este restaurante. Sus comandas y facturas anteriores se conservan con su nombre.',
        confirmLabel: 'Quitar del equipo',
        danger: true,
      });
      if (!confirmed) return;
      await api.del(`/api/restaurants/${rid}/team/${member.id}`);
      toast('Persona quitada del equipo');
      forgetAccess();
      await refresh();
    });

  const revoke = (invitation) =>
    guarded(async () => {
      await api.post(`/api/invitations/${invitation.id}/revoke`);
      toast('Invitación revocada');
      await refresh();
    });

  const roleSelect = (name, roles) =>
    h('select', { name, required: true }, roles.map((role) => h('option', { value: role.id }, role.name)));

  async function refresh() {
    const [team, users] = await Promise.all([api.get(`/api/restaurants/${rid}/team`), api.get('/api/users')]);
    if (stale()) return;
    const grantable = team.roles.filter((role) => role.grantable);
    const memberIds = new Set(team.members.map((member) => member.user_id));

    const memberRow = (member) =>
      h(
        'li',
        null,
        h(
          'div',
          { class: 'row' },
          h(
            'div',
            { class: 'grow' },
            h('strong', null, member.username, member.is_you && h('span', { class: 'chip' }, 'Tú')),
            h('div', { class: 'muted small' }, member.email || 'Sin email'),
          ),
          member.editable
            ? h('select', { class: 'compact', 'aria-label': `Rol de ${member.username}`, value: member.role.id, onchange: changeRole(member) }, grantable.map((role) => h('option', { value: role.id }, role.name)))
            : h('span', { class: 'chip' }, member.role.name),
          member.editable && h('button', { class: 'btn small danger-outline', type: 'button', onclick: remove(member), 'aria-label': `Quitar a ${member.username}` }, 'Quitar'),
        ),
      );

    const invitationRow = (invitation) =>
      h(
        'li',
        null,
        h(
          'div',
          { class: 'row' },
          h('div', { class: 'grow' }, h('strong', null, invitation.email), h('div', { class: 'muted small' }, `${invitation.role.name} · caduca el ${formatDateTime(invitation.expires_at)}`)),
          h('button', { class: 'btn small danger-outline', type: 'button', onclick: revoke(invitation), 'aria-label': `Revocar la invitación a ${invitation.email}` }, 'Revocar'),
        ),
      );

    const inviteForm = h(
      'form',
      {
        class: 'panel',
        onsubmit: onSubmit(async (data, f) => {
          const created = await api.post(`/api/restaurants/${rid}/invitations`, { email: data.email, role_id: Number(data.role_id) });
          lastInvitation = { ...created, link: `${location.origin}${location.pathname}#/invitacion/${created.token}` };
          f.reset();
          toast('Invitación creada');
          await refresh();
        }),
      },
      h('h2', null, 'Invitar a alguien'),
      field('Email', h('input', { name: 'email', type: 'email', required: true, maxlength: 254, autocomplete: 'off', placeholder: 'persona@ejemplo.com' })),
      field('Rol', roleSelect('role_id', grantable)),
      h('button', { class: 'btn', type: 'submit' }, 'Crear invitación'),
    );

    const available = users.filter((user) => !memberIds.has(user.id));
    const devForm = h(
      'form',
      {
        class: 'panel',
        onsubmit: onSubmit(async (data, f) => {
          await api.post(`/api/restaurants/${rid}/team`, { user_id: Number(data.user_id), role_id: Number(data.role_id) });
          f.reset();
          toast('Persona añadida al equipo');
          await refresh();
        }),
      },
      h('h2', null, 'Añadir una cuenta que ya existe'),
      h('p', { class: 'muted small' }, 'Solo para desarrollar: mientras no haya inicio de sesión, no se puede aceptar una invitación desde otro dispositivo, así que aquí se añade directamente.'),
      available.length
        ? [
            field('Cuenta', h('select', { name: 'user_id', required: true }, available.map((user) => h('option', { value: user.id }, user.username)))),
            field('Rol', roleSelect('role_id', grantable)),
            h('button', { class: 'btn secondary', type: 'submit' }, 'Añadir al equipo'),
          ]
        : h('p', { class: 'muted' }, 'No hay más cuentas que añadir.'),
    );

    replace(
      box,
      h('h2', null, 'Equipo'),
      h('ul', { class: 'list' }, team.members.map(memberRow)),
      team.invitations.length > 0 && [h('h2', null, 'Invitaciones pendientes'), h('ul', { class: 'list' }, team.invitations.map(invitationRow))],
      lastInvitation &&
        h(
          'div',
          { class: 'notice info' },
          h('p', null, `Invitación creada para ${lastInvitation.email} (${lastInvitation.role.name}).`),
          h('p', { class: 'muted small' }, 'Todavía no se envían correos. Si ya tiene cuenta con ese email, la verá en «Tus restaurantes». Si no, envíale este enlace:'),
          h('input', { type: 'text', readonly: true, value: lastInvitation.link, 'aria-label': 'Enlace de la invitación', onfocus: (event) => event.target.select() }),
        ),
      inviteForm,
      devForm,
    );
  }

  await refresh();
}
