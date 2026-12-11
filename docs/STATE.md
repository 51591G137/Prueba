# Estado del Sistema

**Última actualización:** 2026-12-11 · **Rama base:** `main` (Esquema V3)

## Propiedad del Equipo

| Área | Responsable | Etiqueta |
|---|---|---|
| Backend (Python / Flask) | Chus | `[BE]` |
| Frontend (JS / TS) | Javi | `[FE]` |
| Esquema DB, lógica de negocio y base V3 | Guille | `[DB]` |
| Contrato API transversal | Compartido | `[API]` |

---

## Resumen de Arquitectura

- **Backend:** Flask 3.1 (app factory en `backend/__init__.py`), blueprints modulares por dominio (`models.py`, `service.py`, `routes.py`), módulo `access/` (roles, privilegios, membresías e invitaciones, sin rutas todavía) y utilidades en `core/` (`mixins.py` con soft-delete y timestamps, `queries.py`, `locks.py`). Dependencias fijadas en `requirements.txt` (incluye `tzdata`).
- **Base de datos:** SQLAlchemy 2 + Flask-Migrate/Alembic (`0001_esquema_inicial` → `0002_esquema_v3`, auto-aplicadas al arrancar salvo `AUTO_MIGRATE=0`). SQLite en desarrollo local y PostgreSQL en producción (`DATABASE_URL`). Fuente de verdad del esquema: [`docs/schema.dbml`](schema.dbml) (verificada por `tests/test_schema_doc.py`). Sin borrados en cascada salvo tablas puente (`item_categories`, `privilege_role`); soft-delete / anonimización en usuarios, clientes, restaurantes, mesas, platos, categorías y métodos de pago.
- **Autenticación y permisos:** Login por **email + contraseña** (`users.hashed_password`), tokens Bearer firmados (`itsdangerous`, 30 días) + cookies de sesión endurecidas, y recuperación por correo mediante la **API HTTPS de Brevo** (`urllib.request`, puerto 443), con fallback SMTP con timeout y log en consola en local. `@login_required` protege todas las rutas de staff y rechaza cuentas archivadas o con `is_active=False`. **Aún faltan** comprobaciones de pertenencia al restaurante y privilegios por rol (P0.3) y derivar `acting_user` del token (P0.2).
- **Frontend:** Vanilla JS (ES modules, sin build step ni TypeScript), router por hash, dos SPAs ([`static/restaurante.html`](../static/restaurante.html) y [`static/cliente.html`](../static/cliente.html)), incluyendo `billing.js` para cobro plato a plato.
- **Móvil:** GitHub Actions ([`.github/workflows/build-apk.yml`](../.github/workflows/build-apk.yml)) genera un APK WebView con Capacitor apuntando a la URL de Render.
- **Tests:** 4 scripts Python (`tests/test_api.py`, `tests/test_email.py`, `tests/test_migrations.py`, `tests/test_schema_doc.py`) + prueba de navegador `tests/e2e_browser.py` (Playwright). Sin `pytest` ni CI automático en PR todavía.

---

## Contrato API (Fuente de Verdad — V3)

Todas las rutas devuelven JSON. Los errores usan `{"error": "<mensaje>"}` con HTTP `400`, `401`, `404` o `409`.
Actualizar esta tabla en el mismo PR ante cualquier cambio de ruta o payload.

