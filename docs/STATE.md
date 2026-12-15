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
- **Base de datos:** SQLAlchemy 2.0 + Alembic (`0001_esquema_inicial` → `0002_esquema_v3`, tabla de versiones `alembic_version_mi_restaurante`, auto-aplicadas en el `lifespan` salvo `AUTO_MIGRATE=0`). **PostgreSQL 16** en desarrollo local (`docker-compose.yml`) y producción (Render vía `DATABASE_URL`), manteniendo tipos portables (`JSON_PORTABLE`, `partial_unique`, `PRAGMA foreign_keys=ON`) para tests herméticos. Fuente de verdad del esquema: [`docs/schema.dbml`](schema.dbml) (19 tablas, 154 columnas, 37 relaciones, verificada por `backend/tests/test_schema_doc.py`).
- **Aritmética monetaria exacta (`P0.4`):** Todas las columnas monetarias (`items.price`, `orders_item.unit_price`, `bills.total`, `bill_items.unit_price`) usan `Numeric(10, 2, asdecimal=True)` (`Decimal`), cálculo puro en `Decimal` y serialización JSON canónica en string de 2 decimales (ej. `"12.50"`).
- **Autenticación, multi-tenancy y permisos (`P0.1`, `P0.2`, `P0.3`):**
  - Login por **email + contraseña** (`hashlib.scrypt`), tokens Bearer firmados (`itsdangerous`, 30 días) + cookie `HttpOnly` `session_token`, recuperación por correo vía **API HTTPS de Brevo** (`urllib.request`) con fallback SMTP y log en local.
  - **`P0.2`:** El usuario actuante se deriva exclusivamente del token/cookie (`get_current_user`); cualquier `user_id` enviado en el JSON es ignorado y las rutas `/api/users/{id}*` validan `user_id == current_user.id` (`403` si no coincide).
  - **`P0.3`:** Todas las rutas de staff validan pertenencia activa (`users_restaurants_roles.ended_at IS NULL`) y privilegios del rol (`owner`, `manager`, `waiter`, `cook`), devolviendo `403` ante acceso cruzado entre restaurantes o falta de permiso.
- **Frontend (`frontend/`):** Espacio desacoplado para la app en **React + `shadcn/ui` + CSS**, integrado contra el contrato OpenAPI 3.1 exportado en [`frontend/contracts/openapi.json`](../frontend/contracts/openapi.json) (`make openapi`). El prototipo Vanilla JS original se conserva como referencia en `frontend/legacy/`.
- **Móvil:** GitHub Actions ([`.github/workflows/build-apk.yml`](../.github/workflows/build-apk.yml)) genera APKs WebView con Capacitor.
- **Tests y CI (`P0.6`):** Suite `pytest` en `backend/tests/` con verificación de `ruff`, `mypy`, `pytest` (SQLite + PostgreSQL 16) y paridad OpenAPI en [`.github/workflows/ci.yml`](../.github/workflows/ci.yml).

---

## Contrato API (Fuente de Verdad — V3 + OpenAPI)

Todas las rutas devuelven JSON. Los errores usan `{"error": "<mensaje>"}` con HTTP `400`, `401`, `403`, `404`, `409` o `503`. Los importes monetarios se serializan como string con 2 decimales (`"12.50"`).
Contrato OpenAPI completo: [`frontend/contracts/openapi.json`](../frontend/contracts/openapi.json).

