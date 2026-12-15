/* Staff authentication (email + password), registration, profile editing, and password recovery. */
import { api } from '../core/api.js';
import { field, h, loading } from '../core/dom.js';
import { leave, navigate } from '../core/router.js';
import { confirmDialog, guarded, onSubmit, setScreen, toast } from '../core/ui.js';

const TITLE = 'Gestión del restaurante';

export async function viewUsers({ stale }) {
  setScreen(TITLE, null, loading());
  const me = await api.get('/api/auth/me').catch(() => null);
  if (stale()) return;
  if (me && me.id) {
    navigate(`#/u/${me.id}`, { replace: true });
    return;
  }

  const loginForm = h(
    'form',
    {
      class: 'panel',
      onsubmit: onSubmit(async (data) => {
        const res = await api.post('/api/auth/login', data);
        if (res.token) localStorage.setItem('staff_token', res.token);
        toast(`Sesión iniciada como ${res.user.username}`);
        navigate(`#/u/${res.user.id}`);
      }),
    },
    h('h2', null, 'Iniciar sesión'),
    field('Correo electrónico', h('input', { name: 'email', type: 'email', required: true, maxlength: 254, autocomplete: 'email' })),
    field('Contraseña', h('input', { name: 'password', type: 'password', required: true, maxlength: 128, autocomplete: 'current-password' })),
    h('button', { class: 'btn', type: 'submit' }, 'Entrar'),
    h('p', { class: 'small muted', style: 'margin-top: 1rem;' }, h('a', { href: '#/olvide-clave' }, '¿Has olvidado tu contraseña?')),
  );

  const registerForm = h(
    'form',
    {
      class: 'panel',
      onsubmit: onSubmit(async (data) => {
        await api.post('/api/users', data);
        const res = await api.post('/api/auth/login', { email: data.email, password: data.password });
        if (res.token) localStorage.setItem('staff_token', res.token);
        toast('Cuenta creada y sesión iniciada');
        navigate(`#/u/${res.user.id}`);
      }),
    },
    h('h2', null, 'Crear cuenta'),
    field('Nombre (para mostrar)', h('input', { name: 'username', type: 'text', required: true, maxlength: 80, autocomplete: 'name' })),
    field('Correo electrónico', h('input', { name: 'email', type: 'email', required: true, maxlength: 254, autocomplete: 'email' })),
    field('Contraseña (mínimo 8 caracteres)', h('input', { name: 'password', type: 'password', required: true, minlength: 8, maxlength: 128, autocomplete: 'new-password' })),
    h('button', { class: 'btn secondary', type: 'submit' }, 'Crear y entrar'),
  );

  setScreen(
    TITLE,
    null,
    loginForm,
    h('details', { class: 'panel' }, h('summary', null, '¿Primera vez? Crea tu cuenta aquí'), registerForm),
  );
}

export async function viewUserEdit({ params, stale }) {
  const { uid } = params;
  setScreen('Editar cuenta', `#/u/${uid}`, loading());
  const [user, restaurants, me] = await Promise.all([
    api.get(`/api/users/${uid}`),
    api.get(`/api/users/${uid}/restaurants`),
    api.get('/api/auth/me').catch(() => null),
  ]);
  if (stale()) return;

  const currentEmail = me && String(me.id) === String(uid) ? me.email || '' : '';

  const form = h(
    'form',
    {
      class: 'panel',
      onsubmit: onSubmit(async (data) => {
        const payload = { username: data.username };
        if (data.email && data.email.trim()) payload.email = data.email.trim();
        if (data.password && data.password.trim()) payload.password = data.password;
        await api.patch(`/api/users/${uid}`, payload);
        toast('Cambios guardados');
        leave(`#/u/${uid}`);
      }),
    },
    h('h2', null, 'Datos de la cuenta'),
    field('Nombre (para mostrar)', h('input', { name: 'username', type: 'text', value: user.username, required: true, maxlength: 80 })),
    field('Correo electrónico', h('input', { name: 'email', type: 'email', value: currentEmail, maxlength: 254 })),
    field('Nueva contraseña (opcional)', h('input', { name: 'password', type: 'password', minlength: 8, maxlength: 128, placeholder: 'Dejar en blanco para conservar la actual' })),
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
    localStorage.removeItem('staff_token');
    await api.post('/api/auth/logout').catch(() => null);
    toast('Cuenta eliminada');
    navigate('#/', { replace: true });
  });

  setScreen(
    'Editar cuenta',
    `#/u/${uid}`,
    form,
    h('div', { class: 'danger-zone' }, h('button', { class: 'btn danger', type: 'button', onclick: remove }, 'Eliminar cuenta')),
  );
}

export async function viewForgotPassword() {
  const form = h(
    'form',
    {
      class: 'panel',
      onsubmit: onSubmit(async (data) => {
        await api.post('/api/auth/forgot-password', data);
        toast('Si el correo está registrado, recibirás un enlace');
        navigate('#/');
      }),
    },
    h('h2', null, 'Recuperar contraseña'),
    h('p', { class: 'muted' }, 'Introduce tu correo y te enviaremos un enlace válido durante 1 hora para restablecerla.'),
    field('Correo electrónico', h('input', { name: 'email', type: 'email', required: true, maxlength: 254, autocomplete: 'email' })),
    h('button', { class: 'btn', type: 'submit' }, 'Enviar enlace'),
  );

  setScreen('Recuperar contraseña', '#/', form);
}

export async function viewResetPassword() {
  const hashParts = location.hash.split('?');
  const query = new URLSearchParams(hashParts[1] || '');
  const urlToken = query.get('token') || '';

  const form = h(
    'form',
    {
      class: 'panel',
      onsubmit: onSubmit(async (data) => {
        await api.post('/api/auth/reset-password', {
          token: data.token || urlToken,
          password: data.password,
        });
        toast('Contraseña restablecida con éxito. Ya puedes iniciar sesión.');
        navigate('#/');
      }),
    },
    h('h2', null, 'Nueva contraseña'),
    !urlToken && field('Token de restablecimiento', h('input', { name: 'token', type: 'text', required: true })),
    field('Nueva contraseña (mínimo 8 caracteres)', h('input', { name: 'password', type: 'password', required: true, minlength: 8, maxlength: 128, autocomplete: 'new-password' })),
    h('button', { class: 'btn', type: 'submit' }, 'Guardar nueva contraseña'),
  );

  setScreen('Restablecer contraseña', '#/', form);
}
