# Registro de Decisiones de Arquitectura (ADR)

Historial en orden cronológico inverso. Entradas breves: Contexto · Opciones · Decisión · Consecuencias.

---

## ADR-012: Portado funcional desde `main` (migración `0004`: horarios de carta, `kitchen_only`, bandeja de invitaciones) y app React `/cliente`

- **Fecha:** 2026-12-16
- **Estado:** Aceptada
- **Contexto:** Tras divergir `dev-auth-v3`, la rama `main` incorporó mejoras funcionales sobre el prototipo anterior: visibilidad de carta por horarios y días (`menu_schedules`), ciclo de vida completo de categorías (restauración, disponibilidad efectiva y bloqueo al pedir agotados), acotación `kitchen_only` para `cook`, autorización granular por acción en comandas, bandeja/rechazo de invitaciones y la app de comensales `/cliente`. Se requería portar todas estas capacidades de forma nativa a FastAPI + SQLAlchemy 2.0 + React 19 sin comprometer el endurecimiento de seguridad de `ADR-011`.
- **Opciones:**
  1. Replicar exactamente el comportamiento de `main`, devolviendo el token en `POST /api/restaurants/{id}/invitations`, añadiendo el endpoint dev-only `POST /api/restaurants/{id}/team` y manteniendo `/cliente` en Vanilla JS.
  2. Portar todas las reglas de negocio nativamente en la arquitectura `dev-auth-v3` (migración `0004_kitchen_only_and_menu_schedules`), preservando la no exposición de tokens en HTTP JSON mediante bandeja in-app (`GET /api/users/{id}/invitations`), omitiendo el bypass de desarrollo `/team` y construyendo `/cliente` en React 19 + `shadcn/ui` con `X-Manage-Token` y `/api/customers/me`.
- **Decisión:** Adoptar la opción 2:
  - **Migración `0004_kitchen_only_and_menu_schedules`:** Añadir `roles.kitchen_only` (`cook=true`) y la tabla `menu_schedules` (`days` máscara de 7 bits, `starts_at`, `ends_at`), manteniendo compatibilidad SQLite y PostgreSQL.
  - **Seguridad preservada (`ADR-011`):** `POST /api/restaurants/{id}/invitations` sigue sin devolver el token en JSON; se añaden `GET /api/users/{id}/invitations`, `GET /api/invitations/by-token/{token}` y rutas de aceptación/rechazo por ID o token con validación de que el invitador siga autorizado. No se porta el bypass dev-only `/team`.
  - **App de clientes `/cliente` en React:** Implementar `CustomerHomePage` (`/cliente`) y `CustomerRestaurantPage` (`/cliente/r/:restaurantId`) en `frontend/src/pages/CustomerApp.tsx` con perfiles de invitado (`X-Manage-Token`) o cuenta autenticada (`/api/customers/me`), reservas con zonas/solapes y carta filtrada por horario (`GET /api/restaurants/{id}/menu/sections`).
- **Consecuencias:**
  - `+` Paridad funcional completa con `main` más seguridad `ADR-011` intacta y frontend unificado en React + `shadcn/ui`.
  - `!` Las instancias de PostgreSQL en Render que hayan ejecutado la migración `0003` divergente de `main` requieren un reseteo único del esquema antes de aplicar `0001` → `0004`.

---

## ADR-011: Endurecimiento integral de seguridad y cierre de funcionalidades backend P1 (migración `0003`)

- **Fecha:** 2026-12-16
- **Estado:** Aceptada
- **Contexto:** Antes de que el equipo de frontend arranque desde cero la aplicación en React + `shadcn/ui` contra `frontend/contracts/openapi.json`, era necesario cerrar las brechas de seguridad del backend (tokens no revocables, rutas abiertas de comensales `/api/customers` y `/api/reservations`, listado global `/api/users`, ausencia de rate limiting, CSRF en cookies, límite de cuerpo HTTP, cabeceras de seguridad y validación de URLs/caracteres de control) y completar las capacidades backend del MVP operativo (`P1.1`, `P1.3`, `P1.4`, `P1.5`, `P1.6`, `P1.7`, categorías y zonas).
- **Opciones:**
  1. Dejar las rutas de comensales abiertas y posponer el endurecimiento de tokens y los endpoints P1 hasta tener el nuevo frontend.
  2. Aplicar endurecimiento completo de seguridad en `app/core/`, `app/users/`, `app/customers/` y `app/reservations/`, añadir la migración no destructiva `0003_security_and_p1_mvp` y cerrar todos los endpoints P1 de backend en OpenAPI (`53` rutas).
