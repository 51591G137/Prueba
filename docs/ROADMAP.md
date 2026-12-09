# Hoja de Ruta (Roadmap)

**Etiquetas:** `[BE]` Backend (Python) · `[FE]` Frontend (JS/TS) · `[DB]` Base de Datos y Lógica · `[API]` Contrato API
**Orden de prioridad:** P0 (Fundaciones y Seguridad) → P1 (MVP Operativo de Restaurante) → P2 (VeriFactu, antes de 2028) → P3 (Post-MVP)

---

## P0 — Fundaciones, Seguridad y Correcciones Críticas

- [ ] **P0.1 `[BE][FE][API]` Portar autenticación por email sobre V3 (ADR-007, ADR-008)**
  - *Trabajo:* Portar `backend/core/auth.py` (rechazando cuentas archivadas o con `is_active=False`), `backend/core/email.py`, endurecimiento de `SECRET_KEY`/cookies en `backend/__init__.py`, login `{email, password}` sobre `users.hashed_password`, recuperación de contraseña por email, `@login_required` en todas las rutas de staff (incluidas las nuevas de V3) y UI de login/reset en `static/js/restaurant/users.js`. Sin nuevas migraciones (`0002_esquema_v3` ya tiene las columnas).
  - *Criterio de aceptación:* Login por email+contraseña funciona; rutas de staff devuelven `401` sin sesión/token; `flask --app app db heads` devuelve una única cabeza (`0002`); todos los tests pasan.
- [ ] **P0.2 `[BE][FE][API]` Derivar el usuario activo desde el token/sesión**
  - *Trabajo:* Sustituir `acting_user(data)` por `get_auth_user()` en los 7 puntos de uso; dejar de enviar `user_id` desde el frontend en comandas y facturas.
  - *Criterio de aceptación:* Crear comandas, emitir/anular facturas funciona sin `user_id` en el payload y cualquier `user_id` inyectado es ignorado.
- [ ] **P0.3 `[BE]` Comprobación de pertenencia al restaurante y privilegios**
  - *Trabajo:* Aplicar guardas de acceso sobre `users_restaurants_roles` y `privileges` (ya modelados en V3) en todas las rutas de restaurante.
  - *Criterio de aceptación:* Test automatizado demuestra que Usuario A recibe `403` al acceder o modificar datos del Restaurante B o ejecutar acciones sin su privilegio.
- [ ] **P0.4 `[DB][BE][API]` Dinero exacto con `Decimal`**
  - *Trabajo:* Cambiar `Numeric(10, 2, asdecimal=False)` a `asdecimal=True` en `items`, `orders_item`, `bills` y `bill_items`; estandarizar serialización exacta en JSON (string o céntimos enteros).
  - *Criterio de aceptación:* Cero conversiones a `float()` en cálculos de totales; tests de redondeo en verde.
- [x] **P0.5 `[DB]` Proteger historial de facturas ante borrados en cascada**
  - *Hecho en V3:* `0002_esquema_v3` elimina cascadas destructivas y aplica soft-delete/anonimización.
- [ ] **P0.6 `[BE]` `pytest` + GitHub Actions CI en push/PR**
  - *Trabajo:* Añadir `pytest` para ejecutar `tests/test_api.py`, `tests/test_migrations.py` y `tests/test_schema_doc.py` automáticamente en cada push/PR.
  - *Criterio de aceptación:* Workflow de CI en verde en GitHub Actions.
- [ ] **P0.7 `[API]` Sincronizar `README.md` con `docs/STATE.md`**
  - *Trabajo:* Actualizar `README.md` tras completar P0.1 (login activo, rutas `/api/auth/*`, referencia a `docs/STATE.md`).
  - *Criterio de aceptación:* `README.md` no contradice el estado real de autenticación ni el contrato API.

---

## P1 — MVP Operativo de Restaurante (Prioridad antes de VeriFactu)

- [ ] **P1.1 `[DB][BE][FE][API]` Ventas en barra / mostrador (sin mesa)**
  - *Trabajo:* Soportar comandas y facturas con `table_id = NULL` y `table_name = "Barra"` (u otra etiqueta), permitiendo varias cuentas abiertas simultáneas en barra y una vista de barra en el frontend.
  - *Criterio de aceptación:* El personal puede tomar, servir y cobrar pedidos de barra sin asignar una mesa física.
- [x] **P1.2 `[BE][FE]` Editar y eliminar restaurantes y métodos de pago**
  - *Hecho en V3:* Edición y archivado (soft-delete) de restaurantes y archivado de métodos de pago ya implementados.
- [ ] **P1.3 `[DB][BE][FE]` Tipos de IVA y desglose fiscal**
  - *Trabajo:* Añadir tipo de IVA por plato (`10%` comida, `21%` alcohol, etc.), copiarlo en `orders_item` / `bill_items` al pedir/facturar y exponer el desglose (base imponible + cuota por tipo + total) en factura y UI.
  - *Criterio de aceptación:* Pedidos mixtos calculan base, cuota por tipo y total exactos.
- [ ] **P1.4 `[FE]` Pantalla dedicada de cocina / barra**
  - *Trabajo:* *Parcialmente hecho en V3* (estado por plato, `necesita_cocina` y rol `cook` ya existen). Falta la vista dedicada en `/restaurante/` que filtre platos pendientes y permita avanzar su estado con un toque.
  - *Criterio de aceptación:* Cocina ve solo platos con `necesita_cocina=True` y cambia su estado sin entrar mesa por mesa.
- [ ] **P1.5 `[FE]` Ticket imprimible (impresión navegador / PDF / QR en pantalla)**
  - *Trabajo:* Vista de ticket/recibo usando `window.print()` y CSS `@media print` (con hueco preparado para el QR de P2).
  - *Criterio de aceptación:* Las facturas cobradas se imprimen o guardan en PDF limpiamente sin librerías de impresora.
- [ ] **P1.6 `[DB][BE]` Duración de reservas y prevención de solapes**
  - *Trabajo:* *Parcialmente hecho en V3* (cancelar ya conserva historial). Falta añadir duración de reserva y rechazar solapes en la misma mesa.
  - *Criterio de aceptación:* Reservar dentro de la ventana ocupada de otra reserva devuelve `409`.
- [ ] **P1.7 `[BE][FE]` Gestión de equipo e invitaciones**
  - *Trabajo:* Exponer rutas y pantalla para `invitations` y asignación de roles (ya modelados en V3), sobre el login real de P0.1.
  - *Criterio de aceptación:* Un propietario invita por email, la persona acepta con su cuenta y obtiene su rol en el restaurante.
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
