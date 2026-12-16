/* Mesas: lista agrupada por zonas con su estado (libre/ocupada), alta, edición y eliminación (se archivan, no se borran). */
import { api } from '../core/api.js';
import { field, h, loading, replace } from '../core/dom.js';
import { people } from '../core/format.js';
import { leave } from '../core/router.js';
import { confirmDialog, guarded, onSubmit, setScreen, toast } from '../core/ui.js';
import { tableChip } from './status.js';
import { zonesPanel } from './zones.js';

const zoneSelect = (zones, current) =>
  h(
    'select',
    { name: 'facility_id', value: current ?? '' },
    h('option', { value: '' }, 'Sin zona'),
    zones.map((zone) => h('option', { value: zone.id }, zone.name)),
  );

export async function tablesTab({ uid, rid, box, stale, access }) {
  const canManage = access.can('tables.manage');

  async function refresh() {
    const [tables, zones] = await Promise.all([api.get(`/api/restaurants/${rid}/tables`), api.get(`/api/restaurants/${rid}/facilities`)]);
    if (stale()) return;

    const row = (table) =>
      h(
        'li',
        null,
        h(
          'div',
          { class: 'row' },
          h('a', { class: 'main', href: `#/u/${uid}/r/${rid}/mesa/${table.id}` }, h('strong', null, table.name), h('div', { class: 'muted small' }, people(table.capacity))),
          tableChip(table.status),
          canManage && h('a', { class: 'btn small secondary', href: `#/u/${uid}/r/${rid}/mesa/${table.id}/editar`, 'aria-label': `Editar ${table.name}` }, 'Editar'),
        ),
      );

    // Un grupo por zona y, al final, las mesas sin zona. Sin zonas, una sola lista sin títulos.
    const groups = zones.map((zone) => [zone.name, tables.filter((t) => t.facility_id === zone.id)]);
    const loose = tables.filter((t) => !zones.some((z) => z.id === t.facility_id));
    if (loose.length || !groups.length) groups.push([groups.length ? 'Sin zona' : null, loose]);
    const lists = groups
      .filter(([, items]) => items.length || !zones.length)
      .map(([name, items]) =>
        h('section', null, name && h('h3', { class: 'group-title' }, name), h('ul', { class: 'list' }, items.length ? items.map(row) : h('li', { class: 'empty' }, 'Este restaurante aún no tiene mesas.'))),
      );

    const form = h(
      'form',
      {
        class: 'panel',
        onsubmit: onSubmit(async (data, f) => {
          await api.post(`/api/restaurants/${rid}/tables`, data);
          f.reset();
          toast('Mesa añadida');
          await refresh();
        }),
      },
      h('h2', null, 'Nueva mesa'),
      h(
        'div',
        { class: 'pair' },
        field('Nombre', h('input', { name: 'name', type: 'text', required: true, maxlength: 40, placeholder: 'Mesa 1', autocomplete: 'off' })),
        field('Personas', h('input', { name: 'capacity', type: 'number', required: true, min: 1, max: 50, value: 4, inputmode: 'numeric' })),
      ),
      zones.length > 0 && field('Zona', zoneSelect(zones, '')),
      h('button', { class: 'btn', type: 'submit' }, 'Añadir mesa'),
    );

    replace(box, lists, canManage && form, canManage && zonesPanel({ uid, rid, zones, onChange: refresh }));
  }

  await refresh();
}

export async function viewTableEdit({ params, stale }) {
  const { uid, rid, tid } = params;
  const back = `#/u/${uid}/r/${rid}/mesas`;
  setScreen('Editar mesa', back, loading());
  const [table, zones] = await Promise.all([api.get(`/api/tables/${tid}`), api.get(`/api/restaurants/${rid}/facilities`)]);
  if (stale()) return;

  const form = h(
    'form',
    {
      class: 'panel',
      onsubmit: onSubmit(async (data) => {
        await api.patch(`/api/tables/${tid}`, data);
        toast('Cambios guardados');
        leave(back);
      }),
    },
    h('h2', null, table.name),
    h(
      'div',
      { class: 'pair' },
      field('Nombre', h('input', { name: 'name', type: 'text', value: table.name, required: true, maxlength: 40, autocomplete: 'off' })),
      field('Personas', h('input', { name: 'capacity', type: 'number', value: table.capacity, required: true, min: 1, max: 50, inputmode: 'numeric' })),
    ),
    zones.length > 0 && field('Zona', zoneSelect(zones, table.facility_id)),
    h('button', { class: 'btn', type: 'submit' }, 'Guardar cambios'),
  );

  const occupied = table.status === 'ocupada';
  const remove = guarded(async () => {
    const confirmed = await confirmDialog({
      title: `¿Eliminar ${table.name}?`,
      message: table.reservations
        ? `Dejará de aparecer y sus reservas futuras (${table.reservations}) se cancelarán. Las comandas y facturas que ya tiene se conservan.`
        : 'Dejará de aparecer. Las comandas y facturas que ya tiene se conservan.',
      confirmLabel: 'Eliminar mesa',
      danger: true,
    });
    if (!confirmed) return;
    await api.del(`/api/tables/${tid}`);
    toast('Mesa eliminada');
    leave(back);
  });

  setScreen(
    'Editar mesa',
    back,
    form,
    h(
      'div',
      { class: 'danger-zone' },
      occupied && h('p', { class: 'muted' }, 'No se puede eliminar mientras esté ocupada: cobra o cancela antes sus platos pendientes.'),
      h('button', { class: 'btn danger', type: 'button', disabled: occupied, onclick: remove }, 'Eliminar mesa'),
    ),
  );
}
