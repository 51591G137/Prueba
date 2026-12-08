# Mi Restaurante (versión de prueba)

Un servidor Flask (Python) con dos apps web hechas en JavaScript, y dos APK de Android que solo
abren cada una de ellas. Primera versión a propósito **sin contraseñas ni permisos**: se elige el
usuario (o el cliente) de una lista.

| App | Dirección | Qué permite |
|---|---|---|
| Gestión | `/restaurante/` | Usuarios (crear, renombrar, eliminar la cuenta); restaurantes (quien lo crea queda como propietario); mesas con estado libre u ocupada; menú con platos disponibles o agotados, retirados y restaurables; comandas por mesa que se pueden ampliar; **estado de cada plato** (pedido, en preparación, listo para servir, servido); **facturar todo o plato a plato** y cobrar con un método de pago; anular facturas pendientes; métodos de pago; reservas por fecha y hora, que se pueden cancelar |
| Reservas | `/cliente/` | Crear clientes; ver restaurantes, mesas y menú (con los platos agotados marcados); reservar mesa para una fecha y hora; ver, cambiar y cancelar sus reservas |

## Cómo funciona

**En el uso normal no se borra ninguna fila de la base de datos.** Lo que se «elimina» se archiva (queda con
una fecha en `deleted_at` y deja de verse) o se cancela/anula (queda con su estado y su fecha). Así el historial
siempre es coherente.

### Una mesa

1. Una mesa está **ocupada** mientras tenga algún plato (no cancelado) con unidades sin cobrar; si no, está **libre**.
   El estado no se guarda: se calcula, así nunca queda desincronizado.
2. Una mesa puede tener varias comandas y cada comanda varios platos. **Cada plato tiene su propio estado**:
   pedido → en preparación → listo para servir → servido (o cancelado). La comanda no tiene estado propio: se
   deduce del plato menos avanzado.
3. **Se pueden añadir platos a una comanda en cualquier momento**, también con facturas pendientes. Un plato se
   puede **quitar** (baja su cantidad; con 0 queda cancelado) mientras no esté ya en una factura.
4. **Facturar**: «Facturar todo» junta lo que falta por facturar, o «Elegir platos para facturar» deja escoger
   platos y unidades (una línea se puede repartir entre varias facturas). Una mesa puede tener varias facturas
   pendientes. Nunca se factura más de lo pedido.
5. **Cobrar** con un método de pago marca la factura como pagada. Cuando todo lo pedido está cobrado, la mesa
   queda libre. **Anular** una factura pendiente la conserva como registro (con quién y cuándo) y sus platos
   vuelven a estar sin facturar. Una factura cobrada no se puede anular.
6. **Cambiar el precio de un plato** no toca nada anterior: cada línea de comanda y de factura guarda copia del
   nombre y del precio. Si se piden más unidades después de cambiar el precio, van en una línea nueva al precio
   actual; si el precio no ha cambiado y la línea sigue en «pedido», se suman.

### Qué pasa al eliminar

| Qué | Qué ocurre | Cuándo no se puede |
|---|---|---|
| **Plato** | Se archiva; se puede restaurar desde «Platos retirados» (o volver a crear con el mismo nombre, con ID nuevo) | Mientras esté en platos sin cobrar |
| **Mesa** | Se archiva; sus reservas futuras se cancelan; sus comandas y facturas se conservan | Si está ocupada |
| **Restaurante** | Se archiva y todo lo de dentro queda oculto; sus reservas futuras se cancelan (solo en la API: sin pantalla todavía) | Con mesas ocupadas |
| **Método de pago** | Se archiva; las facturas ya cobradas lo siguen mostrando | — |
| **Comanda** | Se cancela entera (cada plato queda «cancelado») | Si algún plato ya está en una factura |
| **Factura** | Se anula (no se borra) | Si ya está cobrada o anulada |
| **Reserva** | Se cancela (no se borra); la franja queda libre | Si ya estaba cancelada |
| **Cuenta de usuario** | Se anonimiza («Usuario eliminado», sin email ni contraseña) y termina su pertenencia a los restaurantes. Sus comandas y facturas conservan el autor. Volver a registrarse con el mismo email crea una cuenta nueva | Si es el único propietario de algún restaurante |
| **Cliente** | Se anonimiza («Cliente eliminado») y sus reservas futuras se cancelan (solo en la API) | — |

«Futuras» se decide con la hora local del restaurante (`restaurants.timezone`, por defecto `Europe/Madrid`).

### Roles y permisos (preparado, todavía sin comprobar)