- **Decisión:**
  - **Revocación de sesiones y reset de un solo uso:** Añadir `users.token_version` + huella SHA-256 de 16 caracteres `password_fingerprint` en tokens Bearer/reset, `POST /api/auth/logout-all`, exigencia de `current_password` al cambiar email o contraseña, login con verificación en tiempo constante (`DUMMY_PASSWORD_HASH`) y `PUBLIC_APP_URL` para evitar *Host-header poisoning*.
  - **Seguridad de comensales y aislamiento de directorio:** Emitir capability tokens firmados (`manage_token` vía `X-Manage-Token` o `?manage_token=`) para clientes/reservas invitados y endpoints autenticados `GET/POST /api/customers/me`, bloqueando la enumeración anónima (`401`/`403`); restringir `GET /api/users` y `GET /api/users/{id}` a compañeros con membresía activa compartida.
  - **Defensas perimetrales:** `RateLimiter` acotado en memoria (`429` + `Retry-After`, ignorando `X-Forwarded-For` salvo `USE_PROXY_HEADERS`), guardia CSRF por `Origin`/`Sec-Fetch-Site` en cookies, límite de cuerpo de `1 MiB` (`413`), cabeceras de seguridad (`HSTS` y `/docs` desactivado en producción), rechazo de bytes NUL/control y URLs `javascript:`/`data:`, y reglas Bandit `S` + Bugbear `B` en `ruff`.
  - **Cierre backend P1 (`0003_security_and_p1_mvp`):** Ventas en barra sin mesa (`P1.1`), `tax_rate` `Decimal(5,2)` y `tax_breakdown` (`P1.3`), cola de cocina/barra (`P1.4`), recibo imprimible (`P1.5`), `duration_minutes`/`guests`/solapes en reservas (`P1.6`), roles/miembros/invitaciones con `token_hash` SHA-256 y no-escalado (`P1.7`), más CRUD de categorías y zonas (`facilities`).
- **Consecuencias:**
  - `+` Backend endurecido de extremo a extremo y contrato OpenAPI completo de `53` rutas listo para que React + `shadcn/ui` integre todo P1 sin retrabajo.
  - `-` El rate limiter es en memoria por proceso (habrá que migrarlo a Redis si se despliegan múltiples workers simultáneos).

---

## ADR-010: Migración a FastAPI + Pydantic v2, paridad PostgreSQL, desacoplamiento con OpenAPI y cierre de P0

- **Fecha:** 2026-12-16
- **Estado:** Aceptada *(actualiza ADR-003 y ADR-005 según las decisiones de la reunión del 11/12/2026)*
- **Contexto:** Tras la reunión del 11/12/2026 (`MEETING-2026-12-11-DECISIONS.md`), el equipo acordó arrancar una base limpia con frontend desacoplado en React + `shadcn/ui` + CSS, usar PostgreSQL también en entorno local para mantener paridad con Render, y resolver la elección de framework backend y la deuda crítica P0 (`P0.2`, `P0.3`, `P0.4`, `P0.6`).
- **Opciones:**
  1. Mantener Flask 3.1 con `requirements.txt` y validación manual en `core/validation.py`, manteniendo documentación API exclusivamente manual.
  2. Migrar el backend a **FastAPI + Pydantic v2 + SQLAlchemy 2.0 + Alembic + PostgreSQL** gestionado con `uv` (`backend/pyproject.toml`), exportar el contrato `frontend/contracts/openapi.json` para React, y cerrar `P0.2` (usuario desde token), `P0.3` (pertenencia y privilegios por restaurante), `P0.4` (aritmética exacta con `Decimal`) y `P0.6` (`pytest` + CI).
