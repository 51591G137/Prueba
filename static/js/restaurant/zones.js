/* Zonas del restaurante (terraza, sala, barra...): lista con alta en la pestaña Mesas y pantalla para editarlas. */
import { api } from '../core/api.js';
import { field, h, loading } from '../core/dom.js';
import { leave } from '../core/router.js';
import { confirmDialog, guarded, onSubmit, setScreen, toast } from '../core/ui.js';

const ZONE_TYPES = ['Interior', 'Terraza', 'Barra', 'Salón privado', 'Jardín'];

/* El bloque «Zonas» de la pestaña Mesas. onChange vuelve a pintar la pestaña. */
export function zonesPanel({ uid, rid, zones, onChange }) {
  return h(
    'section',
    null,
    h('h2', null, 'Zonas'),
    zones.length
      ? h(
          'ul',
          { class: 'list' },
          zones.map((zone) =>
            h(
              'li',
              null,
              h(
                'div',
                { class: 'row' },
                h('div', { class: 'grow' }, h('strong', null, zone.name), zone.location_type && h('div', { class: 'muted small' }, zone.location_type)),
                h('a', { class: 'btn small secondary', href: `#/u/${uid}/r/${rid}/zona/${zone.id}`, 'aria-label': `Editar la zona ${zone.name}` }, 'Editar'),
              ),
            ),
          ),
        )
      : h('p', { class: 'muted' }, 'Sin zonas. Crea alguna (terraza, sala...) para agrupar las mesas.'),
    h(
      'form',
      {
        class: 'panel',
        onsubmit: onSubmit(async (data, f) => {
          await api.post(`/api/restaurants/${rid}/facilities`, data);
          f.reset();
          toast('Zona creada');
          await onChange();
        }),
      },
      h('h2', null, 'Nueva zona'),
      field('Nombre', h('input', { name: 'name', type: 'text', required: true, maxlength: 80, autocomplete: 'off', placeholder: 'Terraza' })),
      field('Tipo (opcional)', h('input', { name: 'location_type', type: 'text', maxlength: 40, list: 'zone-types', autocomplete: 'off' })),
      h('datalist', { id: 'zone-types' }, ZONE_TYPES.map((value) => h('option', { value }))),
      h('button', { class: 'btn', type: 'submit' }, 'Crear zona'),
    ),
  );
}

export async function viewZone({ params, stale }) {
  const { uid, rid, zid } = params;
  const back = `#/u/${uid}/r/${rid}/mesas`;
  setScreen('Editar zona', back, loading());
  const zones = await api.get(`/api/restaurants/${rid}/facilities`);
  if (stale()) return;
  const zone = zones.find((z) => z.id === Number(zid));
  if (!zone) {
    setScreen('Editar zona', back, h('div', { class: 'notice' }, h('p', null, 'Esta zona ya no existe.'), h('a', { class: 'btn', href: back }, 'Volver a las mesas')));
    return;
  }

  const form = h(
    'form',
    {
      class: 'panel',
      onsubmit: onSubmit(async (data) => {
        await api.patch(`/api/facilities/${zid}`, data);
        toast('Cambios guardados');
        leave(back);
      }),
    },
    h('h2', null, zone.name),
    field('Nombre', h('input', { name: 'name', type: 'text', value: zone.name, required: true, maxlength: 80, autocomplete: 'off' })),
    field('Tipo (opcional)', h('input', { name: 'location_type', type: 'text', value: zone.location_type || '', maxlength: 40, list: 'zone-types', autocomplete: 'off' })),
    h('datalist', { id: 'zone-types' }, ZONE_TYPES.map((value) => h('option', { value }))),
    field('Descripción (opcional)', h('input', { name: 'description', type: 'text', value: zone.description || '', maxlength: 200, autocomplete: 'off' })),
    h('button', { class: 'btn', type: 'submit' }, 'Guardar cambios'),
  );

  const remove = guarded(async () => {
    const confirmed = await confirmDialog({
      title: `¿Eliminar la zona «${zone.name}»?`,
      message: 'Dejará de aparecer y sus mesas quedarán sin zona. Las mesas no se tocan más.',
      confirmLabel: 'Eliminar zona',
      danger: true,
    });
    if (!confirmed) return;
    await api.del(`/api/facilities/${zid}`);
    toast('Zona eliminada');
    leave(back);
  });

  setScreen('Editar zona', back, form, h('div', { class: 'danger-zone' }, h('button', { class: 'btn danger', type: 'button', onclick: remove }, 'Eliminar zona')));
}
