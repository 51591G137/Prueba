# Architecture Decision Records

Reverse-chronological log of key architecture and product decisions. Keep entries short: Context · Options · Decision · Consequences.

---

## ADR-007: Email as Unique Login Identifier (username as Display Name)

- **Date:** 2026-12-02
- **Status:** Accepted
- **Context:** Currently `authenticate_user` logs in by `username` (uniqueness enforced in Python, not DB) while `email` is nullable and unique. Staff shouldn't have to invent or remember unique usernames (two people named "Carlos" shouldn't collide), and `email` is already required for password reset.
- **Options:**
  1. Keep `username` as the unique login ID.
  2. Make `email` (normalized lowercase, `NOT NULL`, `UNIQUE`) the sole login identifier and demote `username` to a non-unique display name (used only for UI greetings, emails, and order/bill attribution).
- **Decision:** Use **`email`** as the unique login identifier; **`username`** is a non-unique display name (never asked at login). Keep the existing `username` column name to avoid unnecessary schema/code churn.
- **Consequences:**
  - `+` Cleaner login UX, no display-name collisions, and every account can use password recovery.
  - `-` Requires a small migration to enforce `email NOT NULL` (backfilling/cleaning any legacy `NULL` rows) and updating `POST /api/auth/login` + `static/js/restaurant/users.js` from `username` to `email`.

---

## ADR-006: VeriFactu Mode & Certificate Custody Strategy

- **Date:** 2026-12-02
- **Status:** Partially Accepted (`VERI*FACTU` mode + outbox accepted; certificate custody **Proposed**)
- **Context:** Under Spain's RRSIF regulations, the platform must either submit records in real time (`VERI*FACTU`) or sign and store them locally (`non-VERI*FACTU` with XAdES signatures and local event logs). Small bars also find uploading and rotating `.p12` certificates difficult.
- **Options:**
  1. `VERI*FACTU` mode (real-time AEAT submission + DB retry outbox) vs `non-VERI*FACTU` (local XAdES signing + mandatory event log).
  2. Certificate custody: platform acts as *colaborador social* / *apoderado* using its own certificate with each bar's electronic authorization (*apoderamiento* at AEAT) vs requiring every bar to upload and store its own `.p12` private key on our servers.
- **Decision:**
  - **Accepted:** Use **`VERI*FACTU` mode** with a DB-backed outbox retry queue for network outages (avoids XAdES signing complexity and reduces local audit burdens).
  - **Proposed (confirm legally before P2):** Prefer **`colaborador social` / `apoderamiento`** over storing each bar's `.p12` private key so bars adopt without sharing sensitive certificates.
- **Consequences:**
  - `+` Simpler backend implementation (no XAdES XML signing); resilient to temporary Wi-Fi drops via outbox queue.
  - `-` Requires formal *colaborador social* / legal review and AEAT *apoderamiento* onboarding flow before P2 launch.

---

## ADR-005: Database Engine Strategy (SQLite Dev, PostgreSQL Prod)

- **Date:** 2026-12-02
- **Status:** Accepted
- **Context:** The backend team prefers inspecting local data in SQLite during MVP development, while production requires persistence across Render restarts at €0 cost and P2 VeriFactu requires strict concurrency control.
- **Options:**
  1. Require Docker + PostgreSQL for all local development.
  2. Keep SQLite for local development (P0/P1), run PostgreSQL in production (non-expiring free tier), and add a PostgreSQL job in CI for P2 fiscal-chain tests.
- **Decision:** Keep **SQLite for local development** and use **PostgreSQL in production** (non-expiring free tier via `DATABASE_URL`) and in CI once P2 starts.
- **Consequences:**
  - `+` Zero local setup friction; easy DB inspection inside the IDE.
  - `-` `SELECT ... FOR UPDATE` and Postgres immutability triggers (`BEFORE UPDATE/DELETE`) in P2 cannot be fully verified on SQLite and must be tested in CI against Postgres.

---

## ADR-004: Counter / Bar Sales & Ticket Emission Timing

