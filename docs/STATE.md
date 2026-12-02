# System State

**Last updated:** 2026-12-02

## Team Ownership

| Area | Owner | Tag |
|---|---|---|
| Backend (Python / Flask) | Jesús García | `[BE]` |
| Frontend (JS / TS) | JAvier Fernández | `[FE]` |
| DB Schema & Business Logic | Guillermo García | `[DB]` |
| Cross-Cutting API Contract | Shared | `[API]` |

---

## Architecture Snapshot

- **Backend:** Flask 3.1 app factory (`backend/__init__.py`), modular blueprints (`models.py`, `service.py`, `routes.py`), dependencies pinned in `requirements.txt`.
- **Database:** SQLAlchemy 2 + Flask-Migrate/Alembic (migrations `0001`–`0003`, auto-applied on boot unless `AUTO_MIGRATE=0`). SQLite for local development, PostgreSQL in production (`DATABASE_URL`). Schema source of truth: [`docs/schema.dbml`](schema.dbml) (verified by `tests/test_schema_doc.py`).
- **Auth:** `itsdangerous` signed 30-day Bearer tokens + Flask session cookies, password reset via stdlib `smtplib` (logs fallback when SMTP is unconfigured). `login_required` verifies authentication only — **no tenant/restaurant ownership or role checks yet**.
- **Frontend:** Vanilla JS ES modules (no build step, no TypeScript), hash router, two SPAs ([`static/restaurante.html`](../static/restaurante.html) and [`static/cliente.html`](../static/cliente.html)).
- **Mobile:** GitHub Actions workflow ([`.github/workflows/build-apk.yml`](../.github/workflows/build-apk.yml)) generates a Capacitor WebView APK pointing to the Render URL.
- **Tests:** 3 plain Python scripts (`tests/test_api.py`, `tests/test_migrations.py`, `tests/test_schema_doc.py` — 217 total checks). No `pytest` and no CI test workflow yet.

---

## API Contract (Source of Truth)

All API endpoints return JSON. Errors use `{"error": "<message>"}` with HTTP `400`, `401`, `404`, or `409`.
Update this table in the same PR as any route or payload change.

| Domain | Method & Path | Auth | Request / Response Notes |
|---|---|---|---|
| **Pages & Health** | `GET /` · `GET /restaurante/` · `GET /cliente/` · `GET /health` | Public | Serves HTML entrypoints and health check |
| **Auth** | `POST /api/auth/login` | Public | `{username, password}` → user + Bearer `token` + session cookie *(P0: switch to `{email, password}` per ADR-007)* |
| **Auth** | `POST /api/auth/logout` | Public | Clears session cookie |
| **Auth** | `GET /api/auth/me` | Public | Returns authenticated user or `null`/401 |
| **Auth** | `POST /api/auth/forgot-password` | Public | `{email}` → sends reset email (or logs link in dev) |
| **Auth** | `POST /api/auth/reset-password` | Public | `{token, password}` → updates password hash |
| **Users** | `GET /api/users` | Public *(P0: protect)* | Lists all users (used by staff UI) |
| **Users** | `POST /api/users` | Public | `{username, email, password?}` *(P0: require `email` & `password`; `username` becomes non-unique display name)* |
| **Users** | `GET PATCH DELETE /api/users/<id>` | `login_required` | `DELETE` cascades exclusive restaurants |
| **Restaurants** | `GET /api/restaurants` · `GET /api/restaurants/<id>` | Public | List all / get one restaurant |
| **Restaurants** | `GET POST /api/users/<id>/restaurants` | `login_required` | List / create restaurant for user |
| **Tables** | `GET /api/restaurants/<id>/tables` | Public | Computed `status` (`libre`/`ocupada`); `?date&time&exclude_reservation` adds `reserved` |
| **Tables** | `POST /api/restaurants/<id>/tables` | `login_required` | `{name, capacity}` |
| **Tables** | `GET PATCH DELETE /api/tables/<id>` | `login_required` | Includes `pending_bill` and `reservations` count |
| **Menu** | `GET /api/restaurants/<id>/menu` | Public | List menu items |
| **Menu** | `POST /api/restaurants/<id>/menu` | `login_required` | `{name, description, price}` |
| **Menu** | `GET PATCH DELETE /api/menu/<id>` | `login_required` | Item CRUD |
| **Payments** | `GET POST /api/restaurants/<id>/payment-methods` | `login_required` | List / create `{name}` |
| **Orders** | `GET POST /api/tables/<id>/orders` | `login_required` | `POST` takes `{user_id, items:[{item_id, quantity}], requests}` *(P0: drop `user_id`)* |
| **Orders** | `GET PATCH DELETE /api/orders/<id>` | `login_required` | `status`: `pedido`, `en_preparacion`, `listo_para_servir`, `servido`, `cancelado`; `items` replaces lines |
| **Billing** | `GET /api/restaurants/<id>/bills` | `login_required` | Lists bills (currently mutable pre-bill) |
| **Billing** | `POST /api/tables/<id>/bills` | `login_required` | Issues pending bill `{user_id}` *(P0: drop `user_id`)* |
| **Billing** | `GET DELETE /api/bills/<id>` | `login_required` | View / void pending bill (hard-deletes `Bill` row) |
| **Billing** | `POST /api/bills/<id>/pay` | `login_required` | `{payment_method_id}` → marks paid (`close_datetime`) |
| **Customers** | `GET /api/customers` | `login_required` | Lists customers |
| **Customers** | `POST /api/customers` · `GET /api/customers/<id>` · `GET /api/customers/by-phone/<phone>` | Public *(P0: review)* | `{phone, name}`; phone-only lookup without verification |
| **Reservations** | `POST /api/reservations` · `GET PATCH DELETE /api/reservations/<id>` | Public *(P0: review)* | `{customer_id, table_id, date, time}` (also accepts `phone`/`name`) |
| **Reservations** | `GET /api/customers/<id>/reservations[?from]` · `GET /api/customers/by-phone/<phone>/reservations` | Public *(P0: review)* | Customer booking history |
| **Reservations** | `GET /api/restaurants/<id>/reservations?date[&time]` | `login_required` | Restaurant bookings for a date/slot |

