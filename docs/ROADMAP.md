# Hoja de Ruta (Roadmap)

**Etiquetas:** `[BE]` Backend (Python) · `[FE]` Frontend (JS/TS) · `[DB]` Base de Datos y Lógica · `[API]` Contrato API
**Orden de prioridad:** P0 (Fundaciones y Seguridad) → P1 (MVP Operativo de Restaurante) → P2 (VeriFactu, antes de 2028) → P3 (Post-MVP)

---

## P0 — Fundaciones, Seguridad y Correcciones Críticas

- [x] **P0.1 `[BE][FE][API]` Portar autenticación por email sobre V3 (ADR-007, ADR-008)**
  - *Hecho en `dev-auth-v3`:* `core/auth.py`, `core/email.py`, endurecimiento de `SECRET_KEY`/cookies, login `{email, password}` sobre `users.hashed_password`, recuperación por email, `@login_required` en todas las rutas de staff y UI en `users.js`/`restaurants.js` (sin nuevas migraciones; cabeza única `0002`).
- [x] **P0.2 `[BE][FE][API]` Derivar el usuario activo desde el token/sesión**
  - *Hecho en `dev-auth-v3`:* `get_current_user` en FastAPI deriva el usuario del Bearer token/cookie; los schemas Pydantic ignoran cualquier `user_id` en el payload; limpiado `user_id` en `frontend/legacy/js/restaurant/*.js`.
- [x] **P0.3 `[BE]` Comprobación de pertenencia al restaurante y privilegios**
  - *Hecho en `dev-auth-v3`:* `require_restaurant_member` y `require_privilege` aplicados en todas las rutas de staff sobre `users_restaurants_roles` y `privileges`, con tests de aislamiento `403` entre restaurantes y por rol.
- [x] **P0.4 `[DB][BE][API]` Dinero exacto con `Decimal`**
  - *Hecho en `dev-auth-v3`:* `Numeric(10, 2, asdecimal=True)` en modelos, aritmética pura `Decimal` (`MoneyInput`/`MoneyOutput`) y serialización JSON en string de 2 decimales (`"12.50"`), sin `float()`.
- [x] **P0.5 `[DB]` Proteger historial de facturas ante borrados en cascada**
  - *Hecho en V3:* `0002_esquema_v3` elimina cascadas destructivas y aplica soft-delete/anonimización.
- [x] **P0.6 `[BE]` `pytest` + GitHub Actions CI en push/PR**
  - *Hecho en `dev-auth-v3`:* Suite `pytest` completa en `backend/tests/` y workflow `.github/workflows/ci.yml` (`ruff`, `mypy`, `pytest` SQLite + PostgreSQL 16, paridad OpenAPI).
- [x] **P0.7 `[API]` Sincronizar `README.md` con `docs/STATE.md`**
  - *Hecho en `dev-auth-v3`:* `README.md`, `backend/README.md`, `frontend/README.md`, `docs/STATE.md` y `frontend/contracts/openapi.json` sincronizados.

---

## P1 — MVP Operativo de Restaurante (Prioridad antes de VeriFactu)

- [x] **P1.1 `[DB][BE][FE][API]` Ventas en barra / mostrador (sin mesa)**
  - *Hecho en backend (`dev-auth-v3`, `0003`):* `GET/POST /api/restaurants/{id}/bar/orders` y `POST /api/restaurants/{id}/bar/bills` soportan pedidos y cobros con `table_id = NULL`, con bloqueo en `archive_restaurant` si hay consumiciones de barra pendientes.
  - *Hecho en frontend (`dev-auth-v3`):* vista de barra (`BarTab`) en React + `shadcn/ui` con creación de comandas, ampliación de líneas y cobro inmediato.
- [x] **P1.2 `[BE][FE]` Editar y eliminar restaurantes y métodos de pago**
  - *Hecho en V3:* Edición y archivado (soft-delete) de restaurantes y archivado de métodos de pago ya implementados.
- [x] **P1.3 `[DB][BE][FE]` Tipos de IVA y desglose fiscal**
  - *Hecho en backend (`dev-auth-v3`, `0003`–`0004`):* `tax_rate` `Numeric(5, 2)` en `items`, `orders_item` y `bill_items`, `tax_breakdown` exacto en `Decimal`, más categorías con disponibilidad, `menu_schedules` por horario local y `GET /api/restaurants/{id}/menu/sections`.
  - *Hecho en frontend (`dev-auth-v3`):* selector de IVA/IGIC, edición/restauración de categorías y horarios en `MenuTab`, y carta por horario en `/cliente`.
- [x] **P1.4 `[FE]` Pantalla dedicada de cocina / barra**
  - *Hecho en backend (`dev-auth-v3`, `0003`–`0004`):* `GET /api/restaurants/{id}/kitchen/items?station=cocina|barra|todos`, `PATCH /api/order-items/{id}` y acotación `roles.kitchen_only` para `cook`.
  - *Hecho en frontend (`dev-auth-v3`):* tablero KDS de 3 columnas en `KitchenTab` con indicador de espera (`>= 15 min`), retroceso de estado y bloqueo de estación para `kitchen_only`.
- [x] **P1.5 `[FE]` Ticket imprimible (impresión navegador / PDF / QR en pantalla)**
  - *Hecho en backend (`dev-auth-v3`, `0003`):* `GET /api/bills/{id}/receipt` devuelve el recibo estructurado (cabecera, líneas, `tax_breakdown`, método de pago y hueco para QR P2).
  - *Hecho en frontend (`dev-auth-v3`):* vista de recibo imprimible en React (`BillsTab`) con `window.print()`.
