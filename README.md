# Mi Restaurante (versión de prueba)

Un servidor Flask (Python) con dos apps web hechas en JavaScript, y dos APK de Android que solo
abren cada una de ellas. **Todavía sin contraseñas** (el inicio de sesión llegará más adelante): se elige el usuario
(o el cliente) de una lista y, a partir de ahí, el servidor aplica los permisos de su rol en cada restaurante.

| App | Dirección | Qué permite |
|---|---|---|
| Gestión | `/restaurante/` | Usuarios (crear, email, eliminar la cuenta); restaurantes (quien lo crea queda como propietario); **equipo** (invitaciones por email o enlace, roles, cambios de rol); mesas con estado y **zonas**; menú con **categorías y horarios**; comandas por mesa que se pueden ampliar, con **estado por plato**; **cocina**; facturar todo o plato a plato y cobrar; anular facturas pendientes; métodos de pago; reservas. **Cada persona ve y hace solo lo que permite su rol en cada restaurante.** |
| Reservas | `/cliente/` | Crear clientes; ver restaurantes, las mesas por zona y la carta de ahora por secciones (con lo agotado marcado); reservar mesa para una fecha y hora; ver, cambiar y cancelar sus reservas |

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
| **Categoría** | Se archiva; los platos no se tocan y se puede restaurar | — |
| **Zona** | Se archiva; sus mesas quedan sin zona | — |
| **Pertenencia al equipo** | Termina (queda con su fecha); quien vuelve tiene una fila nueva | Si es el último propietario |
| **Comanda** | Se cancela entera (cada plato queda «cancelado») | Si algún plato ya está en una factura |
| **Factura** | Se anula (no se borra) | Si ya está cobrada o anulada |
| **Reserva** | Se cancela (no se borra); la franja queda libre | Si ya estaba cancelada |
| **Cuenta de usuario** | Se anonimiza («Usuario eliminado», sin email ni contraseña) y termina su pertenencia a los restaurantes. Sus comandas y facturas conservan el autor. Volver a registrarse con el mismo email crea una cuenta nueva | Si es el único propietario de algún restaurante |
| **Cliente** | Se anonimiza («Cliente eliminado») y sus reservas futuras se cancelan (solo en la API) | — |

«Futuras» se decide con la hora local del restaurante (`restaurants.timezone`, por defecto `Europe/Madrid`).

### Quién puede hacer qué

Cada persona tiene un rol por restaurante (propietario, encargado, camarero o cocinero) y cada rol da unos privilegios.
Los permisos se comprueban **en el servidor, en cada petición y siempre por restaurante** (alguien puede ser encargado
en uno y camarero en otro); la app solo muestra u oculta botones según lo mismo.

| Privilegio | Propietario | Encargado | Camarero | Cocinero |
|---|:-:|:-:|:-:|:-:|
| `orders.view` ver comandas | ✓ | ✓ | ✓ | ✓ (solo cocina) |
| `orders.create` crear comandas | ✓ | ✓ | ✓ | |
| `orders.edit_own` editar las propias (sin nada facturado) | ✓ | ✓ | ✓ | |
| `orders.edit_any` editar cualquier comanda | ✓ | ✓ | | |
| `orders.cancel` cancelar platos o comandas | ✓ | ✓ | | |
| `orders.set_status` cambiar el estado de un plato | ✓ | ✓ | ✓ | ✓ |
| `bills.issue` emitir facturas | ✓ | ✓ | ✓ | ✓ |
| `bills.pay` cobrar | ✓ | ✓ | ✓ | |
| `bills.void` anular facturas pendientes | ✓ | ✓ | | |
| `bills.view_history` historial de facturas | ✓ | ✓ | | |
| `payments.manage` métodos de pago | ✓ | ✓ | | |
| `menu.manage` platos, categorías y horarios | ✓ | ✓ | | |
| `tables.manage` mesas y zonas | ✓ | ✓ | | |
| `reservations.manage` ver y cancelar reservas | ✓ | ✓ | | |
| `team.manage` invitar, otorgar y quitar roles | ✓ | ✓ (sin propietario) | | |
| `restaurant.manage` editar o eliminar el restaurante | ✓ | | | |

Reglas del equipo:

- **No escalada**: solo se puede dar, cambiar o quitar un rol si se tienen todos sus privilegios. Un encargado no toca a un
  propietario ni puede nombrar propietarios.
