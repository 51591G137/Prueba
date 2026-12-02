# Roadmap

**Tags:** `[BE]` Backend (Python) · `[FE]` Frontend (JS/TS) · `[DB]` DB & Business Logic · `[API]` Cross-Cutting API Contract
**Priority Order:** P0 (Foundations) → P1 (Core Restaurant MVP) → P2 (VeriFactu Compliance, ahead of 2028 mandate) → P3 (Post-MVP)

---

## P0 — Foundations & Critical Fixes (Next Sprint)

- [ ] **P0.1 `[BE]` Tenant isolation guard**
  - *Work:* Add `restaurant_access(restaurant_id)` check using `users_restaurants` on every restaurant-, table-, menu-, order-, bill-, payment-, and reservation-scoped staff route.
  - *Acceptance:* Automated test verifies authenticated User A receives `403` when reading or mutating Restaurant B.
- [ ] **P0.2 `[BE][FE][API]` Derive acting user from auth token/session**
  - *Work:* Replace `acting_user(data)` body lookup with `get_auth_user()` on order/bill creation; stop sending `user_id` from `orders.js` and `table-detail.js`.
  - *Acceptance:* Creating orders/bills without `user_id` in payload succeeds and records the authenticated user's ID; forged `user_id` is ignored.
- [ ] **P0.3 `[BE][FE]` Lock down PII & fix registration mismatch**
  - *Work:* Put `GET /api/users` behind `login_required` (scoped to shared restaurants or current user); make password required in `users.js` registration; scope/protect `/api/customers/*` and `/api/reservations/*` (e.g., signed phone-scoped customer token or explicit minimum safeguard).
  - *Acceptance:* Unauthenticated `GET /api/users` returns `401`; registering a staff user logs in cleanly; unauthenticated callers cannot enumerate or cancel arbitrary reservations by ID/phone.
- [ ] **P0.4 `[DB][BE][API]` Exact decimal money**
  - *Work:* Switch `Numeric(10, 2, asdecimal=False)` to `asdecimal=True` across `items`, `orders_item`, and `bills`; standardize JSON money representation (string or integer cents per ADR).
  - *Acceptance:* Zero `float()` conversions in billing/order totals; rounding tests pass for multi-line quantities.
- [ ] **P0.5 `[DB]` Protect billing history from cascade delete**
  - *Work:* Migration changing `bills.restaurant_id` FK from `ON DELETE CASCADE` to `RESTRICT` (or `NO ACTION`).
  - *Acceptance:* Deleting a restaurant with existing bills fails cleanly instead of wiping billing records; migration up/down test passes.
- [ ] **P0.6 `[BE]` `pytest` wrapper + GitHub Actions CI**
  - *Work:* Add `pytest` to dev/test dependencies, wrap existing `tests/test_*.py` scripts so `pytest` runs all 217+ checks, and add a CI workflow running on push/PR.
  - *Acceptance:* `pytest` runs green locally and on GitHub Actions for every PR.
- [ ] **P0.7 `[API]` Sync `README.md` with `docs/STATE.md`**
  - *Work:* Update port (`5001`), document auth flows, remove obsolete file-deletion instructions, and point API contract readers to `docs/STATE.md`.
  - *Acceptance:* `README.md` contains zero references to deleted files or disabled auth.
- [ ] **P0.8 `[DB][BE][FE][API]` Email as unique login identifier (ADR-007)**
  - *Work:* Enforce `users.email` as `NOT NULL` (lowercase, `UNIQUE`) via migration; drop the uniqueness check on `username` so it acts purely as a display name; update `POST /api/auth/login`, `POST /api/users`, and `static/js/restaurant/users.js` to authenticate with `{email, password}` and never ask for `username` at login.
  - *Acceptance:* Login works with `{email, password}`; two users can share the same display name (`username`); missing or duplicate emails fail with `400`/`409`.

---

## P1 — Core Restaurant MVP (Priority before VeriFactu)

- [ ] **P1.1 `[DB][BE][FE][API]` Counter / Bar sales (no table)**
  - *Work:* Allow `orders.table_id` and `bills.table_id` to be `NULL` (with optional counter label/identifier), allow multiple concurrent open/pending counter bills per restaurant, and add a Counter/Bar sales view in the staff UI.
  - *Acceptance:* Staff can create, serve, and pay bar/counter orders without assigning a physical table; existing table service flow remains unaffected.
- [ ] **P1.2 `[BE][FE]` Edit & delete restaurants and payment methods**
  - *Work:* Add `PATCH`/`DELETE` routes and service checks for restaurants and payment methods (blocking deletion if referenced by paid bills), plus UI controls.
  - *Acceptance:* Staff can rename/update restaurants and manage payment methods end-to-end without DB errors.
- [ ] **P1.3 `[DB][BE][FE]` VAT / IVA rates & breakdown**
  - *Work:* Add VAT rate on `items` (e.g., `10%` food, `21%` alcohol), snapshot VAT rate and tax amount on `orders_item`/bill summary, and expose tax breakdown on bill JSON and UI.
  - *Acceptance:* Mixed-rate orders (food + drinks) compute exact base, VAT quota per rate, and gross total.
