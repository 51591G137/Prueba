# Architecture Alignment

**Date:** 2026-12-16  
**Branch:** `dev-auth-v3`  
**Status:** Active Source of Truth

---

## 1. Source-of-Truth Hierarchy

All architectural and implementation conflicts are resolved strictly in this order:

1. **Last Meeting Decisions (2026-12-11 + Confirmed Backend Decisions)** — Absolute priority. Overrides any conflicting statement in `docs/` or legacy code.
2. **Proven V3 Domain Logic & Schema** — Preserves the 19-table V3 relational model (`0001_esquema_inicial` → `0002_esquema_v3` → non-destructive `0003_security_and_p1_mvp`, `docs/schema.dbml`), soft-delete/anonymization invariants, item-level order status, and item-by-item split billing unless superseded by #1.
3. **Vision & Roadmap Docs (`docs/ROADMAP.md`, `docs/STATE.md`, `docs/DECISIONS.md`)** — Domain background and future roadmap, not a mandate to build deferred phases in the base setup.

---

## 2. Target Architecture Summary

The repository is structured as a decoupled monorepo with strict boundaries:

- **`backend/`** — Python 3.13 REST API built with **FastAPI + Pydantic v2 + SQLAlchemy 2.0 + Alembic + PostgreSQL** (`psycopg[binary]`), managed with `uv` (`backend/pyproject.toml` + `backend/uv.lock`), strict `ruff` formatting/linting, `mypy` static type checking, and `pytest`. Deployed on Render via `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
- **`frontend/`** — Isolated frontend workspace targeting **React + `shadcn/ui` + CSS**. Consumes the backend strictly through the generated OpenAPI 3.1 contract at `frontend/contracts/openapi.json`. The existing Vanilla JS prototype is preserved for reference in `frontend/legacy/`.
- **`docs/`** — Reconciled project documentation (`ARCHITECTURE_ALIGNMENT.md`, `OPEN_QUESTIONS.md`, `STATE.md`, `ROADMAP.md`, `DECISIONS.md`, `schema.dbml`, and archived decision logs in `docs/archive/`).
- **Local Development Parity** — `docker-compose.yml` provides local PostgreSQL 16 (`postgres:16-alpine`), while SQLAlchemy portable types (`JSON_PORTABLE`, dual `postgresql_where`/`sqlite_where` partial unique indexes, `PRAGMA foreign_keys=ON`) allow hermetic `pytest` runs against temporary SQLite when `TEST_DATABASE_URL` is unset and against PostgreSQL when `TEST_DATABASE_URL` is provided.

---

## 3. Conflict Matrix (`docs/` & Legacy Code vs. Last Meeting Decisions)

| Area | Legacy / `docs/` Statement (with File Paths) | Superseding Decision (Meeting + Confirmed Stack) |
|---|---|---|
| **Backend Framework** | Flask 3.1 app factory (`docs/STATE.md`, `README.md`, `app.py`, `requirements.txt`, `backend/__init__.py`; open question in `docs/MEETING-2026-12-11-DECISIONS.md`). | **FastAPI + Pydantic v2 + Uvicorn** managed with `uv` (`backend/pyproject.toml`). |
| **API Contract Mechanism** | Rejected OpenAPI tooling in favor of Markdown-only table (`docs/DECISIONS.md` ADR-003, `docs/MEETING-2026-12-11.md`). | Native FastAPI OpenAPI 3.1 schema exported deterministically to `frontend/contracts/openapi.json`, paired with `docs/STATE.md`. |
| **Local Database** | SQLite for local development (`docs/DECISIONS.md` ADR-005, `docs/STATE.md`, `README.md`, `docs/ROADMAP.md` P1.8, `docs/schema.dbml`). | **PostgreSQL** in local dev (`docker-compose.yml` + `.env.example`) for production parity. Portable SQLAlchemy types retained for fast hermetic unit tests. |
| **Frontend Stack & Coupling** | Flask-served Vanilla JS SPAs in `static/` (`docs/STATE.md`, `README.md`, `backend/pages.py`, `docs/MEETING-2026-12-11.md`). | Decoupled `frontend/` targeting **React + `shadcn/ui` + CSS** with CORS enabled on the API; `static/` moved to `frontend/legacy/` as reference. |
| **Acting User Attribution (`P0.2`)** | Client-supplied `user_id` in JSON body (`docs/STATE.md`, `README.md`, `backend/docs/decisions/2026-11-18-auth-security-smtp-walkthrough.md`, `backend/users/service.py`, `backend/orders/service.py`, `backend/billing/service.py`, `static/js/restaurant/*.js`). | Derive acting user strictly from Bearer token / HttpOnly session cookie (`get_current_user`). Ignore any `user_id` in request bodies; enforce `user_id == current_user.id` (`403` on mismatch) on user-scoped endpoints. |
| **Multi-Tenancy & Privileges (`P0.3`)** | `roles`, `privileges`, `users_restaurants_roles` tables seeded but unenforced (`docs/STATE.md`, `README.md`, `backend/access/service.py`). | Enforce active restaurant membership (`ended_at IS NULL`) and role privileges on all staff endpoints (`403` on cross-tenant access or missing privilege). |
| **Money Arithmetic & JSON (`P0.4`)** | `Numeric(10, 2, asdecimal=False)` and `float()` serialization (`docs/STATE.md`, `backend/*/models.py`, `backend/core/validation.py`). | `Numeric(10, 2, asdecimal=True)` (`Decimal`), pure `Decimal` arithmetic, and canonical 2-decimal string serialization in JSON (e.g., `"12.50"`). |
| **Python Tooling & CI (`P0.6`)** | `pip` + `requirements.txt` + manual script tests (`requirements.txt`, `README.md`, `docs/STATE.md`, `tests/test_*.py`). | `uv` + `pyproject.toml` + `ruff` + `mypy` + `pytest` + `.github/workflows/ci.yml` (SQLite + PostgreSQL CI). |
| **Render Entrypoint** | `gunicorn app:app` at repo root (`README.md`, `app.py`). | `uvicorn app.main:app --host 0.0.0.0 --port $PORT` executed from `backend/`. |

---

## 4. Scoped MVP Boundary vs. Deferred Vision

| Scope | Included in Base Repository (Tonight) | Explicitly Deferred |
|---|---|---|
| **Infrastructure** | `backend/` (`uv`, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2), `frontend/` boundary + `openapi.json`, `docker-compose.yml`, `Makefile`, `.env.example`, GitHub Actions CI. | React + `shadcn/ui` UI implementation, Capacitor APK URL updates. |
| **Auth & RBAC** | Email + password auth, Bearer token + HttpOnly cookie session, `token_version` + `password_fingerprint` revocation (`logout-all`, single-use reset), `current_password` guard, `P0.2` token-derived `current_user`, `P0.3` membership & role privilege enforcement, `P1.7` roles/members/invitations (`token_hash`), `X-Manage-Token` + `/api/customers/me` diner security, rate limiting, CSRF cookie guard, 1 MiB body limit, security headers. | OAuth/Google login, multi-worker Redis rate-limit store. |
| **Core Restaurant V3 + P1 Modules** | All 10 V3 modules plus P1 backend features (`53` OpenAPI paths): categories & facilities CRUD, `P1.1` bar orders/bills (`table_id = NULL`), `P1.3` `Decimal` `tax_rate` & `tax_breakdown`, `P1.4` kitchen/bar KDS queue, `P1.5` structured printable receipt, `P1.6` reservation `duration_minutes`/`guests`/capacity/overlap enforcement. | React + `shadcn/ui` UI screens for P1 flows. |
| **Compliance & Post-MVP** | `P0.4` exact `Decimal` money arithmetic & serialization, non-destructive `0003` schema parity (`19` tables, `160` columns). | `P2` VeriFactu (`fiscal_records`, `SHA-256` chain, AEAT outbox, certificates), `P3` (tips, discounts, courtesy items, offline PWA/IndexedDB, ESC/POS printers). |