El esquema ya incluye roles (propietario, encargado, camarero y cocinero), privilegios e invitaciones, y los
datos de partida los inserta la migración. Quien crea un restaurante queda como **propietario**, y la cuenta del
último propietario de un restaurante no se puede eliminar. Hasta que llegue el login, **la app todavía no comprueba
permisos** y no hay acciones para dar o quitar roles.

## Estructura

```
app.py                       punto de entrada (Render: gunicorn app:app)
requirements.txt             dependencias con versiones fijadas
.python-version              Python 3.13 para Render
backend/                     el servidor, un módulo por tema
  core/                      base de datos, errores, validación, bloqueos de fila, utilidades
  users/ customers/ restaurants/ tables/ menu/ payments/ orders/ billing/ reservations/ access/
      models.py              tablas
      service.py             reglas de negocio (qué se puede y qué no)
      routes.py              direcciones de la API (traducen HTTP a llamadas al servicio)
  access/                    roles, privilegios, pertenencia a restaurantes e invitaciones (sin rutas todavía)
  pages.py  routes.py        páginas HTML y registro de módulos
migrations/                  cambios de la base de datos (se aplican solos al arrancar)
static/
  restaurante.html  cliente.html  index.html
  css/                       base.css (colores, cabecera) y components.css (listas, botones, chips...)
  js/core/                   lo común: dom, api, router, ui, formato
  js/components/             piezas reutilizables: carta, selector de fecha y hora, cantidades
  js/restaurant/  js/customer/   una app cada una; main.js lista sus pantallas
docs/schema.dbml             el esquema real de la base de datos, en DBML
tests/                       pruebas
.github/workflows/build-apk.yml
```

## Probar en el ordenador

```bash
python -m venv .venv
source .venv/bin/activate          # en Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py                      # abre http://127.0.0.1:5000
```

Sin configurar nada usa un SQLite local (`app.db`, ignorado por git). Las tablas se crean solas.

Pruebas (desde la raíz del repositorio):

```bash
python tests/test_api.py           # API: reglas de negocio, validaciones, archivado, facturas, reservas, cuentas
python tests/test_migrations.py    # migraciones, datos de partida, claves foráneas, índices únicos parciales
python tests/test_schema_doc.py    # docs/schema.dbml coincide con los modelos
```

Las dos primeras también se pueden ejecutar contra PostgreSQL con una base **vacía**
(`TEST_DATABASE_URL=postgresql://usuario:clave@host/base python tests/test_api.py postgres`); con PostgreSQL,
`test_api.py` prueba además reservas, facturas y cobros simultáneos (dos personas a la vez).

Prueba de navegador, de punta a punta (necesita `pip install playwright && playwright install chromium`):

```bash
python tests/e2e_browser.py        # recorre las dos apps en Chromium y falla ante cualquier error de JavaScript
```

## Render

Configuración del servicio web (la que ya tienes): **Build Command** `pip install -r requirements.txt`,
**Start Command** `gunicorn app:app`. `.python-version` fija Python 3.13; si en Render tienes definida
una variable `PYTHON_VERSION`, esa tiene prioridad.

### Que los datos no se pierdan (importante)

En el plan gratuito de Render el disco se borra cada vez que el servicio se duerme (a los 15 minutos
sin visitas) o se reinicia. Con SQLite **todos los datos desaparecerían**. Para conservarlos hace falta
un Postgres:

1. En Render: **New +** > **PostgreSQL** > plan **Free**.
2. Copia su **Internal Database URL**.
3. En tu servicio web: **Environment** > añade `DATABASE_URL` con esa URL > guarda (se vuelve a desplegar).

El Postgres gratuito de Render caduca a los 30 días de crearlo; para algo duradero sirve cualquier otro
Postgres: basta con poner su URL `postgresql://...` en `DATABASE_URL`.

### ⚠ Al pasar de la versión 2 a esta se borran los datos de prueba

La migración `0002` es de **reinicio**: borra las tablas de la app (las de las versiones anteriores y las que
dependen de ellas por clave foránea), crea el esquema v3 desde cero e inserta los datos de partida (privilegios y
los roles propietario, encargado, camarero y cocinero). **Cualquier otra tabla de la base de datos no se toca**
(tampoco la `alembic_version` de otra app), así que puedes compartir el Postgres gratuito con otra app mientras no
use tablas con los mismos nombres que esta (`users`, `customers`, `restaurants`, `tables`, `items`, `orders`, `bills`,
`reservations`, `roles`...); esas sí se borrarían. Después tendrás que volver a crear usuarios, restaurantes, mesas y
menú. **Es la última migración que borra datos**: las siguientes conservarán lo que haya.

Esta migración se ejecuta **la primera vez que la app arranca sobre una base de datos que no tiene su propio
historial** (ver más abajo), aunque la base ya tuviera tablas de esta app de una versión anterior.

