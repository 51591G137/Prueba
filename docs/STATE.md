# Estado del Sistema

**Última actualización:** 2026-12-16 · **Rama activa:** `dev-auth-v3` (Base desacoplada FastAPI + Esquema V3)

## Propiedad del Equipo

| Área | Responsable | Etiqueta |
|---|---|---|
| Backend (Python / FastAPI / Pydantic v2) | Chus | `[BE]` |
| Frontend (React + `shadcn/ui` + CSS) | Javi | `[FE]` |
| Esquema DB, lógica de negocio y base V3 | Guille | `[DB]` |
| Contrato API transversal (`frontend/contracts/openapi.json`) | Compartido | `[API]` |

---

## Resumen de Arquitectura

- **Backend (`backend/`):** **FastAPI + Pydantic v2 + SQLAlchemy 2.0 + Alembic + PostgreSQL**, gestionado con `uv` (`backend/pyproject.toml` y `backend/uv.lock`), formato/lint estricto con `ruff`, tipado estático con `mypy --strict`, logging JSON estructurado y arranque ASGI con `uvicorn app.main:app`.
- **Base de datos:** SQLAlchemy 2.0 + Alembic (`0001_esquema_inicial` → `0002_esquema_v3` → `0003_security_and_p1_mvp` → `0004_kitchen_only_and_menu_schedules`, tabla de versiones `alembic_version_mi_restaurante`, auto-aplicadas en el `lifespan` salvo `AUTO_MIGRATE=0`). **PostgreSQL 16** (`psycopg` v3 via `psycopg[binary]`) en desarrollo local (`docker-compose.yml`) y producción (Render vía `DATABASE_URL`), manteniendo tipos portables (`JSON_PORTABLE`, `partial_unique`, `PRAGMA foreign_keys=ON`) para tests herméticos. Fuente de verdad del esquema: [`docs/schema.dbml`](schema.dbml) (20 tablas, 167 columnas, 38 relaciones, verificada por `backend/tests/test_schema_doc.py`).
- **Aritmética monetaria y fiscal exacta (`P0.4`, `P1.3`):** Todas las columnas monetarias (`items.price`, `orders_item.unit_price`, `bills.total`, `bill_items.unit_price`) usan `Numeric(10, 2, asdecimal=True)` (`Decimal`), los tipos de IVA/IGIC (`items.tax_rate`, `orders_item.tax_rate`, `bill_items.tax_rate`) usan `Numeric(5, 2, asdecimal=True)`, cálculo puro en `Decimal` (con `tax_breakdown` por tipo) y serialización JSON canónica en string de 2 decimales (ej. `"12.50"`).
- **Seguridad endurecida y multi-tenancy (`P0.1`–`P0.3`, ADR-011):**
  - Login por **email + contraseña** (`hashlib.scrypt`) con verificación en tiempo constante, tokens Bearer firmados (`itsdangerous`, 30 días) + cookie `HttpOnly` `session_token`, revocación instantánea mediante `users.token_version` (`POST /api/auth/logout-all`, cambio de contraseña) y huella `password_fingerprint` para tokens de recuperación de un solo uso enviados vía **API HTTPS de Brevo** usando `PUBLIC_APP_URL`.
  - Exigencia de `current_password` al modificar email o contraseña en `PATCH /api/users/{id}`, y aislamiento de directorio en `GET /api/users` (solo compañeros con membresía activa compartida).
  - **`P0.2` / `P0.3`:** El usuario actuante se deriva exclusivamente del token/cookie (`get_current_user`); todas las rutas de staff validan pertenencia activa (`users_restaurants_roles.ended_at IS NULL`) y privilegios del rol (`owner`, `manager`, `waiter`, `cook`), con protección anti-escalado en `members` e `invitations`, acotación `roles.kitchen_only` para `cook` (solo líneas `necesita_cocina=true`) y autorización granular de mutaciones de comanda (`edit`/`cancel`/`status`, bloqueando `orders.edit_own` cuando ya existen líneas facturadas).
  - **Comensales seguros:** Capability tokens firmados (`X-Manage-Token` / `?manage_token=`) para invitados y rutas autenticadas `GET/POST /api/customers/me`, bloqueando enumeración anónima e IDOR.
  - **Defensas perimetrales:** `RateLimiter` acotado (`429` + `Retry-After`), guardia CSRF (`Origin`/`Sec-Fetch-Site`) en peticiones con cookie, límite de cuerpo `1 MiB` (`413`), rechazo de bytes NUL/control y URLs no `http(s)://`, cabeceras HTTP de seguridad (`HSTS` + `/docs` desactivado en producción) y reglas Bandit `S` + Bugbear `B` en `ruff`.
