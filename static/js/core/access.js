/* Qué puede hacer quien está usando la app en un restaurante (su rol y privilegios). La pantalla muestra o esconde botones
   con esto; quien de verdad decide es el servidor, que comprueba los mismos privilegios en cada petición. */
import { api } from './api.js';

const cache = new Map();

function build(me) {
  const privileges = new Set(me.privileges);
  const can = (code) => me.all_privileges || privileges.has(code);
  return { ...me, can, canAny: (...codes) => codes.some(can), kitchenOnly: me.kitchen_only };
}

export function getAccess(uid, rid) {
  const key = `${uid}:${rid}`;
  if (!cache.has(key)) {
    cache.set(
      key,
      api.get(`/api/restaurants/${rid}/me`).then(build, (err) => {
        cache.delete(key);
        throw err;
      }),
    );
  }
  return cache.get(key);
}

/* Olvida lo guardado: se llama al entrar en un restaurante y al cambiar roles, para no usar permisos viejos. */
export const forgetAccess = () => cache.clear();
