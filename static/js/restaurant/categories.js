/* Categorías de la carta: el bloque de la pestaña Menú y la pantalla para editar una (datos, horarios y platos).
   Archivada = retirada; «disponible ahora» = agotada o no; «se enseña en la carta» = visible o no; y los horarios dicen
   cuándo se enseña (sin horarios, siempre). */
import { api } from '../core/api.js';
import { field, h, loading, replace } from '../core/dom.js';
import { leave } from '../core/router.js';
import { confirmDialog, guarded, onSubmit, setScreen, toast } from '../core/ui.js';

const DAY_LABELS = ['L', 'M', 'X', 'J', 'V', 'S', 'D'];
const DAY_NAMES = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo'];

function categoryChips(category) {
  return [
    !category.active && h('span', { class: 'chip' }, 'Agotada'),
    !category.visible_menu && h('span', { class: 'chip' }, 'Oculta'),
    category.schedules.length > 0 && h('span', { class: category.visible_now ? 'chip free' : 'chip warn' }, category.visible_now ? 'Con horario' : 'Fuera de horario'),
  ];
}

/* El bloque «Categorías» de la pestaña Menú. onChange vuelve a pintar la pestaña. */
export function categoriesPanel({ uid, rid, categories, archived, onChange }) {
  const restore = (category) =>
    guarded(async () => {
      await api.post(`/api/categories/${category.id}/restore`);
      toast(`«${category.name}» vuelve a estar en la carta`);
      await onChange();
    });

  return h(
    'section',
    null,
    h('h2', null, 'Categorías'),
    categories.length
      ? h(
          'ul',
          { class: 'list' },
          categories.map((category) =>
            h(
              'li',
              null,
              h(
                'a',
                { class: 'row', href: `#/u/${uid}/r/${rid}/categoria/${category.id}` },
                h('div', { class: 'grow' }, h('strong', null, category.name), h('div', { class: 'muted small' }, `${category.item_ids.length} plato${category.item_ids.length === 1 ? '' : 's'}`)),
                h('div', { class: 'right' }, categoryChips(category)),
              ),
            ),
          ),
        )
      : h('p', { class: 'muted' }, 'Sin categorías. Crea alguna (desayunos, principales, postres...) para ordenar la carta.'),
    h(
      'form',
      {
        class: 'panel',
        onsubmit: onSubmit(async (data, f) => {
          await api.post(`/api/restaurants/${rid}/categories`, { name: data.name, position: categories.length });
          f.reset();
          toast('Categoría creada');
          await onChange();
        }),
      },
      h('h2', null, 'Nueva categoría'),
      field('Nombre', h('input', { name: 'name', type: 'text', required: true, maxlength: 80, autocomplete: 'off', placeholder: 'Desayunos' })),
      h('button', { class: 'btn', type: 'submit' }, 'Crear categoría'),
    ),
    archived.length > 0 &&
      h(
        'details',
        { class: 'archived' },
        h('summary', null, `Categorías retiradas (${archived.length})`),
        h('ul', { class: 'list' }, archived.map((category) => h('li', null, h('div', { class: 'row' }, h('div', { class: 'grow' }, h('strong', null, category.name)), h('button', { class: 'btn small secondary', type: 'button', onclick: restore(category), 'aria-label': `Restaurar ${category.name}` }, 'Restaurar'))))),
      ),
  );
}