- **Frontend (`frontend/`):** Consola de personal (`/app`) y aplicación pública de comensales (`/cliente`, `/cliente/r/:restaurantId`) en **React 19 + TypeScript + Vite + `shadcn/ui` + CSS**, gestionada con `pnpm` (Node `22.24.0` fijado en `devEngines.runtime` y `.node-version`) e integrada por CORS contra [`frontend/contracts/openapi.json`](../frontend/contracts/openapi.json) (`src/api/schema.d.ts`). El prototipo Vanilla JS original se conserva intacto en `frontend/legacy/`.
- **Móvil:** GitHub Actions ([`.github/workflows/build-apk.yml`](../.github/workflows/build-apk.yml)) genera APKs WebView con Capacitor.
- **Tests y CI (`P0.6`):** Suite `pytest` en `backend/tests/` con verificación de `ruff`, `mypy`, `pytest` (SQLite + PostgreSQL 16) y paridad OpenAPI en [`.github/workflows/ci.yml`](../.github/workflows/ci.yml).

---

## Contrato API (Fuente de Verdad — V3 + OpenAPI)

Todas las rutas devuelven JSON. Los errores usan `{"error": "<mensaje>"}` con HTTP `400`, `401`, `403`, `404`, `409`, `413`, `429` o `503`. Los importes monetarios se serializan como string con 2 decimales (`"12.50"`).
Contrato OpenAPI completo (**62 rutas**): [`frontend/contracts/openapi.json`](../frontend/contracts/openapi.json).