Las páginas y los scripts se sirven con `Cache-Control: no-cache`, así que tras desplegar, el navegador y la app
Android cargan siempre la versión nueva.

## Base de datos y migraciones

Los cambios de la base de datos se guardan como migraciones en `migrations/versions/` y **se aplican
solas al arrancar la app** (en local y en Render). Para cambiar la base de datos:

1. Edita el modelo (`backend/<módulo>/models.py`).
2. Genera la migración: `flask --app app db migrate -m "descripción" --rev-id 0003` (el siguiente número libre).
3. Revisa el archivo creado (por ejemplo, que los valores por defecto booleanos usen `sa.true()`/`sa.false()`, que
   entienden tanto PostgreSQL como SQLite) y súbelo con el resto. Al desplegar se aplica sola.
4. Actualiza `docs/schema.dbml` (`python tests/test_schema_doc.py` avisa si no coincide) y prueba las migraciones
   también con PostgreSQL.

El generador de migraciones ignora las tablas que no están en los modelos (por ejemplo las de otra app que
comparta la base), así que nunca propone borrarlas. Si quitas un modelo y quieres borrar también su tabla,
escribe el `op.drop_table(...)` a mano en la migración.

`AUTO_MIGRATE=0` desactiva la migración automática al arrancar.

### El historial de migraciones tiene su propia tabla

Alembic anota qué migraciones se han aplicado en una tabla, y por defecto se llama `alembic_version`, la misma para
todos los proyectos. Si otro juego de migraciones ha usado antes esa base de datos, deja ahí una revisión que este
código no conoce y el arranque se cae con `Can't locate revision identified by '0003'` (así falló el primer despliegue
de la v3 en Render). Por eso **esta app guarda su historial en `alembic_version_mi_restaurante`** (constante
`VERSION_TABLE` en `backend/__init__.py`) y no lee ni cambia la `alembic_version` de nadie. Si en Render ves ese mismo
error con la tabla propia, es que el código desplegado es más antiguo que la base de datos: despliega el commit más
reciente.

## Construir los APK

Sin cambios respecto a la versión anterior: **Actions** > **Construir APKs** > **Run workflow**. **No hace
falta reconstruirlos** al cambiar el código, porque abren la web de Render; solo si cambias el nombre, el
identificador o la URL del workflow. Son APK de depuración: si ya tienes uno instalado, desinstálalo antes de
instalar el nuevo.

## API

Todas devuelven JSON. Los errores tienen la forma `{"error": "mensaje"}` con código 400 (datos no válidos),
404 (no existe, o está archivado) o 409 (la acción no es posible en este momento).

| Método y ruta | Descripción |
|---|---|
| `GET POST /api/users` · `GET PATCH DELETE /api/users/<id>` | Usuarios (`username`, `email` opcional); `DELETE` anonimiza la cuenta (409 si es el único propietario de un restaurante) |
| `GET POST /api/customers` · `GET DELETE /api/customers/<id>` | Clientes; `DELETE` los anonimiza y cancela sus reservas futuras |
| `GET POST /api/users/<id>/restaurants` | Restaurantes de un usuario / crear uno (el usuario queda como propietario; `timezone` opcional) |
| `GET /api/restaurants` · `GET PATCH DELETE /api/restaurants/<id>` | Todos los restaurantes / uno; `DELETE` lo archiva (409 con mesas ocupadas) |
| `GET POST /api/restaurants/<id>/tables` | Mesas con `status` libre u ocupada. Con `?date=AAAA-MM-DD&time=HH:MM` añade `reserved` (y `exclude_reservation=<id>`) |
| `GET PATCH DELETE /api/tables/<id>` | Una mesa (incluye `pending_bills` y nº de `reservations` futuras); `DELETE` la archiva (409 si está ocupada) |
| `GET POST /api/restaurants/<id>/menu` | Platos activos; con `?archived=1`, los retirados. Crear: `name`, `price`, `description`, `active` |
| `GET PATCH DELETE /api/menu/<id>` · `POST /api/menu/<id>/restore` | Un plato; `DELETE` lo archiva (409 si está en platos sin cobrar); `restore` lo recupera |
| `GET POST /api/restaurants/<id>/payment-methods` · `DELETE /api/payment-methods/<id>` | Métodos de pago; `DELETE` los archiva |
| `GET POST /api/tables/<id>/orders` | Comandas con platos sin cobrar / crear (`user_id`, `items` = `[{item_id, quantity, notes?}]`, `requests`) |
| `GET PATCH /api/orders/<id>` · `POST /api/orders/<id>/cancel` | Una comanda; `PATCH` admite `requests`, `lines` (cambios de cantidad, notas o estado) y `add` (platos nuevos, con `user_id`), todo o nada; `cancel` cancela todos sus platos |
| `PATCH /api/order-items/<id>` | Cambio rápido de un plato: `status`, `notes` o `quantity` (solo bajar; 0 = cancelar) |
| `POST /api/tables/<id>/bills` | Emitir una factura: `user_id` y, opcionalmente, `items` = `[{order_item_id, quantity}]` (sin `items`, todo lo que falte) |
| `GET /api/bills/<id>` · `POST /api/bills/<id>/pay` · `POST /api/bills/<id>/void` | Ver; cobrar (`payment_method_id`); anular una factura pendiente (`user_id`) |
| `GET /api/restaurants/<id>/bills` | Facturas del restaurante, con su estado (`pendiente`, `pagada`, `anulada`) |
| `POST /api/reservations` · `GET PATCH /api/reservations/<id>` · `POST /api/reservations/<id>/cancel` | Reservas (`customer_id`, `table_id`, `date`, `time`); `cancel` la cancela |
| `GET /api/customers/<id>/reservations[?from=AAAA-MM-DD]` | Reservas confirmadas de un cliente |
| `GET /api/restaurants/<id>/reservations?date=AAAA-MM-DD[&time=HH:MM]` | Reservas confirmadas de un día |