- **Siempre hay un propietario**: no se puede quitar, degradar ni dejar marchar al último de un restaurante (ni eliminar su cuenta).
- **El cocinero solo ve cocina**: `roles.kitchen_only` hace que en cualquier pantalla de comandas solo vea (y solo pueda cambiar)
  los platos con `items.necesita_cocina`, y sin los importes de la comanda.
- Quitar un plato de una comanda es editar (y llegar a 0 es cancelar, que pide `orders.cancel`).

**Sin login, la identidad se simula.** La app de gestión manda la cabecera `X-User-Id` con la cuenta elegida y el servidor se la
cree: sirve para que los permisos, las invitaciones y los autores de comandas y facturas funcionen ya como lo harán con login,
**pero no es seguridad** (cualquiera puede escribir otro número). Cuando llegue el login solo cambiará la función que lee quién
hace la petición (`backend/access/auth.py`). La app de clientes no declara a nadie y solo usa lo público: restaurantes, mesas,
zonas, carta, sus reservas y los clientes.

### Equipo e invitaciones

- **Invitar por email** (`team.manage`): se elige un rol que se pueda otorgar. Se genera un código secreto (en la base de datos
  solo queda su huella) y un enlace `#/invitacion/CÓDIGO`. Caduca a los 7 días. Estados: pendiente, aceptada, rechazada,
  revocada y caducada.
- Quien tiene una cuenta con ese email ve la invitación en **«Invitaciones para ti»** (pantalla de sus restaurantes) y la acepta
  o rechaza; quien recibe el enlace lo abre y elige la cuenta (sin login, es un sustituto). El servidor comprueba que el email de
  la cuenta es el de la invitación. Todavía no se envían correos: el enlace se copia a mano.
- Si quien invitó ya no puede ofrecer ese rol (lo han degradado o quitado), la invitación deja de valer.
- **Añadir una cuenta que ya existe** (solo para desarrollar): da el rol directamente, sin invitación.

### Cocina, categorías, zonas y horarios

- **Cocina**: una pestaña con los platos de cocina en marcha, en tres columnas (por empezar, en preparación, listos para
  servir), del más antiguo al más reciente, que se actualiza sola. Los platos con «Se prepara en cocina» desmarcado (una bebida)
  no salen. Cada paso cambia el estado del plato.
- **Categorías**: un plato puede estar en varias. Una categoría se puede archivar (retirar), marcar como no disponible (agotada) o
  ocultar de la carta. Si todas las categorías de un plato están agotadas, no se puede pedir. Los platos sin categoría salen al
  final de la carta, en «Otros».
- **Horarios**: cada categoría puede tener franjas (días de la semana y horas, con la hora del restaurante; la hora de inicio
  cuenta y la de fin no). Sin horarios, siempre se enseña. Solo afectan a lo que ven los clientes: el personal puede pedir un plato
  fuera de su horario.
- **Zonas** (terraza, sala, barra...): agrupan las mesas, también para los clientes. Archivar una zona deja sus mesas sin zona.
## Estructura

```
app.py                       punto de entrada (Render: gunicorn app:app)
requirements.txt             dependencias con versiones fijadas
.python-version              Python 3.13 para Render
backend/                     el servidor, un módulo por tema
  core/                      base de datos, errores, validación, bloqueos de fila, utilidades
  users/ customers/ restaurants/ tables/ menu/ payments/ orders/ billing/ reservations/
      models.py              tablas
      service.py             reglas de negocio (qué se puede y qué no)
      routes.py              direcciones de la API (traducen HTTP a llamadas al servicio)
  access/                    quién hace la petición, privilegios por restaurante, equipo e invitaciones
  categories/                categorías de la carta, sus horarios y la carta pública por secciones
  facilities/                zonas
  kitchen/                   la pantalla de cocina
  pages.py  routes.py        páginas HTML y registro de módulos
migrations/                  cambios de la base de datos (se aplican solos al arrancar)
static/
  restaurante.html  cliente.html  index.html
  css/                       base.css (colores, cabecera) y components.css (listas, botones, chips...)
  js/core/                   lo común: dom, api (con el usuario que actúa), permisos, router, ui, formato
  js/components/             piezas reutilizables: carta, selector de fecha y hora, cantidades
  js/restaurant/  js/customer/   una app cada una; main.js lista sus pantallas
docs/schema.dbml             el esquema real de la base de datos, en DBML
tests/                       pruebas (ver abajo)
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
python tests/test_team.py          # permisos de cada rol, equipo, invitaciones, lo que ve el cocinero
python tests/test_menu_zones.py    # categorías, horarios (con reloj simulado), carta pública, zonas, cocina
python tests/test_migrations.py    # migraciones, datos de partida, claves foráneas, índices parciales, la 0003 conserva datos
python tests/test_schema_doc.py    # docs/schema.dbml coincide con los modelos
```

