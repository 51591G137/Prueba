# Estado del Sistema

**Última actualización:** 2026-12-09 · **Rama base:** `main` (Esquema V3)

## Propiedad del Equipo

| Área | Responsable | Etiqueta |
|---|---|---|
| Backend (Python / Flask) | Responsable Backend | `[BE]` |
| Frontend (JS / TS) | Compañero A | `[FE]` |
| Esquema DB, lógica de negocio y base V3 | Guillermo | `[DB]` |
| Contrato API transversal | Compartido | `[API]` |

---

## Resumen de Arquitectura

- **Backend:** Flask 3.1 (app factory en `backend/__init__.py`), blueprints modulares por dominio (`models.py`, `service.py`, `routes.py`), módulo `access/` (roles, privilegios, membresías e invitaciones, sin rutas todavía) y utilidades en `core/` (`mixins.py` con soft-delete y timestamps, `queries.py`, `locks.py`). Dependencias fijadas en `requirements.txt` (incluye `tzdata`).
- **Base de datos:** SQLAlchemy 2 + Flask-Migrate/Alembic (`0001_esquema_inicial` → `0002_esquema_v3`, auto-aplicadas al arrancar salvo `AUTO_MIGRATE=0`). SQLite en desarrollo local y PostgreSQL en producción (`DATABASE_URL`). Fuente de verdad del esquema: [`docs/schema.dbml`](schema.dbml) (verificada por `tests/test_schema_doc.py`). Sin borrados en cascada salvo tablas puente (`item_categories`, `privilege_role`); soft-delete / anonimización en usuarios, clientes, restaurantes, mesas, platos, categorías y métodos de pago.
- **Autenticación y permisos:** **Sin login ni comprobación de permisos todavía en `main`** (todas las rutas son públicas y `acting_user` confía en el `user_id` del JSON). El esquema V3 ya incluye `users.email` (único, `varchar(254)`), `users.hashed_password`, `users.is_active`, `roles`, `privileges`, `privilege_role`, `users_restaurants_roles` e `invitations`. El login se portará desde `dev-auth-backend` en la Fase B (ADR-008).
- **Frontend:** Vanilla JS (ES modules, sin build step ni TypeScript), router por hash, dos SPAs ([`static/restaurante.html`](../static/restaurante.html) y [`static/cliente.html`](../static/cliente.html)), incluyendo `billing.js` para cobro plato a plato.
- **Móvil:** GitHub Actions ([`.github/workflows/build-apk.yml`](../.github/workflows/build-apk.yml)) genera un APK WebView con Capacitor apuntando a la URL de Render.
- **Tests:** 3 scripts Python (`tests/test_api.py`, `tests/test_migrations.py`, `tests/test_schema_doc.py`) + prueba de navegador `tests/e2e_browser.py` (Playwright). Sin `pytest` ni CI automático en PR todavía.

---

## Contrato API (Fuente de Verdad — V3)

Todas las rutas devuelven JSON. Los errores usan `{"error": "<mensaje>"}` con HTTP `400`, `401`, `404` o `409`.
Actualizar esta tabla en el mismo PR ante cualquier cambio de ruta o payload.