| Dominio | Método y Ruta | Auth / Permiso actual | Notas de petición / respuesta |
|---|---|---|---|
| **Sistema** | `GET /` · `GET /health` · `GET /ready` | Pública | Metadatos del servicio, liveness y readiness (`SELECT 1` DB) |
| **Auth** | `POST /api/auth/login` | Pública | `{email, password}` → `user` + Bearer `token` + cookie `session_token` |
| **Auth** | `POST /api/auth/logout` · `GET /api/auth/me` | Pública / Sesión | Cierra sesión / devuelve usuario activo (con `email`) o `401` |
| **Auth** | `POST /api/auth/forgot-password` · `POST /api/auth/reset-password` | Pública | Envía enlace por email (sin filtrar token) / actualiza contraseña (mín. 8 chars) |
| **Usuarios** | `POST /api/users` | Pública | Registro: `{username, email, password}` (`email` único, `username` no único) |
| **Usuarios** | `GET /api/users` · `GET /api/users/{id}` | `current_user` | Listar / ver perfil público (`{id, username}`) |
| **Usuarios** | `PATCH DELETE /api/users/{id}` | `current_user` (propio) | Editar o anonimizar cuenta propia (`403` ajena, `409` si es único propietario) |
| **Restaurantes** | `GET /api/restaurants` · `GET /api/restaurants/{id}` | Pública | Listar / ver restaurante (usado por la app de clientes) |
| **Restaurantes** | `GET POST /api/users/{id}/restaurants` | `current_user` (propio) | Listar propios / crear restaurante (asigna rol `owner`; `403` si `id` ajeno) |
| **Restaurantes** | `PATCH DELETE /api/restaurants/{id}` | `restaurant.manage` | Editar o archivar restaurante (`403` sin privilegio, `409` con mesas ocupadas) |
| **Mesas** | `GET /api/restaurants/{id}/tables` | Pública | `status` calculado (`libre`/`ocupada`); `?date&time&exclude_reservation` añade `reserved` |
| **Mesas** | `GET /api/tables/{id}` | Miembro activo | Ver detalle (`pending_bills` con `total` decimal y `reservations`) |
| **Mesas** | `POST /api/restaurants/{id}/tables` · `PATCH DELETE /api/tables/{id}` | `tables.manage` | Crear, editar o archivar mesa (`409` si está ocupada) |
| **Menú** | `GET /api/restaurants/{id}/menu` | Pública (`?archived=1`: `menu.manage`) | Listar platos activos; `?archived=1` requiere `menu.manage` |
| **Menú** | `GET /api/menu/{id}` | Miembro activo | Ver plato activo |
| **Menú** | `POST /api/restaurants/{id}/menu` · `PATCH DELETE /api/menu/{id}` · `POST /api/menu/{id}/restore` | `menu.manage` | CRUD, soft-delete y restauración de platos retirados |
| **Métodos de pago** | `GET /api/restaurants/{id}/payment-methods` | `bills.pay` o `payments.manage` | Listar métodos de pago activos |
| **Métodos de pago** | `POST /api/restaurants/{id}/payment-methods` · `DELETE /api/payment-methods/{id}` | `payments.manage` | Crear y archivar métodos de pago |
| **Comandas** | `GET /api/tables/{id}/orders` · `GET /api/orders/{id}` | `orders.view` | Comandas abiertas de la mesa / detalle de comanda |
| **Comandas** | `POST /api/tables/{id}/orders` | `orders.create` | Crear comanda (`items`, `requests`); autor derivado del token (`P0.2`) |
| **Comandas** | `PATCH /api/orders/{id}` | `orders.edit_any` / `orders.edit_own` / `orders.cancel` / `orders.set_status` | Ampliar, editar o cancelar platos atómicamente según privilegio |
| **Comandas** | `POST /api/orders/{id}/cancel` | `orders.cancel` | Cancelar comanda completa |
| **Platos de comanda** | `PATCH /api/order-items/{id}` | `orders.set_status` / `orders.edit_*` / `orders.cancel` | Cambiar estado, notas o bajar cantidad (`0` = cancelar) |
| **Facturación** | `GET /api/restaurants/{id}/bills` | `bills.view_history` | Historial con estado (`pendiente`, `pagada`, `anulada`) |
| **Facturación** | `POST /api/tables/{id}/bills` | `bills.issue` | Emitir factura total o plato a plato (`items`); autor derivado del token (`P0.2`) |
| **Facturación** | `GET /api/bills/{id}` | `bills.issue` / `bills.pay` / `bills.view_history` | Ver factura y sus líneas |
| **Facturación** | `POST /api/bills/{id}/pay` | `bills.pay` | Cobrar factura (`payment_method_id`) |
| **Facturación** | `POST /api/bills/{id}/void` | `bills.void` | Anular factura pendiente (`voided_by_user_id` derivado del token) |
| **Clientes** | `GET POST /api/customers` · `GET /api/customers/{id}` | Pública *(app clientes)* | Perfiles de cliente (`user_id` opcional; pendiente login de clientes) |
| **Clientes** | `DELETE /api/customers/{id}` | `current_user` | Anonimiza el perfil de cliente y cancela sus reservas futuras |
| **Reservas** | `POST /api/reservations` · `GET PATCH /api/reservations/{id}` · `POST /api/reservations/{id}/cancel` · `GET /api/customers/{id}/reservations` | Pública *(app clientes)* | Crear, ver, editar o cancelar reservas (conserva historial con `status='cancelada'`) |
| **Reservas** | `GET /api/restaurants/{id}/reservations` | `reservations.manage` | Reservas confirmadas del restaurante por fecha (`?date=`) y franja (`?time=`) |

---

## Deuda Técnica y Brechas Conocidas

1. **Rutas de cliente sin autenticación (`[BE][FE]`):** `/api/customers` y `/api/reservations/*` siguen abiertas para la app de comensales hasta vincular cuentas de cliente (`customers.user_id`) (ver `docs/OPEN_QUESTIONS.md`).
2. **Funcionalidades P1 pendientes de sprint:** Ventas en barra sin mesa (`P1.1`), tipos de IVA/IGIC y desglose (`P1.3`), pantalla de cocina (`P1.4`), ticket imprimible (`P1.5`), duración/solapes en reservas (`P1.6`) y rutas/UI de invitaciones (`P1.7`).
3. **Frontend React (`[FE]`):** Falta inicializar la aplicación React + `shadcn/ui` + CSS en `frontend/` consumiendo `frontend/contracts/openapi.json`.

*(Resueltos en `dev-auth-v3`: `P0.1` auth por email, `P0.2` usuario derivado del token, `P0.3` pertenencia y privilegios por rol, `P0.4` dinero exacto con `Decimal`, `P0.6` `pytest` + CI.)*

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