export async function viewCategory({ params, stale }) {
  const { uid, rid, cid } = params;
  const back = `#/u/${uid}/r/${rid}/menu`;
  setScreen('Editar categoría', back, loading());
  const [category, items] = await Promise.all([api.get(`/api/categories/${cid}`), api.get(`/api/restaurants/${rid}/menu`)]);
  if (stale()) return;

  const form = h(
    'form',
    {
      class: 'panel',
      onsubmit: onSubmit(async (data) => {
        await api.patch(`/api/categories/${cid}`, { name: data.name, position: Number(data.position), active: data.active === 'on', visible_menu: data.visible_menu === 'on' });
        toast('Cambios guardados');
        leave(back);
      }),
    },
    h('h2', null, category.name),
    h(
      'div',
      { class: 'pair' },
      field('Nombre', h('input', { name: 'name', type: 'text', value: category.name, required: true, maxlength: 80, autocomplete: 'off' })),
      field('Orden', h('input', { name: 'position', type: 'number', value: category.position, required: true, min: 0, max: 9999, inputmode: 'numeric' })),
    ),
    h('label', { class: 'check' }, h('input', { type: 'checkbox', name: 'active', checked: category.active }), 'Disponible ahora'),
    h('p', { class: 'muted small' }, 'Desmárcalo cuando se agote todo lo de esta categoría: sus platos salen como no disponibles y, si no están en otra categoría, no se pueden pedir.'),
    h('label', { class: 'check' }, h('input', { type: 'checkbox', name: 'visible_menu', checked: category.visible_menu }), 'Se enseña en la carta'),
    h('button', { class: 'btn', type: 'submit' }, 'Guardar cambios'),
  );

  // Horarios: se editan en una lista y se guardan juntos (reemplazan a los anteriores)
  const schedules = category.schedules.map((s) => ({ days: [...s.days], starts_at: s.starts_at || '', ends_at: s.ends_at || '' }));
  const holder = h('div');

  function paintSchedules() {
    replace(
      holder,
      schedules.length === 0 && h('p', { class: 'muted' }, 'Sin horarios: la categoría se enseña siempre.'),
      schedules.map((schedule, index) =>
        h(
          'div',
          { class: 'schedule' },
          h(
            'div',
            { class: 'days' },
            DAY_LABELS.map((label, day) =>
              h(
                'label',
                { class: 'day' },
                h('input', {
                  type: 'checkbox',
                  checked: schedule.days.includes(day),
                  'aria-label': `${DAY_NAMES[day]} del horario ${index + 1}`,
                  onchange: (event) => {
                    schedule.days = event.target.checked ? [...schedule.days, day].sort() : schedule.days.filter((d) => d !== day);
                  },
                }),
                label,
              ),
            ),
          ),
          h(
            'div',
            { class: 'pair' },
            field('Desde', h('input', { type: 'time', value: schedule.starts_at, 'aria-label': `Desde, horario ${index + 1}`, onchange: (event) => (schedule.starts_at = event.target.value) })),
            field('Hasta', h('input', { type: 'time', value: schedule.ends_at, 'aria-label': `Hasta, horario ${index + 1}`, onchange: (event) => (schedule.ends_at = event.target.value) })),
          ),
          h('button', { class: 'btn small danger-outline', type: 'button', onclick: () => { schedules.splice(index, 1); paintSchedules(); } }, 'Quitar horario'),
        ),
      ),
    );
  }

  const saveSchedules = guarded(async () => {
    await api.put(`/api/categories/${cid}/schedules`, {
      schedules: schedules.map((s) => ({ days: s.days, starts_at: s.starts_at || null, ends_at: s.ends_at || null })),
    });
    toast('Horarios guardados');
  });

  const schedulePanel = h(
    'div',
    { class: 'panel' },
    h('h2', null, 'Horarios'),
    h('p', { class: 'muted small' }, 'Sin horarios, la categoría se enseña siempre. Con horarios, solo en esos días y horas (la hora del restaurante). El personal puede pedir un plato aunque no esté en horario.'),
    holder,
    h(
      'div',
      { class: 'actions' },
      h('button', { class: 'btn secondary', type: 'button', onclick: () => { schedules.push({ days: [0, 1, 2, 3, 4, 5, 6], starts_at: '', ends_at: '' }); paintSchedules(); } }, 'Añadir horario'),
      h('button', { class: 'btn', type: 'button', onclick: saveSchedules }, 'Guardar horarios'),
    ),
  );

  const byId = new Map(items.map((item) => [item.id, item]));
  const inside = category.item_ids.map((id) => byId.get(id)).filter(Boolean);
  const dishes = h(
    'div',
    { class: 'panel' },
    h('h2', null, 'Platos de esta categoría'),
    inside.length
      ? h('ul', { class: 'list' }, inside.map((item) => h('li', null, h('a', { class: 'row', href: `#/u/${uid}/r/${rid}/plato/${item.id}` }, h('strong', { class: 'grow' }, item.name)))))
      : h('p', { class: 'muted' }, 'Todavía no hay platos aquí. Elige las categorías de cada plato al editarlo.'),
  );

  const remove = guarded(async () => {
    const confirmed = await confirmDialog({
      title: `¿Retirar la categoría «${category.name}»?`,
      message: 'Dejará de aparecer en la carta. Los platos no se tocan y podrás restaurarla desde «Categorías retiradas».',
      confirmLabel: 'Retirar categoría',
      danger: true,
    });
    if (!confirmed) return;
    await api.del(`/api/categories/${cid}`);
    toast('Categoría retirada');
    leave(back);
  });

  setScreen('Editar categoría', back, form, schedulePanel, dishes, h('div', { class: 'danger-zone' }, h('button', { class: 'btn danger', type: 'button', onclick: remove }, 'Retirar categoría')));
  paintSchedules();
}