| Dominio | Método y Ruta | Auth actual | Notas de petición / respuesta |
|---|---|---|---|
| **Páginas y salud** | `GET /` · `GET /restaurante/` · `GET /cliente/` · `GET /health` | Pública | Sirve las apps HTML y health check |
| **Usuarios** | `GET POST /api/users` | Pública | Listar / crear usuario (`username` no único, `email` único opcional hasta Fase B) |
| **Usuarios** | `GET PATCH DELETE /api/users/<id>` | Pública | `DELETE` anonimiza la cuenta (`409` si es único propietario de un restaurante) |
| **Restaurantes** | `GET /api/restaurants` · `GET PATCH DELETE /api/restaurants/<id>` | Pública | Listar / ver / editar / archivar restaurante |
| **Restaurantes** | `GET POST /api/users/<id>/restaurants` | Pública | Listar / crear restaurante (quien lo crea queda con rol `owner`) |
| **Mesas** | `GET POST /api/restaurants/<id>/tables` | Pública | `status` calculado (`libre`/`ocupada`); `?date&time&exclude_reservation` añade `reserved` |
| **Mesas** | `GET PATCH DELETE /api/tables/<id>` | Pública | Ver / editar / archivar mesa (solo si está libre) |
| **Menú** | `GET POST /api/restaurants/<id>/menu` | Pública | Listar / crear platos (`name`, `description`, `price`, `necesita_cocina`, `active`) |
| **Menú** | `GET PATCH DELETE /api/menu/<id>` · `POST /api/menu/<id>/restore` | Pública | CRUD, soft-delete y restauración de platos retirados |
| **Métodos de pago** | `GET POST /api/restaurants/<id>/payment-methods` · `DELETE /api/payment-methods/<id>` | Pública | Listar, crear y archivar métodos de pago |
| **Comandas** | `GET POST /api/tables/<id>/orders` | Pública | Comandas abiertas de la mesa / crear (`user_id`, `items`, `requests`) *(P0.2: quitar `user_id`)* |
| **Comandas** | `GET PATCH /api/orders/<id>` · `POST /api/orders/<id>/cancel` | Pública | Ver, ampliar/editar o cancelar comanda |
| **Platos de comanda** | `PATCH /api/order-items/<id>` | Pública | Cambiar estado por plato (`pedido`, `en_preparacion`, `listo_para_servir`, `servido`, `cancelado`) o notas |
| **Facturación** | `GET /api/restaurants/<id>/bills` | Pública | Historial con estado (`pendiente`, `pagada`, `anulada`) |
| **Facturación** | `POST /api/tables/<id>/bills` | Pública | Emitir factura total o plato a plato (`bill_items`); varias pendientes permitidas por mesa |
| **Facturación** | `GET /api/bills/<id>` · `POST /api/bills/<id>/pay` · `POST /api/bills/<id>/void` | Pública | Ver, cobrar (`payment_method_id`) o anular (`voided_at` conserva el registro) |
| **Clientes** | `GET POST /api/customers` · `GET DELETE /api/customers/<id>` | Pública | Perfiles de cliente (`user_id` opcional); `DELETE` anonimiza |
| **Reservas** | `POST /api/reservations` · `GET PATCH /api/reservations/<id>` · `POST /api/reservations/<id>/cancel` | Pública | Crear, ver, editar o cancelar (conserva historial con `status='cancelada'`) |
| **Reservas** | `GET /api/customers/<id>/reservations` · `GET /api/restaurants/<id>/reservations` | Pública | Reservas de un cliente / de un restaurante por fecha y franja |

> [!NOTE]
> Las rutas `/api/auth/*` aún no están en `main`; entrarán al portar la autenticación en la Fase B (ver **P0.1** y **ADR-008**).

---

## Deuda Técnica y Brechas Conocidas

1. **Sin autenticación en `main` (`[BE][FE][API]`):** Ningún endpoint requiere sesión o token todavía (se portará desde `dev-auth-backend` en Fase B).
2. **Sin comprobación de pertenencia ni privilegios (`[BE]`):** Las tablas `roles`, `privileges` y `users_restaurants_roles` existen en V3, pero ningún endpoint valida pertenencia al restaurante ni permisos aún.
3. **`acting_user` enviado por el cliente (`[BE][FE][API]`):** 7 puntos de código leen `user_id` del cuerpo JSON en lugar del usuario autenticado, lo que permite suplantar la autoría.
4. **Dinero en punto flotante (`[DB][BE][API]`):** `Numeric(10, 2, asdecimal=False)` en `items`, `orders_item`, `bills` y `bill_items` arriesga errores de redondeo en totales fiscales.
5. **Sin `pytest` ni CI en PR (`[BE]`):** Los tests existen y pasan, pero se ejecutan solo a mano.

---

## Checklist VeriFactu (Post-MVP / Objetivo: antes de 2028)

| Pilar RRSIF | Estado | Notas |
|---|---|---|
| Registro fiscal append-only emitido al cobrar | `[ ]` | `bills` ya conserva anulaciones (`voided_at`); falta tabla inmutable `fiscal_records` al ejecutar `pay_bill` |
| Cadena `SHA-256` por NIF (`SELECT ... FOR UPDATE`) | `[ ]` | Requiere serialización y triggers `BEFORE UPDATE/DELETE` en PostgreSQL |
| Factura simplificada + completa y desglose de IVA | `[ ]` | Faltan tipos de IVA por plato, datos fiscales del cliente (factura completa) y rectificativas |
| URL QR AEAT + etiqueta `"VERI*FACTU"` en el ticket | `[ ]` | Ticket imprimible/QR en pantalla en P1; payload oficial AEAT en P2 |
| Aislamiento multi-tenant y modelo de certificado | `[ ]` | Faltan NIF, razón social, serie y modelo de representación (ADR-006) |
| Envío AEAT y cola outbox ante caídas de red | `[ ]` | Modo `VERI*FACTU` en tiempo real + cola de reintentos en DB |