- [x] **P1.6 `[DB][BE]` Duración de reservas y prevención de solapes**
  - *Hecho en `dev-auth-v3` (`0003`):* `duration_minutes` (defecto `90`, rango `15`–`480`), `guests` con validación de capacidad de mesa y detección de solapes horarios devolviendo `409`.
- [x] **P1.7 `[BE][FE]` Gestión de equipo e invitaciones**
  - *Hecho en backend (`dev-auth-v3`, `0003`–`0004`):* `my-access`, `roles` (`grantable`, `kitchen_only`), `members` (`assigned_by`, `editable` y bloqueo transaccional), `invitations` (token SHA-256 sin exposición en JSON), bandeja `GET /api/users/{id}/invitations`, `by-token` y `accept`/`decline`.
  - *Hecho en frontend (`dev-auth-v3`):* pantallas de equipo (`TeamTab`), bandeja `"Invitaciones para ti"` en `RestaurantsPage`, `AcceptInvitationPage` y app pública `/cliente` (`CustomerHomePage`, `CustomerRestaurantPage`).
- [ ] **P1.8 `[BE]` Hosting MVP a 0 € con PostgreSQL persistente**
  - *Trabajo:* Conectar un PostgreSQL gratuito que no caduque (p. ej., Neon/Supabase/Aiven) vía `DATABASE_URL` en Render, manteniendo SQLite para desarrollo local.
  - *Criterio de aceptación:* Los datos sobreviven a reinicios/reposo de Render con coste 0 €/mes.

---

## P2 — Motor de Cumplimiento VeriFactu (Antes de obligatoriedad 2028)

- [ ] **P2.1 `[DB][BE]` Perfil fiscal del restaurante y numeración correlativa**
  - *Trabajo:* Añadir `nif`, `legal_name`, domicilio fiscal y `serie` por restaurante; garantizar numeración secuencial sin saltos por `(nif, serie, año)`.
  - *Criterio de aceptación:* Numeración estrictamente correlativa bajo cobros concurrentes.
- [ ] **P2.2 `[DB]` Tabla append-only `fiscal_records` al cobrar**
  - *Trabajo:* Generar registros inmutables al ejecutar `pay_bill` (manteniendo `bills` como pre-factura mutable); bloquear `UPDATE`/`DELETE` mediante triggers en PostgreSQL.
  - *Criterio de aceptación:* Cualquier intento de `UPDATE` o `DELETE` en `fiscal_records` falla a nivel de base de datos.
- [ ] **P2.3 `[BE][DB]` Encadenamiento `SHA-256` por NIF**
  - *Trabajo:* Calcular huella `SHA-256` RRSIF encadenando cada registro con el anterior del mismo NIF mediante `SELECT ... FOR UPDATE` en PostgreSQL (probado en CI contra Postgres).
  - *Criterio de aceptación:* Un verificador independiente valida la cadena intacta tras pruebas de concurrencia.
- [ ] **P2.4 `[BE][FE]` Factura simplificada, completa y rectificativa**
  - *Trabajo:* Soportar *factura simplificada* (ticket por defecto), *factura completa* (con NIF/nombre del cliente) y registros de *anulación* / rectificativas en lugar de modificar facturas cobradas.
  - *Criterio de aceptación:* Toda corrección emite un nuevo registro enlazado sin alterar el original.
- [ ] **P2.5 `[BE][FE]` URL QR de la AEAT y etiqueta `"VERI*FACTU"`**
  - *Trabajo:* Generar la URL oficial del QR de verificación AEAT y mostrar `"VERI*FACTU"` en el ticket imprimible y en pantalla.
  - *Criterio de aceptación:* El QR codifica NIF, serie/número, fecha e importe según especificación AEAT.
- [ ] **P2.6 `[BE]` Cliente AEAT modo `VERI*FACTU` y cola outbox de reintentos**
  - *Trabajo:* Cliente SOAP contra sandbox AEAT + tabla outbox y worker sencillo de reintentos (sin Celery/Redis) para reenviar automáticamente cuando vuelva la red.
  - *Criterio de aceptación:* Ante caída simulada de red/AEAT, el registro se guarda y se envía en orden al recuperarse la conexión.
- [ ] **P2.7 `[BE]` Integración de certificado / representación (ADR-006)**
  - *Trabajo:* Implementar el modelo elegido (*colaborador social* / *apoderamiento* vs `.p12` por local).
  - *Criterio de aceptación:* Envío correcto a sandbox AEAT para múltiples NIFs aislados.
- [ ] **P2.8 `[API]` Documentación de cumplimiento y *declaración responsable***
  - *Trabajo:* Redactar la *declaración responsable* y completar el checklist de `docs/STATE.md`.
  - *Criterio de aceptación:* Checklist VeriFactu al 100 % antes de activar modo fiscal en producción.

---

## P3 — Diferido Explícitamente (Post-MVP)

- Propinas, descuentos y **consumiciones invitadas** (cortesías de la casa; no confundir con `invitations` de equipo). *(Nota: el cobro plato a plato / cuentas divididas y `facilities` ya entraron en V3).*
- Toma de comandas offline en el navegador (PWA + IndexedDB; posible mejora de pago).
- Drivers directos de impresora térmica ESC/POS.
- Cadenas multi-local, fidelización de clientes, analítica avanzada, app nativa (el APK WebView es suficiente), migración a TypeScript, suite automatizada de frontend.
