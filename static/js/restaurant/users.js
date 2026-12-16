/* Usuarios: elegir uno, crear, editar el nombre y eliminar la cuenta (se anonimiza; no se borran sus datos). */
import { api } from '../core/api.js';
import { field, h, listOf, loading } from '../core/dom.js';
import { leave, navigate } from '../core/router.js';
import { confirmDialog, guarded, onSubmit, setScreen, toast } from '../core/ui.js';

const TITLE = 'Gestión del restaurante';

export async function viewUsers({ stale }) {
  setScreen(TITLE, null, loading());
  const users = await api.get('/api/users');
  if (stale()) return;

  const form = h(
    'form',
    {
      class: 'panel',
      onsubmit: onSubmit(async (data) => {
        const user = await api.post('/api/users', data.email ? data : { username: data.username });
        toast('Usuario creado');
        navigate(`#/u/${user.id}`);
      }),
    },
    h('h2', null, 'Nuevo usuario'),
    field('Nombre de usuario', h('input', { name: 'username', type: 'text', required: true, maxlength: 80, autocomplete: 'off' })),
    field('Email (opcional)', h('input', { name: 'email', type: 'email', maxlength: 254, autocomplete: 'off', placeholder: 'Sirve para recibir invitaciones' })),
    h('button', { class: 'btn', type: 'submit' }, 'Crear usuario'),
  );

  const row = (user) =>
    h(
      'li',
      null,
      h(
        'div',
        { class: 'row' },
        h('a', { class: 'main', href: `#/u/${user.id}` }, h('strong', null, user.username)),
        h('a', { class: 'btn small secondary', href: `#/u/${user.id}/editar`, 'aria-label': `Editar a ${user.username}` }, 'Editar'),
      ),
    );

  setScreen(TITLE, null, h('h2', null, 'Elige un usuario'), listOf(users, row, 'Todavía no hay usuarios. Crea el primero.'), form);
}

export async function viewUserEdit({ params, stale }) {
  const { uid } = params;
  setScreen('Editar usuario', '#/', loading());
  const [user, restaurants] = await Promise.all([api.get(`/api/users/${uid}`), api.get(`/api/users/${uid}/restaurants`)]);
  if (stale()) return;

  const form = h(
    'form',
    {
      class: 'panel',
      onsubmit: onSubmit(async (data) => {
        await api.patch(`/api/users/${uid}`, data.email ? data : { username: data.username }); // el email vacío no lo borra
        toast('Cambios guardados');
        leave('#/');
      }),
    },
    h('h2', null, 'Nombre de usuario'),
    field('Nombre de usuario', h('input', { name: 'username', type: 'text', value: user.username, required: true, maxlength: 80 })),
    field('Email', h('input', { name: 'email', type: 'email', maxlength: 254, autocomplete: 'off', placeholder: 'Déjalo vacío para no cambiarlo' })),
    h('p', { class: 'muted small' }, 'Con este email te llegarán las invitaciones a restaurantes.'),
    h('button', { class: 'btn', type: 'submit' }, 'Guardar cambios'),
  );

  const remove = guarded(async () => {
    const n = restaurants.length;
    const confirmed = await confirmDialog({
      title: `¿Eliminar la cuenta de ${user.username}?`,
      message:
        `Sus comandas, facturas y reservas anteriores se conservan, pero sin su nombre.${n ? ` Dejará de pertenecer a sus restaurantes (${n}).` : ''} ` +
        'Si es el único propietario de algún restaurante, antes hay que nombrar a otro propietario. No se puede deshacer.',
      confirmLabel: 'Eliminar cuenta',
      danger: true,
    });
    if (!confirmed) return;
    await api.del(`/api/users/${uid}`);
    toast('Cuenta eliminada');
    leave('#/');
  });

  setScreen(
    'Editar usuario',
    '#/',
    form,
    h('div', { class: 'danger-zone' }, h('button', { class: 'btn danger', type: 'button', onclick: remove }, 'Eliminar cuenta')),
  );
}