| Dominio | Método y Ruta | Auth / Permiso actual | Notas de petición / respuesta |
|---|---|---|---|
| **Sistema** | `GET /` · `GET /health` · `GET /ready` | Pública | Metadatos del servicio, liveness y readiness (`SELECT 1` DB) |
| **Auth** | `POST /api/auth/login` | Pública *(rate-limit 10/60s)* | `{email, password}` → `user` + Bearer `token` + cookie `session_token` |
| **Auth** | `POST /api/auth/logout` · `POST /api/auth/logout-all` · `GET /api/auth/me` | Pública / Sesión | Cierra cookie / revoca todas las sesiones (`token_version += 1`) / usuario activo o `401` |
| **Auth** | `POST /api/auth/forgot-password` · `POST /api/auth/reset-password` | Pública *(rate-limit 5/300s · 10/300s)* | Enlace por email vía `PUBLIC_APP_URL` / reset de un solo uso (mín. 8 chars) |
| **Usuarios** | `POST /api/users` | Pública *(rate-limit 10/300s)* | Registro: `{username, email, password}` (`email` único, `username` no único) |
| **Usuarios** | `GET /api/users` · `GET /api/users/{id}` | `current_user` (mismo restaurante) | Solo compañeros que comparten restaurante activo (`403` cruzado) |
| **Usuarios** | `PATCH DELETE /api/users/{id}` | `current_user` (propio) | Exige `current_password` para email/password; anonimiza (`409` si único propietario) |
| **Equipo (`P1.7`)** | `GET /api/restaurants/{id}/my-access` · `GET /api/restaurants/{id}/roles` | Miembro activo | Rol (`all_privileges`, `kitchen_only`) y privilegios propios / roles disponibles (`grantable`) |
| **Equipo (`P1.7`)** | `GET /api/restaurants/{id}/members` · `PATCH DELETE /api/restaurants/{id}/members/{user_id}` | Miembro / `team.manage` (o salir) | Lista miembros (`assigned_by`, `is_you`, `editable`) / cambia rol (con bloqueo del restaurante) / expulsa o abandona (`409` único propietario) |
| **Equipo (`P1.7`)** | `GET POST /api/restaurants/{id}/invitations` · `POST /api/restaurants/{id}/invitations/{inv_id}/revoke` | `team.manage` *(rate-limit 20/300s al invitar)* | Invita por email (`token_hash` SHA-256, 7 días; sin exponer token en JSON), lista y revoca |
| **Equipo (`P1.7`)** | `GET /api/users/{id}/invitations` · `GET /api/invitations/by-token/{token}` | `current_user` (propio / autenticado) | Bandeja in-app de invitaciones pendientes / previsualización segura por token |
| **Equipo (`P1.7`)** | `POST /api/invitations/accept` · `POST /api/invitations/decline` · `POST /api/invitations/{id}/accept` · `POST /api/invitations/{id}/decline` | `current_user` *(rate-limit 10/300s)* | Acepta o rechaza por token o ID verificando email exacto y que el invitador siga autorizado |
| **Restaurantes** | `GET /api/restaurants` · `GET /api/restaurants/{id}` | Pública | Listar / ver restaurante (usado por la app de clientes) |
| **Restaurantes** | `GET POST /api/users/{id}/restaurants` | `current_user` (propio) | Listar propios / crear restaurante (asigna rol `owner`; `403` si `id` ajeno) |
| **Restaurantes** | `PATCH DELETE /api/restaurants/{id}` | `restaurant.manage` | Editar o archivar restaurante (`403` sin privilegio, `409` con mesas ocupadas o barra pendiente) |
| **Zonas** | `GET /api/restaurants/{id}/facilities` · `POST /api/restaurants/{id}/facilities` · `PATCH DELETE /api/facilities/{id}` | Pública / `tables.manage` | Zonas/salones del restaurante (ej. Terraza, Salón) para agrupar mesas |
| **Mesas** | `GET /api/restaurants/{id}/tables` | Pública | `status` (`libre`/`ocupada`), `facility_id`; `?date&time&guests&duration_minutes` añade `reserved` y filtra capacidad/solape |
| **Mesas** | `GET /api/tables/{id}` | Miembro activo | Ver detalle (`pending_bills` con `total` decimal y `reservations`) |
| **Mesas** | `POST /api/restaurants/{id}/tables` · `PATCH DELETE /api/tables/{id}` | `tables.manage` | Crear (con `facility_id` opcional), editar o archivar mesa (`409` si está ocupada) |
| **Categorías y Horarios** | `GET /api/restaurants/{id}/categories` (`?archived=1`: `menu.manage`) · `GET /api/categories/{id}` · `POST /api/categories/{id}/restore` | Pública / `menu.manage` | Categorías de carta (`position`, `active`, `visible_menu`, `schedules`), archivado conservando enlaces y restauración |
| **Categorías y Horarios** | `POST /api/restaurants/{id}/categories` · `PATCH DELETE /api/categories/{id}` · `PUT /api/categories/{id}/schedules` | `menu.manage` | CRUD de categorías y franjas horarias por días de la semana (`menu_schedules`) |
| **Menú (`P1.3`)** | `GET /api/restaurants/{id}/menu` · `GET /api/restaurants/{id}/menu/sections` | Pública (`?archived=1`: `menu.manage`) | Platos con `available` efectivo / carta agrupada por categorías y horario local (`timezone`) |
| **Menú (`P1.3`)** | `GET /api/menu/{id}` · `PUT /api/menu/{id}/categories` | Miembro activo / `menu.manage` | Ver plato activo / asignar categorías preservando visibilidad y posición |
| **Menú (`P1.3`)** | `POST /api/restaurants/{id}/menu` · `PATCH DELETE /api/menu/{id}` · `POST /api/menu/{id}/restore` | `menu.manage` | CRUD (`tax_rate` IVA/IGIC, `category_ids`), soft-delete y restauración (`409` al pedir plato agotado por categoría) |
| **Métodos de pago** | `GET /api/restaurants/{id}/payment-methods` | Miembro activo | Listar métodos de pago activos |
| **Métodos de pago** | `POST /api/restaurants/{id}/payment-methods` · `DELETE /api/payment-methods/{id}` | `payments.manage` | Crear y archivar métodos de pago |
| **Comandas y Barra (`P1.1`)** | `GET /api/tables/{id}/orders` · `GET /api/orders/{id}` · `GET /api/restaurants/{id}/bar/orders` | `orders.view` | Comandas abiertas de mesa o barra (`kitchen_only`: solo `necesita_cocina=true`, `404` si vacía) |
| **Comandas y Barra (`P1.1`)** | `POST /api/tables/{id}/orders` · `POST /api/restaurants/{id}/bar/orders` | `orders.create` | Crear comanda en mesa o barra (`items`, `requests`); autor derivado del token (`P0.2`) |
| **Comandas** | `PATCH /api/orders/{id}` · `POST /api/orders/{id}/cancel` | `orders.edit_*` / `orders.cancel` / `orders.set_status` | Mutación atómica por acción (`orders.edit_own` bloqueado si hay líneas facturadas; `kitchen_only` `403` en líneas de barra) |
| **Platos y Cocina (`P1.4`)** | `PATCH /api/order-items/{id}` · `GET /api/restaurants/{id}/kitchen/items` | `orders.set_status`/`edit_*` · `orders.view` | Cambiar estado/cantidad (`kitchen_only` `403` en barra); cola KDS `?station=cocina\|barra\|todos` |
| **Facturación e IVA (`P1.1`, `P1.3`, `P1.5`)** | `GET /api/restaurants/{id}/bills` | `bills.view_history` | Historial con estado (`pendiente`, `pagada`, `anulada`) y `tax_breakdown` |
| **Facturación e IVA (`P1.1`, `P1.3`)** | `POST /api/tables/{id}/bills` · `POST /api/restaurants/{id}/bar/bills` | `bills.issue` | Emitir factura total o plato a plato de mesa o barra (`table_id=null`) |
| **Facturación (`P1.5`)** | `GET /api/bills/{id}` · `GET /api/bills/{id}/receipt` | `bills.issue` / `bills.pay` / `bills.view_history` / `bills.void` | Detalle de factura / ticket imprimible estructurado (cabecera, líneas, IVA, hueco QR) |
| **Facturación** | `POST /api/bills/{id}/pay` · `POST /api/bills/{id}/void` | `bills.pay` / `bills.void` | Cobrar factura (`payment_method_id`) / anular pendiente (`voided_by_user_id` del token) |
| **Clientes** | `GET POST /api/customers/me` · `POST /api/customers` | `current_user` / Pública *(rate-limit 20/300s)* | Perfil propio autenticado / alta de invitado devolviendo `manage_token` |
| **Clientes** | `GET DELETE /api/customers/{id}` | `X-Manage-Token` o dueño (`DELETE` además staff) | Ver o anonimizar perfil de cliente y cancelar sus reservas futuras (`401`/`403` sin token) |
| **Reservas (`P1.6`)** | `POST /api/reservations` · `GET PATCH /api/reservations/{id}` · `POST /api/reservations/{id}/cancel` · `GET /api/customers/{id}/reservations` | `X-Manage-Token` / dueño / `reservations.manage` | Crear, ver, editar o cancelar reservas con `duration_minutes`, `guests`, capacidad y prevención de solape (`409`) |
| **Reservas (`P1.6`)** | `GET /api/restaurants/{id}/reservations` | `reservations.manage` | Reservas confirmadas del restaurante por fecha (`?date=`) y franja (`?time=`) |