---

## Known Gaps & Technical Debt

1. **No tenant isolation (`[BE]`):** Any authenticated user can read or mutate any restaurant's tables, menu, orders, and bills (`users_restaurants` is not enforced).
2. **Client-supplied `acting_user` (`[BE][FE][API]`):** `acting_user()` trusts `user_id` from the JSON body (`orders.js`, `table-detail.js`) instead of `get_auth_user()`, allowing audit-trail spoofing.
3. **Open PII & reservation endpoints (`[BE]`):** `GET /api/users` is public; `/api/customers/by-phone/*` and `/api/reservations/*` allow unauthenticated enumeration and cancellation of other people's bookings.
4. **Float money (`[DB][BE][API]`):** `Numeric(asdecimal=False)` and `float()` serialization risk rounding errors on tax/fiscal totals.
5. **Fiscal history cascade delete (`[DB]`):** `bills.restaurant_id` uses `ON DELETE CASCADE`, which wipes billing history if a restaurant is deleted.
6. **Passwordless registration bug (`[BE][FE]`):** `users.js` marks password as optional, but `authenticate_user()` rejects `password_hash = NULL`, breaking post-registration auto-login.
7. **Outdated `README.md` (`[API]`):** Claims no auth exists, references port `5000` instead of `5001`, omits `/api/auth/*`, and instructs deleting files that no longer exist.
8. **Username-based login (`[DB][BE][FE][API]`):** Login currently authenticates by `username` while `email` is nullable; switching to `email` as unique login ID and `username` as non-unique display name (ADR-007).

---

## VeriFactu Compliance Checklist (Post-MVP / Target: ahead of 2028)

| RRSIF Pillar | Status | Notes |
|---|---|---|
| Append-only fiscal ledger emitted at payment | `[ ]` | `bills` stays mutable pre-bill ("la cuenta"); new `fiscal_records` table required |
| Per-NIF `SHA-256` hash chain (`SELECT ... FOR UPDATE`) | `[ ]` | Requires PostgreSQL serialization + `BEFORE UPDATE/DELETE` triggers |
| Simplified + full invoices & VAT breakdown | `[ ]` | Needs per-item IVA rates, customer NIF/name (full invoice), and rectificatives |
| QR URL + `"VERI*FACTU"` label on ticket | `[ ]` | Browser print / PDF / on-screen QR in MVP; AEAT QR payload in P2 |
| Multi-tenant taxpayer isolation & cert/representation | `[ ]` | Restaurant NIF, legal name, series, and representation model (ADR-006) |
| AEAT transmission & offline outbox retry queue | `[ ]` | VERI\*FACTU real-time send + DB retry queue on network loss |