| Dominio | Método y Ruta | Auth actual | Notas de petición / respuesta |
|---|---|---|---|
| **Páginas y salud** | `GET /` · `GET /restaurante/` · `GET /cliente/` · `GET /health` | Pública | Sirve las apps HTML y health check |
| **Auth** | `POST /api/auth/login` | Pública | `{email, password}` → `user` + Bearer `token` + cookie de sesión |
| **Auth** | `POST /api/auth/logout` · `GET /api/auth/me` | Pública | Cierra sesión / devuelve usuario activo (con `email`) o `401` |
| **Auth** | `POST /api/auth/forgot-password` · `POST /api/auth/reset-password` | Pública | Envía enlace por email (sin filtrar token) / actualiza contraseña (mín. 8 chars) |
| **Usuarios** | `POST /api/users` | Pública | Registro: `{username, email, password}` (`email` único, `username` no único) |
| **Usuarios** | `GET /api/users` · `GET PATCH DELETE /api/users/<id>` | `login_required` | Listar, ver, editar o anonimizar cuenta (`409` si es único propietario) |
| **Restaurantes** | `GET /api/restaurants` · `GET /api/restaurants/<id>` | Pública | Listar / ver restaurante (usado por la app de clientes) |
| **Restaurantes** | `GET POST /api/users/<id>/restaurants` · `PATCH DELETE /api/restaurants/<id>` | `login_required` | Crear (asigna rol `owner`), editar o archivar restaurante |
| **Mesas** | `GET /api/restaurants/<id>/tables` | Pública | `status` calculado (`libre`/`ocupada`); `?date&time&exclude_reservation` añade `reserved` |
| **Mesas** | `POST /api/restaurants/<id>/tables` · `GET PATCH DELETE /api/tables/<id>` | `login_required` | Crear, ver detalle, editar o archivar mesa (solo si está libre) |
| **Menú** | `GET /api/restaurants/<id>/menu` | Pública | Listar platos (usado por la app de clientes; `?archived=1` para retirados) |
| **Menú** | `POST /api/restaurants/<id>/menu` · `GET PATCH DELETE /api/menu/<id>` · `POST /api/menu/<id>/restore` | `login_required` | CRUD, soft-delete y restauración de platos retirados |
| **Métodos de pago** | `GET POST /api/restaurants/<id>/payment-methods` · `DELETE /api/payment-methods/<id>` | `login_required` | Listar, crear y archivar métodos de pago |
| **Comandas** | `GET POST /api/tables/<id>/orders` | `login_required` | Comandas abiertas de la mesa / crear (`user_id`, `items`, `requests`) *(P0.2: quitar `user_id`)* |
| **Comandas** | `GET PATCH /api/orders/<id>` · `POST /api/orders/<id>/cancel` | `login_required` | Ver, ampliar/editar o cancelar comanda |
| **Platos de comanda** | `PATCH /api/order-items/<id>` | `login_required` | Cambiar estado por plato (`pedido`, `en_preparacion`, `listo_para_servir`, `servido`, `cancelado`) o notas |
| **Facturación** | `GET /api/restaurants/<id>/bills` | `login_required` | Historial con estado (`pendiente`, `pagada`, `anulada`) |
| **Facturación** | `POST /api/tables/<id>/bills` | `login_required` | Emitir factura total o plato a plato (`bill_items`); varias pendientes permitidas por mesa |
| **Facturación** | `GET /api/bills/<id>` · `POST /api/bills/<id>/pay` · `POST /api/bills/<id>/void` | `login_required` | Ver, cobrar (`payment_method_id`) o anular (`voided_at` conserva el registro) |
| **Clientes** | `GET POST /api/customers` · `GET /api/customers/<id>` | Pública *(app clientes)* | Perfiles de cliente (`user_id` opcional; pendiente login de clientes) |
| **Clientes** | `DELETE /api/customers/<id>` | `login_required` | Anonimiza el perfil de cliente y cancela sus reservas futuras |
| **Reservas** | `POST /api/reservations` · `GET PATCH /api/reservations/<id>` · `POST /api/reservations/<id>/cancel` · `GET /api/customers/<id>/reservations` | Pública *(app clientes)* | Crear, ver, editar o cancelar reservas (conserva historial con `status='cancelada'`) |
| **Reservas** | `GET /api/restaurants/<id>/reservations` | `login_required` | Reservas confirmadas del restaurante por fecha y franja |

---

## Deuda Técnica y Brechas Conocidas

1. **Sin comprobación de pertenencia ni privilegios (`[BE]`):** Las tablas `roles`, `privileges` y `users_restaurants_roles` existen en V3, pero ningún endpoint valida pertenencia al restaurante ni permisos aún (P0.3).
2. **`acting_user` enviado por el cliente (`[BE][FE][API]`):** 7 puntos de código leen `user_id` del cuerpo JSON en lugar del usuario autenticado (`get_auth_user()`), lo que permite suplantar la autoría (P0.2).
3. **Dinero en punto flotante (`[DB][BE][API]`):** `Numeric(10, 2, asdecimal=False)` en `items`, `orders_item`, `bills` y `bill_items` arriesga errores de redondeo en totales fiscales (P0.4).
4. **Rutas de cliente sin autenticación (`[BE][FE]`):** `/api/customers` y `/api/reservations/*` siguen abiertas para `/cliente/` hasta vincular cuentas de cliente (`customers.user_id`).
5. **Sin `pytest` ni CI en PR (`[BE]`):** Los tests existen y pasan, pero se ejecutan solo a mano (P0.6).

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