- **Decisión:** Adoptar **FastAPI + Pydantic v2 + SQLAlchemy 2.0 + Alembic + PostgreSQL** con `uv`, separar `backend/` y `frontend/` con contrato `frontend/contracts/openapi.json` (actualizando ADR-003 sin eliminar `docs/STATE.md`), usar `docker-compose.yml` con PostgreSQL en local manteniendo tipos portables para tests herméticos en CI/local (actualizando ADR-005), y cerrar `P0.2`, `P0.3`, `P0.4` y `P0.6` preservando intacto el esquema V3 (`0002_esquema_v3`).
- **Consecuencias:**
  - `+` Validación tipada automática, contrato OpenAPI 3.1 siempre sincronizado para `frontend/`, aislamiento multi-tenant con RBAC activo, aritmética monetaria exacta con `Decimal` y suite `pytest` + `ruff` + `mypy` en CI.
  - `-` El prototipo Vanilla JS anterior pasa a `frontend/legacy/` como referencia hasta implementar las pantallas en React + `shadcn/ui`.

---

## ADR-009: Envío de correos por API HTTPS (Brevo) en lugar de SMTP en Render

- **Fecha:** 2026-12-11
- **Estado:** Aceptada
- **Contexto:** En el plan gratuito de Render el firewall bloquea el tráfico saliente en los puertos SMTP (`25`, `465`, `587`). Como `backend/core/email.py` usaba `smtplib.SMTP` sin `timeout`, las peticiones a `POST /api/auth/forgot-password` se quedaban colgadas hasta que Gunicorn mataba el worker por timeout (`SystemExit: 1`, HTTP `500`).
- **Opciones:**
  1. Subir a un plan de pago en Render para desbloquear los puertos SMTP `465` y `587`.
  2. Usar la API HTTPS de Resend (requiere dominio propio verificado para enviar a terceros).
  3. Usar la API REST HTTPS de Brevo (`POST https://api.brevo.com/v3/smtp/email`, 300 emails/día gratis sin dominio propio) mediante `urllib.request` de la librería estándar, manteniendo fallback SMTP con `timeout` explícito (`10s`) y log en consola en local.
- **Decisión:** Usar la **API HTTPS de Brevo** (`BREVO_API_KEY` + `EMAIL_FROM`) sobre `urllib.request` con timeout explícito (`EMAIL_TIMEOUT`, por defecto `10s`), conservando el fallback SMTP con timeout y el log en consola para desarrollo local.
- **Consecuencias:**
  - `+` Funciona en Render Free a coste 0 € sin dominio propio ni nuevas dependencias en `requirements.txt`, y un fallo de red ya no puede tumbar workers de Gunicorn.
  - `-` Requiere cuenta gratuita en Brevo, remitente verificado y configurar `BREVO_API_KEY` y `EMAIL_FROM` en Render.

---

## ADR-008: Login antes que comprobación de privilegios e invitaciones

- **Fecha:** 2026-12-09
- **Estado:** Aceptada
- **Contexto:** El README de `main` (V3) proponía implementar invitaciones y comprobación de privilegios antes que el login. Sin embargo, el código de autenticación ya está implementado en `dev-auth-backend` y el esquema V3 ya incluye `users.email`, `users.hashed_password` e `is_active`.
- **Opciones:**
  1. Implementar privilegios e invitaciones primero usando `user_id` del cuerpo JSON y migrar todo a tokens después.
  2. Portar primero el login por email sobre V3 (Fase B / P0.1) y construir inmediatamente los permisos e invitaciones sobre `get_auth_user()`.
- **Decisión:** Implementar **login primero** y después comprobaciones de pertenencia/privilegios e invitaciones.
- **Consecuencias:**
  - `+` Evita escribir y reescribir dos veces las comprobaciones de permisos; las invitaciones por email se aceptan con identidad real desde el primer día.
  - `-` Para pruebas locales se inicia sesión con email/contraseña en lugar de elegir usuario en un desplegable.

---

## ADR-007: Email como identificador único de acceso (`username` como nombre para mostrar)