Las cuatro primeras también se pueden ejecutar contra PostgreSQL con una base **vacía**
(`TEST_DATABASE_URL=postgresql://usuario:clave@host/base python tests/test_api.py postgres`); con PostgreSQL,
`test_api.py` prueba además reservas, facturas y cobros simultáneos (dos personas a la vez). Las peticiones del personal llevan
la cabecera `X-User-Id` (`tests/support.py` tiene los atajos para montar escenarios).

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
menú. **Es la última migración que borra datos**: la `0003` (equipo, cocina y horarios) y las siguientes conservan lo que haya, así que si ya habías desplegado la `0002`, tus datos de prueba siguen ahí.

Esta migración se ejecuta **la primera vez que la app arranca sobre una base de datos que no tiene su propio
historial** (ver más abajo), aunque la base ya tuviera tablas de esta app de una versión anterior.

Las páginas y los scripts se sirven con `Cache-Control: no-cache`, así que tras desplegar, el navegador y la app
Android cargan siempre la versión nueva.

## Base de datos y migraciones

Los cambios de la base de datos se guardan como migraciones en `migrations/versions/` y **se aplican
solas al arrancar la app** (en local y en Render). Para cambiar la base de datos:

1. Edita el modelo (`backend/<módulo>/models.py`).
2. Genera la migración: `flask --app app db migrate -m "descripción" --rev-id 0004` (el siguiente número libre).
3. Revisa el archivo creado (por ejemplo, que los valores por defecto booleanos usen `sa.true()`/`sa.false()`, que
   entienden tanto PostgreSQL como SQLite; y que al quitar una columna en SQLite no se recree una tabla con enlaces en
   cascada, como se evitó en la `0003`) y súbelo con el resto. Al desplegar se aplica sola.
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

Todas devuelven JSON. Los errores tienen la forma `{"error": "mensaje"}` con código 400 (datos no válidos), 401 (no se
indica qué usuario hace la petición, o no existe), 403 (no tiene permiso), 404 (no existe, o está archivado) o 409 (la acción
no es posible en este momento).

**Quién**: *público* = sin identificarse (lo usa la app de clientes); *cuenta propia* = el usuario de la cabecera `X-User-Id`
debe ser esa misma cuenta; *miembro* = trabajar en ese restaurante con cualquier rol; el resto es el privilegio que se necesita
en ese restaurante.