---

## Deuda Técnica y Brechas Conocidas

1. **Pulido UX y suite E2E frontend (`[FE]`):** `frontend/` ya cubre tanto la consola de personal (`/app`: auth, restaurantes, mesas/zonas, barra, cocina KDS con `kitchen_only`, carta/categorías/horarios/IVA, facturas/ticket imprimible, reservas y equipo/invitaciones) como la app pública de clientes (`/cliente`: restaurantes, carta por horario, mesas por zona y reservas); queda para `P3` la cobertura E2E automatizada de frontend.
2. **Rate limiter en memoria (`[BE]`):** `app/core/ratelimit.py` es por proceso; si en producción se despliega con más de 1 worker de Uvicorn/Gunicorn, debe respaldarse en Redis.
3. **Cumplimiento VeriFactu (`P2`, antes de 2028):** Falta `fiscal_records` append-only, cadena `SHA-256`, NIF/serie del restaurante y modelo de custodia de certificado (`ADR-006`).

*(Resueltos en `dev-auth-v3`: `P0.1`–`P0.4`, `P0.6`, endurecimiento integral de seguridad `ADR-011` —incluidos `manage_token` y `/api/customers/me`— y backend completo de `P1.1`, `P1.3`, `P1.4`, `P1.5`, `P1.6` y `P1.7`.)*

---

## Checklist VeriFactu (Post-MVP / Objetivo: antes de 2028)

| Pilar RRSIF | Estado | Notas |
|---|---|---|
| Registro fiscal append-only emitido al cobrar | `[ ]` | `bills` ya conserva anulaciones (`voided_at`); falta tabla inmutable `fiscal_records` al ejecutar `pay_bill` |
| Cadena `SHA-256` por NIF (`SELECT ... FOR UPDATE`) | `[ ]` | Requiere serialización y triggers `BEFORE UPDATE/DELETE` en PostgreSQL |
| Factura simplificada + completa y desglose de IVA | `[ ]` | Tipos de IVA/IGIC por plato y `tax_breakdown` ya listos en `P1.3`; faltan datos fiscales del cliente (factura completa) y rectificativas en `P2` |
| URL QR AEAT + etiqueta `"VERI*FACTU"` en el ticket | `[ ]` | Ticket imprimible/QR en pantalla en P1; payload oficial AEAT en P2 |
| Aislamiento multi-tenant y modelo de certificado | `[ ]` | Faltan NIF, razón social, serie y modelo de representación (ADR-006) |
| Envío AEAT y cola outbox ante caídas de red | `[ ]` | Modo `VERI*FACTU` en tiempo real + cola de reintentos en DB |
