/* Llamadas al servidor. Todas devuelven el JSON o lanzan un Error con un mensaje legible. */

/* Quién hace las peticiones. Sin login, la app de restaurantes lo declara con la cabecera X-User-Id y el servidor se lo
   cree (es una simulación: sirve para que los permisos funcionen ya como lo harán con login). La app de clientes no
   declara a nadie. */
let actor = null;
export const setActor = (userId) => {
  actor = userId == null ? null : String(userId);
};

async function request(path, { method = 'GET', body } = {}) {
  let res;
  try {
    res = await fetch(path, {
      method,
      headers: { ...(body ? { 'Content-Type': 'application/json' } : {}), ...(actor ? { 'X-User-Id': actor } : {}) },
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch (err) {
    throw new Error('No hay conexión con el servidor. Comprueba tu conexión e inténtalo de nuevo.');
  }
  let data = null;
  try {
    data = await res.json();
  } catch (err) {
    /* la respuesta no traía JSON */
  }
  if (!res.ok) {
    throw new Error((data && data.error) || `El servidor respondió con un error (${res.status}). Inténtalo de nuevo.`);
  }
  return data;
}

export const api = {
  get: (path) => request(path),
  post: (path, body = {}) => request(path, { method: 'POST', body }),
  patch: (path, body = {}) => request(path, { method: 'PATCH', body }),
  put: (path, body = {}) => request(path, { method: 'PUT', body }),
  del: (path) => request(path, { method: 'DELETE' }),
};