- **Date:** 2026-12-02
- **Status:** Accepted
- **Context:** Restaurants/bars need both table service and counter/bar sales without tables. Currently `bills` can be issued ("pedir la cuenta") and voided/deleted before payment, which conflicts with append-only fiscal rules.
- **Options:**
  1. Require every order/bill to belong to a dummy "Barra" table and emit fiscal records on bill creation.
  2. Allow `table_id = NULL` on orders/bills for counter/bar sales, keep `bills` as a mutable pre-bill ("la cuenta"), and emit immutable fiscal records **at payment** (`pay_bill`).
- **Decision:** Support **counter/bar sales (`table_id = NULL`)** alongside tables, and emit fiscal records **at payment**.
- **Consequences:**
  - `+` Existing `issue_bill` / `void_bill` pre-bill UX stays intact without breaking frontend flows; bar sales work naturally without fake tables.
  - `-` `pending_bill(table_id)` and counter-bill queries must allow multiple concurrent unpaid counter bills (`table_id IS NULL`) per restaurant.

---

## ADR-003: API Contract & Lightweight Planning Docs

- **Date:** 2026-12-02
- **Status:** Accepted
- **Context:** A 3-person team (Python BE, JS FE, DB/Logic) needs a single source of truth for endpoints and decisions without heavy OpenAPI codegen or multi-folder process overhead.
- **Options:**
  1. Generate OpenAPI specs + separate `docs/adr/` directory with one file per decision.
  2. Keep 3 markdown files (`docs/STATE.md`, `docs/ROADMAP.md`, `docs/DECISIONS.md`) and update the API table in `docs/STATE.md` alongside code changes.
- **Decision:** Use the 3-file `docs/` structure with a hand-maintained API table in `docs/STATE.md` and keep vanilla JS until the frontend owner chooses otherwise.
- **Consequences:**
  - `+` Zero build/tooling overhead; easy for any teammate or AI session to read in one pass.
  - `-` Requires discipline to update `docs/STATE.md` in the same PR as route/payload changes.

---

## ADR-002: MVP Scope Boundaries & Priority Order

- **Date:** 2026-12-02
- **Status:** Accepted
- **Context:** VeriFactu enforcement for restaurant companies has shifted to 2028. Core operational features and security foundations are more urgent than early VeriFactu implementation.
- **Options:**
  1. Build VeriFactu compliance and offline POS/thermal drivers before finishing core restaurant features.
  2. Ship P0 security fixes and P1 core restaurant MVP first (browser print/PDF/on-screen QR, online-only), deferring VeriFactu to P2 and advanced POS features to P3.
- **Decision:** Prioritize **P0 → P1 → P2 (VeriFactu)**. Defer split bills, tips, discounts, invitations, ESC/POS printer drivers, and offline order-taking (PWA/IndexedDB) to **P3**.
- **Consequences:**
  - `+` Fastest path to a usable, zero-cost MVP for pilot bars.
  - `-` Restaurants require active internet during service in MVP; offline order-taking remains a future upgrade.

---

## ADR-001: Auth Security Hardening & Gmail SMTP

- **Date:** 2026-11-18
- **Status:** Accepted
- **Context:** Initial audit found a hardcoded fallback `SECRET_KEY`, reset tokens leaked in HTTP responses, zero routes protected by `login_required`, legacy passwordless login backdoor, and unhardened session cookies.
- **Options:**
  1. Full RBAC + external transactional email service (SendGrid/Resend).
  2. Enforce `SECRET_KEY` on Render, harden cookies, stop leaking reset tokens, apply `login_required` to staff/protected routes, and send password resets via stdlib `smtplib` (Gmail App Password).
- **Decision:** Minimal security hardening + stdlib `smtplib` Gmail integration. Full details archived in [`backend/docs/decisions/2026-11-18-auth-security-smtp.md`](../backend/docs/decisions/2026-11-18-auth-security-smtp.md) and [`backend/docs/decisions/2026-11-18-auth-security-smtp-walkthrough.md`](../backend/docs/decisions/2026-11-18-auth-security-smtp-walkthrough.md).
- **Consequences:**
  - `+` Closed critical auth leaks with minimal diff and zero new dependencies.
  - `-` Left multi-tenant restaurant ownership checks (`restaurant_access`) and PII route scoping for P0.