## Del esquema DBML a la base de datos

El esquema real está en `docs/schema.dbml` (19 tablas, 37 relaciones) y `tests/test_schema_doc.py` comprueba que
coincide con los modelos: tablas, columnas, tipos, obligatoriedad, valores por defecto, claves únicas y qué pasa
al borrar cada relación. Lo más importante:

- `orders` es la comanda y `orders_item` sus líneas; el estado, el nombre y el precio viven en la línea.
- `bills` y `bill_items`: el cobro es plato a plato; la factura no tiene estado propio, se deduce de sus fechas
  (`close_datetime` = pagada, `voided_at` = anulada).
- Roles: `roles`, `privileges`, `privilege_role`, `users_restaurants_roles` (una pertenencia activa por persona y
  restaurante) e `invitations`.
- Archivado: `deleted_at` en restaurantes, mesas, platos, categorías, métodos de pago, roles, usuarios y clientes.
- Las restricciones únicas «solo entre los activos» (por ejemplo, dos platos activos no pueden llamarse igual, pero
  uno archivado no molesta) son índices únicos parciales; las crea la migración y están indicadas en el DBML.
- Las claves foráneas no borran en cascada, salvo en los enlaces puros (`item_categories`, `privilege_role`);
  `SET NULL` solo en historial opcional.
- Ya existen, con datos de partida o sin ellos pero sin pantallas ni API todavía: `invitations`, `facilities`
  (zonas), `categories` e `item_categories`, y los campos `necesita_cocina`, `jsonb_data`, coordenadas, etc.

## Añadir una función

- **Backend**: si es un tema nuevo, crea `backend/<tema>/` con `models.py`, `service.py` y `routes.py`, importa su modelo en `backend/models.py` y su blueprint en `backend/routes.py`, y genera la migración. Si es una regla nueva de un tema existente, normalmente solo cambia su `service.py`. Las operaciones que no pueden hacerse dos veces a la vez (facturar los mismos platos, cobrar y anular la misma factura) bloquean la fila con `lock_row` (`backend/core/locks.py`).
- **Frontend**: crea el archivo de la pantalla en `static/js/restaurant/` o `static/js/customer/`, expórtala como `async function view...({ params, stale })` y añade una línea en el `main.js` de esa app. Las piezas comunes están en `js/core/` y `js/components/`.
- Escribe una prueba en `tests/test_api.py` y ejecuta las pruebas de arriba.

## Pendiente

- **Equipo**: invitaciones, pantalla de equipo, comprobar privilegios en el servidor y botones según el rol; después, login.
- Cocina (vista por estado de los platos con `necesita_cocina`), categorías del menú, zonas y horarios de la carta.
- Editar o archivar restaurantes desde las pantallas (la API ya lo permite); eliminar el perfil de cliente desde la app.
- Una reserva ocupa solo su franja exacta (las apps ofrecen franjas de 30 minutos, de 08:00 a 23:30); aún no hay duración ni solapes entre franjas.
- Sin autenticación, cualquiera que conozca la dirección puede usar la API.
- Las fechas y horas de las reservas son «de pared» (las que escribe la persona); la zona horaria del restaurante solo se usa para decidir qué reservas son futuras. Las de comandas y facturas se guardan en UTC y se muestran en la hora del móvil.
