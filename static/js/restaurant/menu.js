/* Menú del restaurante: carta, alta de platos, edición y retirada (se archivan, no se borran; se pueden restaurar), y sus
   categorías. Quien no puede gestionar el menú solo ve la carta. */
import { api } from '../core/api.js';
import { getAccess } from '../core/access.js';
import { field, h, listOf, loading, replace } from '../core/dom.js';
import { leave } from '../core/router.js';
import { confirmDialog, guarded, onSubmit, setScreen, toast } from '../core/ui.js';
import { menuList } from '../components/menu-list.js';
import { categoriesPanel } from './categories.js';

export async function menuTab({ uid, rid, box, stale, access }) {
  const canManage = access.can('menu.manage');

  const restore = (item) =>
    guarded(async () => {
      await api.post(`/api/menu/${item.id}/restore`);
      toast(`«${item.name}» vuelve a estar en el menú`);
      await refresh();
    });

  async function refresh() {
    const base = `/api/restaurants/${rid}`;
    const [items, archived, categories, archivedCategories] = await Promise.all([
      api.get(`${base}/menu`),
      canManage ? api.get(`${base}/menu?archived=1`) : [],
      canManage ? api.get(`${base}/categories`) : [],
      canManage ? api.get(`${base}/categories?archived=1`) : [],
    ]);
    if (stale()) return;

    const form = h(
      'form',
      {
        class: 'panel',
        onsubmit: onSubmit(async (data, f) => {
          await api.post(`${base}/menu`, { name: data.name, description: data.description, price: data.price, necesita_cocina: data.necesita_cocina === 'on' });
          f.reset();
          toast('Añadido al menú');
          await refresh();
        }),
      },
      h('h2', null, 'Nuevo plato'),
      field('Nombre', h('input', { name: 'name', type: 'text', required: true, maxlength: 120, autocomplete: 'off' })),
      field('Descripción (opcional)', h('input', { name: 'description', type: 'text', maxlength: 300, autocomplete: 'off' })),
      field('Precio (€)', h('input', { name: 'price', type: 'number', required: true, min: 0, step: '0.01', inputmode: 'decimal' })),
      h('label', { class: 'check' }, h('input', { type: 'checkbox', name: 'necesita_cocina', checked: true }), 'Se prepara en cocina'),
      h('button', { class: 'btn', type: 'submit' }, 'Añadir al menú'),
    );

    replace(
      box,
      menuList(items, canManage ? 'El menú está vacío. Añade el primer plato abajo.' : 'El menú está vacío.', canManage ? { hrefFor: (item) => `#/u/${uid}/r/${rid}/plato/${item.id}` } : {}),
      canManage && form,
      canManage && categoriesPanel({ uid, rid, categories, archived: archivedCategories, onChange: refresh }),
      canManage &&
        archived.length > 0 &&
        h(
          'details',
          { class: 'archived' },
          h('summary', null, `Platos retirados (${archived.length})`),
          h('p', { class: 'muted small' }, 'No aparecen en el menú ni se pueden pedir. Las comandas y facturas antiguas los conservan.'),
          listOf(
            archived,
            (item) =>
              h(
                'li',
                null,
                h(
                  'div',
                  { class: 'row' },
                  h('div', { class: 'grow' }, h('strong', null, item.name)),
                  h('button', { class: 'btn small secondary', type: 'button', onclick: restore(item), 'aria-label': `Restaurar ${item.name}` }, 'Restaurar'),
                ),
              ),
            '',
          ),
        ),
    );
  }

  await refresh();
}

export async function viewItemEdit({ params, stale }) {
  const { uid, rid, iid } = params;
  const back = `#/u/${uid}/r/${rid}/menu`;
  setScreen('Editar plato', back, loading());
  const access = await getAccess(uid, rid);
  if (!access.can('menu.manage')) {
    setScreen('Editar plato', back, h('div', { class: 'notice' }, h('p', null, 'Tu rol no puede editar el menú.'), h('a', { class: 'btn', href: back }, 'Volver al menú')));
    return;
  }
  const [item, categories] = await Promise.all([api.get(`/api/menu/${iid}`), api.get(`/api/restaurants/${rid}/categories`)]);
  if (stale()) return;

  const form = h(
    'form',
    {
      class: 'panel',
      onsubmit: onSubmit(async (data, f) => {
        const categoryIds = [...f.querySelectorAll('input[name="category"]:checked')].map((input) => Number(input.value));
        await api.patch(`/api/menu/${iid}`, {
          name: data.name,
          description: data.description,
          price: data.price,
          active: data.active === 'on',
          necesita_cocina: data.necesita_cocina === 'on',
        });
        await api.put(`/api/menu/${iid}/categories`, { categories: categoryIds });
        toast('Cambios guardados');
        leave(back);
      }),
    },
    h('h2', null, item.name),
    field('Nombre', h('input', { name: 'name', type: 'text', value: item.name, required: true, maxlength: 120, autocomplete: 'off' })),
    field('Descripción (opcional)', h('input', { name: 'description', type: 'text', value: item.description || '', maxlength: 300, autocomplete: 'off' })),
    field('Precio (€)', h('input', { name: 'price', type: 'number', value: item.price.toFixed(2), required: true, min: 0, step: '0.01', inputmode: 'decimal' })),
    h('p', { class: 'muted small' }, 'Si cambias el precio, las comandas y facturas ya hechas conservan el precio con el que se pidieron.'),
    h('label', { class: 'check' }, h('input', { type: 'checkbox', name: 'active', checked: item.active }), 'Disponible ahora'),
    h('p', { class: 'muted small' }, 'Desmárcalo cuando se agote: no se podrá pedir hasta que lo vuelvas a marcar.'),
    h('label', { class: 'check' }, h('input', { type: 'checkbox', name: 'necesita_cocina', checked: item.necesita_cocina }), 'Se prepara en cocina'),
    h('p', { class: 'muted small' }, 'Si lo desmarcas (una bebida, por ejemplo), no sale en la pantalla de cocina.'),
    categories.length > 0 && [
      h('h3', { class: 'group-title' }, 'Categorías'),
      categories.map((category) =>
        h('label', { class: 'check' }, h('input', { type: 'checkbox', name: 'category', value: category.id, checked: item.category_ids.includes(category.id) }), category.name),
      ),
      h('p', { class: 'muted small' }, 'Un plato puede estar en varias categorías. Sin ninguna, sale al final de la carta.'),
    ],
    h('button', { class: 'btn', type: 'submit' }, 'Guardar cambios'),
  );

  const remove = guarded(async () => {
    const confirmed = await confirmDialog({
      title: `¿Retirar «${item.name}»?`,
      message: 'Dejará de aparecer en el menú y no se podrá pedir. Las comandas y facturas ya hechas no cambian. Podrás volver a ponerlo desde «Platos retirados».',
      confirmLabel: 'Retirar plato',
      danger: true,
    });
    if (!confirmed) return;
    await api.del(`/api/menu/${iid}`);
    toast('Plato retirado');
    leave(back);
  });

  setScreen('Editar plato', back, form, h('div', { class: 'danger-zone' }, h('button', { class: 'btn danger', type: 'button', onclick: remove }, 'Retirar plato')));
}