- **Fecha:** 2026-12-02 *(actualizada 2026-12-09 para V3)*
- **Estado:** Aceptada
- **Contexto:** El personal no debe inventar ni recordar nombres de usuario únicos (dos camareros llamados «Carlos» no deben colisionar) y el correo ya es obligatorio para recuperar la contraseña. El esquema V3 de `main` ya alinea la tabla `users` con esto (`email varchar(254) unique`, `hashed_password`, `username` no único).
- **Opciones:**
  1. Mantener `username` como identificador único de acceso.
  2. Usar `email` (en minúsculas, único y obligatorio al registrarse) como único identificador de acceso y dejar `username` solo como nombre para mostrar (UI, correos, autoría).
- **Decisión:** Usar **`email`** para iniciar sesión; **`username`** es un nombre para mostrar no único (nunca se pide en el login). Se conserva el nombre de columna `username` y `hashed_password` de V3 para minimizar cambios.
- **Consecuencias:**
  - `+` UX de acceso más sencilla, sin colisiones de nombres y con recuperación de contraseña garantizada.
  - `-` El formulario de login y `POST /api/auth/login` usan `{email, password}` en lugar de `username`.

---

## ADR-006: Modo VeriFactu y custodia de certificados

- **Fecha:** 2026-12-02
- **Estado:** Parcialmente aceptada (modo `VERI*FACTU` + outbox **Aceptada**; custodia de certificados **Propuesta**)
- **Contexto:** El RRSIF permite envío en tiempo real (`VERI*FACTU`) o firma local XAdES + registro de eventos (`no VERI*FACTU`). Además, pedir a bares pequeños que suban y renueven su certificado `.p12` añade mucha fricción y riesgo de seguridad.
- **Opciones:**
  1. Modo `VERI*FACTU` (envío en tiempo real a AEAT + cola outbox en DB) vs `no VERI*FACTU` (firma XAdES local y log de eventos encadenado).
  2. Custodia: plataforma como *colaborador social* / *apoderado* usando su propio certificado con autorización del bar en AEAT vs almacenar los `.p12` de cada bar.
- **Decisión:**
  - **Aceptada:** Modo **`VERI*FACTU`** con cola outbox en base de datos para reintentos ante cortes de red.
  - **Propuesta (validar legalmente antes de P2):** Preferir ***colaborador social* / *apoderamiento*** frente a guardar claves privadas `.p12` de terceros.
- **Consecuencias:**
  - `+` Backend más simple (sin firma XML XAdES) y menor fricción de alta para los bares.
  - `-` Requiere tramitar/verificar el encaje legal de *colaborador social* o *apoderamiento* antes de lanzar P2.

---

## ADR-005: Estrategia de base de datos (SQLite en local, PostgreSQL en producción)

- **Fecha:** 2026-12-02
- **Estado:** Aceptada
- **Contexto:** SQLite facilita inspeccionar datos en local con extensiones del IDE durante P0/P1, mientras que producción en Render exige PostgreSQL persistente a coste 0 € y P2 necesitará bloqueos y triggers de Postgres.
- **Opciones:**
  1. Exigir Docker + PostgreSQL para todo el desarrollo local.
  2. Mantener SQLite en local (P0/P1), PostgreSQL en producción (plan gratuito sin caducidad) y añadir un job de PostgreSQL en CI cuando arranque P2.
- **Decisión:** **SQLite en desarrollo local** y **PostgreSQL en producción** (y en CI a partir de P2).
- **Consecuencias:**
  - `+` Cero fricción para levantar el entorno local.
  - `-` `SELECT ... FOR UPDATE` y los triggers de inmutabilidad de P2 deberán probarse en CI contra PostgreSQL.

---

## ADR-004: Ventas en barra y momento de emisión del ticket fiscal

- **Fecha:** 2026-12-02 *(actualizada 2026-12-09 para V3)*
- **Estado:** Aceptada
- **Contexto:** Los bares combinan mesas y consumiciones en barra sin mesa. En V3, `bills` soporta cobro plato a plato y varias facturas pendientes por mesa, y anular una factura ya conserva el registro (`voided_at`) en lugar de borrarlo.
- **Opciones:**
  1. Crear una mesa ficticia «Barra» y emitir registro fiscal al abrir la cuenta.
  2. Permitir `table_id = NULL` (con `table_name = "Barra"` al ser `NOT NULL`) para barra y emitir el registro fiscal inmutable **al cobrar** (`pay_bill`).