- [ ] **P1.4 `[FE]` Kitchen / Bar order queue view**
  - *Work:* Dedicated screen filtering orders by status (`pedido`, `en_preparacion`, `listo_para_servir`) with one-tap status progression using existing `/api/orders/*` endpoints.
  - *Acceptance:* Kitchen/bar staff see incoming orders and advance statuses without navigating per-table.
- [ ] **P1.5 `[FE]` Printable ticket / receipt (Browser Print / PDF / On-screen QR)**
  - *Work:* Printable ticket view using `window.print()` + `@media print` CSS (plus on-screen QR placeholder slot for P2).
  - *Acceptance:* Paid bills render a clean thermal-friendly receipt via browser print or Save as PDF without external printer libraries.
- [ ] **P1.6 `[DB][BE]` Reservation duration & overlap prevention**
  - *Work:* Add reservation duration (default slot window) and reject overlapping bookings on the same table instead of checking exact `time` equality only.
  - *Acceptance:* Booking a table within an occupied duration window returns `409`; tests cover boundary overlaps.
- [ ] **P1.7 `[BE]` €0 MVP hosting with persistent Postgres**
  - *Work:* Configure production deployment with a non-expiring free PostgreSQL tier (e.g., Neon/Supabase/Aiven) via `DATABASE_URL`, keeping SQLite for local dev.
  - *Acceptance:* Data survives Render service sleep/restarts at €0/month hosting cost.

---

## P2 — VeriFactu Compliance Engine (Ahead of 2028 Mandate)

- [ ] **P2.1 `[DB][BE]` Restaurant fiscal profile & invoice numbering**
  - *Work:* Add `nif`, `legal_name`, fiscal address, and invoice `serie` per restaurant; enforce gapless sequential numbering per `(nif, serie, year)`.
  - *Acceptance:* Invoices receive strictly monotonic numbers per NIF/series without gaps under concurrent payments.
- [ ] **P2.2 `[DB]` Append-only `fiscal_records` table at payment**
  - *Work:* Create immutable `fiscal_records` generated on `pay_bill` (keeping `bills` as mutable pre-bill "la cuenta"); enforce immutability with Postgres `BEFORE UPDATE/DELETE` triggers.
  - *Acceptance:* Any `UPDATE` or `DELETE` attempt on `fiscal_records` fails at the database level.
- [ ] **P2.3 `[BE][DB]` Per-NIF `SHA-256` hash chaining**
  - *Work:* Compute AEAT RRSIF `SHA-256` fingerprint chaining each record to the previous record for that `NIF`, serialized via `SELECT ... FOR UPDATE` on Postgres (tested against Postgres in CI).
  - *Acceptance:* Independent hash verifier validates an unbroken chain across concurrent payment tests on Postgres.
- [ ] **P2.4 `[BE][FE]` Simplified, full, & rectificative invoices**
  - *Work:* Support *factura simplificada* (default ticket), *factura completa* (capturing customer NIF/name), and rectificative/cancellation records (*alta* / *anulación*) instead of modifying paid bills.
  - *Acceptance:* Issuing a correction creates a linked rectificative/cancellation record without altering the original record.
- [ ] **P2.5 `[BE][FE]` AEAT QR URL & `"VERI*FACTU"` ticket label**
  - *Work:* Generate the official AEAT verification QR URL and `"VERI*FACTU"` label on the P1.5 printable/on-screen ticket.
  - *Acceptance:* QR encodes NIF, series/number, date, and total matching AEAT spec; `"VERI*FACTU"` text is visibly rendered.
- [ ] **P2.6 `[BE]` VERI\*FACTU AEAT client & outbox retry queue**
  - *Work:* Implement AEAT sandbox SOAP client + DB-backed outbox queue and simple retry worker loop (no Celery/Redis) so records persist locally and resend automatically when network returns.
  - *Acceptance:* Simulated AEAT/network outage queues the record, marks status pending, and delivers in order once connectivity resumes.
- [ ] **P2.7 `[BE]` Certificate / representation integration**
  - *Work:* Implement the chosen representation/certificate model from ADR-006 (*colaborador social* / *apoderamiento* vs per-restaurant `.p12`).
  - *Acceptance:* Sandbox submission authenticates cleanly for multiple isolated restaurant NIFs.
- [ ] **P2.8 `[API]` Compliance documentation & *declaración responsable***
  - *Work:* Draft the *declaración responsable* and maintain technical RRSIF specification notes in `docs/`.
  - *Acceptance:* Checklist in `docs/STATE.md` is 100% checked off before onboarding bars to VeriFactu mode.

---

## P3 — Explicitly Deferred (Post-MVP)

- Split bills, tips, discounts, and invitations (*invitaciones*).
- Offline order-taking in the browser (PWA + IndexedDB sync queue; potential paid tier).
- Direct ESC/POS thermal printer drivers.
- Multi-venue chains, `FACILITIES` table, customer accounts/loyalty, analytics dashboards.
- Native mobile rewrite (Capacitor WebView APK remains sufficient), TypeScript migration, frontend automated test suite.