| Método y ruta | Descripción | Quién |
|---|---|---|
| `GET POST /api/users` | Cuentas (`username`, `email` opcional) / registrarse | público |
| `GET /api/users/<id>` | Una cuenta | público |
| `PATCH DELETE /api/users/<id>` | Cambiar la cuenta / eliminarla (se anonimiza; 409 si es el único propietario de un restaurante) | cuenta propia |
| `GET POST /api/users/<id>/restaurants` | Sus restaurantes / crear uno (queda como propietario; `timezone` opcional) | cuenta propia |
| `GET /api/users/<id>/invitations` | Invitaciones pendientes para el email de la cuenta | cuenta propia |
| `GET POST /api/customers` · `GET DELETE /api/customers/<id>` | Clientes; `DELETE` los anonimiza y cancela sus reservas futuras | público |
| `GET /api/restaurants` · `GET /api/restaurants/<id>` | Restaurantes no archivados | público |
| `PATCH DELETE /api/restaurants/<id>` | Editar / archivar (409 con mesas ocupadas) | `restaurant.manage` |
| `GET /api/restaurants/<id>/me` | Mi rol y mis privilegios en el restaurante (la app muestra u oculta botones) | miembro |
| `GET POST /api/restaurants/<id>/team` | Equipo (personas, invitaciones pendientes y roles) / añadir una cuenta existente (solo desarrollo) | `team.manage` |
| `PATCH DELETE /api/restaurants/<id>/team/<membership>` | Cambiar el rol (`role_id`) / quitar del equipo | `team.manage` + poder otorgar ese rol |
| `POST /api/restaurants/<id>/leave` | Dejar el restaurante uno mismo (409 si es el último propietario) | miembro |
| `POST /api/restaurants/<id>/invitations` | Invitar por email (`email`, `role_id`); devuelve el `token` una sola vez | `team.manage` |
| `POST /api/invitations/<id>/revoke` | Revocar una invitación pendiente | `team.manage` |
| `POST /api/invitations/<id>/accept` · `.../decline` | Aceptar o rechazar (la cuenta debe tener ese email) | cuenta con ese email |
| `GET /api/invitations/by-token/<código>` · `POST /api/invitations/accept` · `.../decline` | Lo mismo por el enlace (`token` en el cuerpo) | público / cuenta con ese email |
| `GET /api/restaurants/<id>/tables` | Mesas con `status` libre u ocupada y `facility_id`. Con `?date=AAAA-MM-DD&time=HH:MM` añade `reserved` (y `exclude_reservation=<id>`) | público |
| `POST /api/restaurants/<id>/tables` · `PATCH DELETE /api/tables/<id>` | Crear (con `facility_id` opcional) / editar / archivar (409 si está ocupada) | `tables.manage` |
| `GET /api/tables/<id>` | Una mesa con sus facturas pendientes y reservas futuras | miembro |
| `GET /api/restaurants/<id>/facilities` | Zonas | público |
| `POST /api/restaurants/<id>/facilities` · `PATCH DELETE /api/facilities/<id>` | Crear / editar / archivar (sus mesas quedan sin zona) | `tables.manage` |
| `GET /api/restaurants/<id>/menu` · `GET /api/menu/<id>` | Platos activos, con `available` (se pueden pedir) y `category_ids` | público |
| `GET /api/restaurants/<id>/menu?archived=1` | Platos retirados | `menu.manage` |
| `POST /api/restaurants/<id>/menu` · `PATCH DELETE /api/menu/<id>` · `POST /api/menu/<id>/restore` | Crear (`name`, `price`, `description`, `active`, `necesita_cocina`) / editar / archivar (409 si está en platos sin cobrar) / recuperar | `menu.manage` |
| `PUT /api/menu/<id>/categories` | Reemplazar las categorías de un plato: `{"categories": [1, 2]}` | `menu.manage` |
| `GET POST /api/restaurants/<id>/categories` | Categorías para editarlas (con `?archived=1`, las retiradas) / crear | `menu.manage` |
| `GET PATCH DELETE /api/categories/<id>` · `POST .../restore` | Una categoría (`name`, `position`, `active`, `visible_menu`) / archivar / recuperar | `menu.manage` |
| `PUT /api/categories/<id>/schedules` | Reemplazar sus horarios: `{"schedules": [{"days": [0..6], "starts_at": "08:00", "ends_at": "11:00"}]}` (0 = lunes) | `menu.manage` |
| `GET /api/restaurants/<id>/menu/sections` | La carta de ahora (hora del restaurante), en secciones | público |
| `GET POST /api/restaurants/<id>/payment-methods` · `DELETE /api/payment-methods/<id>` | Métodos de pago (ver: cualquier miembro) / crear / archivar | `payments.manage` |
| `GET /api/tables/<id>/orders` | Comandas con platos sin cobrar (el cocinero, solo los de cocina) | `orders.view` |
| `POST /api/tables/<id>/orders` | Crear una comanda (`items` = `[{item_id, quantity, notes?}]`, `requests`) | `orders.create` |
| `GET /api/orders/<id>` | Una comanda | `orders.view` |
| `PATCH /api/orders/<id>` | `requests`, `lines` (cantidad, notas o estado) y `add` (platos nuevos), todo o nada: pide el privilegio de cada cosa que cambia | `orders.edit_*`, `orders.cancel`, `orders.set_status` |
| `POST /api/orders/<id>/cancel` | Cancelar todos sus platos | `orders.cancel` |
| `PATCH /api/order-items/<id>` | Cambio rápido de un plato: `status`, `notes` o `quantity` (solo bajar; 0 = cancelar) | según el cambio |
| `GET /api/restaurants/<id>/kitchen` | Los platos de cocina en marcha, del más antiguo al más reciente | `orders.view` |
| `POST /api/tables/<id>/bills` | Emitir una factura (`items` = `[{order_item_id, quantity}]`; sin `items`, todo lo que falte) | `bills.issue` |
| `GET /api/bills/<id>` | Una factura | alguno de `bills.*` |
| `POST /api/bills/<id>/pay` · `POST /api/bills/<id>/void` | Cobrar (`payment_method_id`) / anular una pendiente | `bills.pay` / `bills.void` |
| `GET /api/restaurants/<id>/bills` | Facturas con su estado (`pendiente`, `pagada`, `anulada`) | `bills.view_history` |
| `POST /api/reservations` · `GET PATCH /api/reservations/<id>` | Reservas (`customer_id`, `table_id`, `date`, `time`) | público |
| `POST /api/reservations/<id>/cancel` | Cancelar (no se borra). Sin usuario, es el cliente; con usuario, es personal del restaurante | público / `reservations.manage` |
| `GET /api/customers/<id>/reservations[?from=AAAA-MM-DD]` | Reservas confirmadas de un cliente | público |
| `GET /api/restaurants/<id>/reservations?date=AAAA-MM-DD[&time=HH:MM]` | Reservas confirmadas de un día | `reservations.manage` |