- **Decisión:** Soportar **barra con `table_id = NULL`** y emitir el registro fiscal **al cobrar**.
- **Consecuencias:**
  - `+` Mantiene el flujo actual de pre-facturas (`bills`) intacto y aprovecha el historial de anulaciones de V3.
  - `-` Las consultas de barra deben permitir múltiples cuentas abiertas con `table_id IS NULL`.

---

## ADR-003: Contrato API, documentación en español y `AGENTS.md`

- **Fecha:** 2026-12-02 *(actualizada 2026-12-09)*
- **Estado:** Aceptada
- **Contexto:** Equipo de 3 personas que trabaja con distintos agentes (Antigravity, Claude). Necesitamos una única fuente de verdad legible por Guillermo en español sin sobrecarga de herramientas OpenAPI.
- **Opciones:**
  1. Generar OpenAPI + carpetas separadas por ADR + una Skill bajo demanda para sincronizar docs.
  2. Mantener 3 archivos en español (`docs/STATE.md`, `docs/ROADMAP.md`, `docs/DECISIONS.md`), conservar el código en inglés y usar `AGENTS.md` (+ `CLAUDE.md`) como regla siempre activa para actualizar los docs en cada cambio relevante.
- **Decisión:** Estructura de **3 archivos en español bajo `docs/`** y regla siempre activa en **`AGENTS.md` / `CLAUDE.md`**.
- **Consecuencias:**
  - `+` Cero dependencias extra; cualquier agente lee y mantiene la documentación actualizada automáticamente.
  - `-` Requiere revisar que los PRs actualicen la tabla de `docs/STATE.md` cuando cambian rutas o payloads.

---

## ADR-002: Alcance del MVP y orden de prioridades

- **Fecha:** 2026-12-02 *(actualizada 2026-12-09 para V3)*
- **Estado:** Aceptada
- **Contexto:** La obligatoriedad de VeriFactu para sociedades se pospone a 2028; terminar el MVP operativo es más urgente. Además, V3 en `main` ya incorporó cobro plato a plato (cuentas divididas) y zonas (`facilities`).
- **Opciones:**
  1. Construir VeriFactu, modo offline y drivers ESC/POS antes de cerrar el MVP.
  2. Priorizar P0 → P1 (online, impresión por navegador/PDF/QR en pantalla) → P2 (VeriFactu), aceptando el cobro plato a plato y `facilities` ya presentes en V3.
- **Decisión:** Priorizar **P0 → P1 → P2**. Diferir a **P3** propinas, descuentos, consumiciones invitadas, ESC/POS y modo offline (PWA/IndexedDB).
- **Consecuencias:**
  - `+` Camino más corto hacia un MVP utilizable a coste 0 € para bares piloto.
  - `-` El MVP requiere conexión a internet durante el servicio.

---

## ADR-001: Endurecimiento de seguridad en auth y SMTP con Gmail

- **Fecha:** 2026-11-18
- **Estado:** Aceptada
- **Contexto:** La auditoría inicial detectó `SECRET_KEY` fija de respaldo, filtración del token de recuperación en la respuesta HTTP, rutas sin `@login_required`, login heredado sin contraseña y cookies sin endurecer.
- **Opciones:**
  1. RBAC completo + proveedor de correo externo (SendGrid/Resend).
  2. Exigir `SECRET_KEY` en Render, endurecer cookies, ocultar el token de reset, proteger rutas con `login_required` y usar `smtplib` estándar con Gmail App Password.
- **Decisión:** Endurecimiento mínimo + `smtplib` estándar. Detalles archivados en [`backend/docs/decisions/2026-11-18-auth-security-smtp.md`](../backend/docs/decisions/2026-11-18-auth-security-smtp.md) y [`2026-11-18-auth-security-smtp-walkthrough.md`](../backend/docs/decisions/2026-11-18-auth-security-smtp-walkthrough.md).
- **Consecuencias:**
  - `+` Cerró brechas críticas sin añadir dependencias.
  - `-` Quedó pendiente portar estos cambios sobre el esquema V3 (P0.1) y añadir comprobación de privilegios por restaurante (P0.3).