## Del esquema DBML a la base de datos

El esquema real está en `docs/schema.dbml` (20 tablas, 38 relaciones) y `tests/test_schema_doc.py` comprueba que
coincide con los modelos: tablas, columnas, tipos, obligatoriedad, valores por defecto, claves únicas y qué pasa
al borrar cada relación. Lo más importante:

- `orders` es la comanda y `orders_item` sus líneas; el estado, el nombre y el precio viven en la línea.
- `bills` y `bill_items`: el cobro es plato a plato; la factura no tiene estado propio, se deduce de sus fechas
  (`close_datetime` = pagada, `voided_at` = anulada).
- Roles: `roles` (con `kitchen_only` para el cocinero), `privileges`, `privilege_role`, `users_restaurants_roles` (una
  pertenencia activa por persona y restaurante) e `invitations`.
- Carta: `categories`, `item_categories` (un plato en varias categorías) y `menu_schedules` (horarios de visibilidad).
- Archivado: `deleted_at` en restaurantes, mesas, platos, categorías, métodos de pago, roles, usuarios y clientes.
- Las restricciones únicas «solo entre los activos» (por ejemplo, dos platos activos no pueden llamarse igual, pero
  uno archivado no molesta) son índices únicos parciales; las crea la migración y están indicadas en el DBML.
- Las claves foráneas no borran en cascada, salvo en los enlaces puros (`item_categories`, `privilege_role`);
  `SET NULL` solo en historial opcional.
- Todo el esquema ya tiene API y pantallas, salvo los campos pensados para más adelante (`jsonb_data`, coordenadas, `imagen_url`...).

## Añadir una función

- **Backend**: si es un tema nuevo, crea `backend/<tema>/` con `models.py`, `service.py` y `routes.py`, importa su modelo en `backend/models.py` y su blueprint en `backend/routes.py`, y genera la migración. Si es una regla nueva de un tema existente, normalmente solo cambia su `service.py`. Las operaciones que no pueden hacerse dos veces a la vez (facturar los mismos platos, cobrar y anular la misma factura) bloquean la fila con `lock_row` (`backend/core/locks.py`).
- **Frontend**: crea el archivo de la pantalla en `static/js/restaurant/` o `static/js/customer/`, expórtala como `async function view...({ params, stale })` y añade una línea en el `main.js` de esa app. Las piezas comunes están en `js/core/` y `js/components/`.
- Escribe una prueba en `tests/test_api.py` y ejecuta las pruebas de arriba.

## Pendiente

- **Login**: hoy la identidad se simula con `X-User-Id` (ver arriba); después, unir las cuentas de trabajo y de cliente y entrar con Google.
- Enviar las invitaciones por correo (hoy el enlace se copia a mano).
- Roles propios de cada restaurante y excepciones por persona (por ejemplo, un camarero que pueda anular facturas sin ser encargado).
- Horarios por plato (hoy son por categoría) y más datos de cocina (tiempos objetivo, avisos).
- Editar o archivar restaurantes, dejar un restaurante y eliminar el perfil de cliente desde las pantallas (la API ya lo permite).
- Una reserva ocupa solo su franja exacta (las apps ofrecen franjas de 30 minutos, de 08:00 a 23:30); aún no hay duración ni solapes entre franjas.
- Mientras no haya login, cualquiera que conozca la dirección puede usar la API haciéndose pasar por cualquier usuario.
- Las fechas y horas de las reservas son «de pared» (las que escribe la persona); la zona horaria del restaurante se usa para decidir qué reservas son futuras y qué categorías de la carta se enseñan ahora. Las de comandas y facturas se guardan en UTC y se muestran en la hora del móvil.

