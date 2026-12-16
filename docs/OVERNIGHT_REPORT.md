# Overnight Base Repository, Security Hardening & P1 MVP Report

**Date:** 2026-12-16  
**Branch:** `dev-auth-v3` *(existing repository branch; corresponds to `dev_auth-v3` in prompt)*  
**Base:** `e54abe5` (`origin/dev-auth-v3`)

---

## 1. Atomic Commits Made

1. **`59c4625`** — `docs: reconcile architecture alignment, conflict matrix, and ADR-010`  
   Created `docs/ARCHITECTURE_ALIGNMENT.md` and `docs/OPEN_QUESTIONS.md`; prepended `ADR-010` to `docs/DECISIONS.md`.
2. **`1fc3634`** — `chore: restructure repository into decoupled backend and frontend boundaries`  
   Isolated `backend/` (`uv`, `pyproject.toml`, `alembic.ini`, `migrations/`), `frontend/` (`legacy/`, `contracts/`, `README.md`), `docs/archive/`, `.env.example`, `docker-compose.yml`, `Makefile`, `.gitignore`, `AGENTS.md`, and `README.md`.
3. **`2671938`** — `feat(backend): implement FastAPI v3 modules, RBAC, Decimal money, and OpenAPI contract`  
   Implemented all 10 FastAPI + Pydantic v2 + SQLAlchemy 2.0 modules (`access`, `users`, `restaurants`, `tables`, `menu`, `payments`, `orders`, `billing`, `customers`, `reservations`), `P0.2` token-derived user, `P0.3` active membership & privilege guards, `P0.4` exact `Decimal` money arithmetic/serialization, and exported initial OpenAPI 3.1 contract to `frontend/contracts/openapi.json`.
4. **`15d71f8`** — `test(backend): add comprehensive pytest suite, CI workflow, synced docs, and overnight report`  
   Added initial 11 `pytest` modules (21 tests), `.github/workflows/ci.yml` (SQLite + PostgreSQL 16), synced `docs/STATE.md` and `docs/ROADMAP.md`, and wrote `docs/OVERNIGHT_REPORT.md`.
5. **`cf6d6f2`** — `feat(security): harden tokens, rate limiting, CSRF, headers, and diner access`  
   Added non-destructive migration `0003_security_and_p1_mvp`, `token_version` + 16-char SHA-256 `password_fingerprint`, `POST /api/auth/logout-all`, `current_password` guard on credential edits, `DUMMY_PASSWORD_HASH` constant-time login failure, `PUBLIC_APP_URL` against Host-header poisoning, bounded `RateLimiter` (`429` + `Retry-After`), cookie CSRF `Origin`/`Sec-Fetch-Site` check, 1 MiB body limit (`413`), security headers (`HSTS` + disabled `/docs` in prod), NUL/control-char & `http(s)://` URL validation, diner capability tokens (`X-Manage-Token` / `/api/customers/me`), tenant co-worker scoping on `GET /api/users`, structured `app.security` audit logs, Ruff Bandit `S` + Bugbear `B` rules, and hardened `docker-compose.yml` + GitHub Actions workflows.
6. **`eb84b66`** — `feat(mvp): add team invitations, bar orders, IVA breakdown, kitchen queue, categories, facilities, and reservation overlaps`  
   Implemented `P1.7` (`/my-access`, `/roles`, `/members`, `/invitations`, `/api/invitations/accept` with `SHA-256` `token_hash` & non-escalation), menu categories CRUD, facilities/zones CRUD, `P1.1` bar orders & bills (`table_id = NULL`), `P1.3` `Decimal` `tax_rate` & `tax_breakdown`, `P1.4` kitchen/bar KDS queue (`/kitchen/items?station=cocina|barra|todos`), `P1.5` structured printable receipt (`/api/bills/{id}/receipt`), `P1.6` reservation `duration_minutes`, `guests` capacity check & interval overlap prevention (`409`), and exported all `53` OpenAPI paths to `frontend/contracts/openapi.json`.
7. **`07739aa`** — `test(backend): add security hardening and P1 MVP integration test suites`  
   Added `backend/tests/test_security_hardening.py` (7 tests) and `backend/tests/test_p1_mvp_features.py` (3 tests), locked bar orders during concurrent updates in `_lock_table_of`, unified `_validate_password` (rejecting control chars & whitespace-only passwords without stripping passphrases), added rate limits on team invitation creation & acceptance, and fixed duplicate column definition in `Reservation`.
8. **Phase 8 Commit** *(this commit)* — `docs: sync security hardening, P1 MVP endpoints, ADR-011, and overnight report`  
   Synced `docs/DECISIONS.md` (`ADR-011`), `docs/STATE.md`, `docs/ROADMAP.md`, `frontend/README.md`, `docs/ARCHITECTURE_ALIGNMENT.md`, `docs/OPEN_QUESTIONS.md`, and `docs/OVERNIGHT_REPORT.md`.

---

## 2. Verification Suite Outputs (All Exit Code 0)

- **Linter (`uv --directory backend run ruff check .` — includes Bandit `S` & Bugbear `B`):**
  `All checks passed!`
- **Formatter (`uv --directory backend run ruff format --check .`):**
  `85 files already formatted`
- **Static Type Checker (`uv --directory backend run mypy app tests scripts`):**
  `Success: no issues found in 83 source files`
- **Test Suite (`uv --directory backend run pytest -v --cov=app --cov-report=term-missing`):**
  `31 passed, 1 warning in 4.85s` (`0 failed`, `0 skipped`, `90%` statement coverage across `2996` statements)
- **OpenAPI Export & Drift Check (`uv --directory backend run python scripts/export_openapi.py` + `git diff --exit-code frontend/contracts/openapi.json`):**
  `Exported OpenAPI schema to /Users/chus/WinShare/Prueba/frontend/contracts/openapi.json` (zero diff, `53` paths)
- **Unified Gate (`make check`):**
  All 4 checks (`lint`, `format`, `typecheck`, `test`) exited `0`.

*(Note: Local `pytest` ran against isolated temporary SQLite databases because Docker/PostgreSQL daemon is not running locally on this machine; `.github/workflows/ci.yml` includes a dedicated `postgres:16-alpine` service container job running `pytest` against `TEST_DATABASE_URL`.)*

---

## 3. Security Hardening & P1 MVP Summary

- **Closed Auth & Session Holes:** Instant revocation via `users.token_version` (`POST /api/auth/logout-all`, password change/reset), single-use password reset tokens bound to `password_fingerprint`, `current_password` required for email/password edits, constant-time login failure (`DUMMY_PASSWORD_HASH`), `PUBLIC_APP_URL` preventing Host-header poisoning, and production enforcement of non-placeholder `SECRET_KEY` (>= 32 chars).
- **Closed Tenant & Diner IDOR Holes:** `GET /api/users` and `GET /api/users/{id}` restricted to active co-workers; diner routes `/api/customers/*` and `/api/reservations/*` locked down with signed `manage_token` (`X-Manage-Token` / `?manage_token=`) and `/api/customers/me`.
- **Edge & Input Hardening:** Bounded in-memory `RateLimiter` (`429` + `Retry-After`) ignoring spoofed `X-Forwarded-For` by default, cookie CSRF `Origin`/`Sec-Fetch-Site` check, 1 MiB streaming/header body limit (`413`), security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Cache-Control: no-store` on `/api/auth/*`, `HSTS` + disabled `/docs`/`/openapi.json` in prod), NUL/control-char rejection, and `http(s)://` URL validation.
- **P1 Operational MVP Backend Delivered:** Categories, facilities/zones, `P1.1` bar orders/bills (`table_id = NULL`), `P1.3` `Decimal(5,2)` `tax_rate` & `tax_breakdown`, `P1.4` kitchen/bar KDS queue, `P1.5` printable receipt API, `P1.6` reservation `duration_minutes`/`guests`/capacity/overlap check (`409`), and `P1.7` team roles/members/invitations (`53` OpenAPI paths total).

---

## 4. `shortcut:` Debt Ledger

| Location | Shortcut | Revisit Trigger |
|---|---|---|
| `backend/app/core/config.py:112` | Deterministic `DEFAULT_LOCAL_DEV_SECRET` fallback when `SECRET_KEY` is unset outside production/Render. | Never used in prod (`RuntimeError` enforced); revisit if local dev requires per-developer secrets. |
| `backend/app/core/ratelimit.py:20` | In-memory per-process `RateLimiter` store (`max_keys=10_000`). | Move to Redis if deploying multiple Uvicorn/Gunicorn workers simultaneously. |
| `backend/app/core/email.py:107` | Synchronous stdlib `urllib.request` / `smtplib` email delivery inside request lifecycle. | Move to a background task queue when email volume or provider latency impacts API response times. |
| `backend/app/core/email.py:141` | Log email content to stdout when neither `BREVO_API_KEY` nor `SMTP_HOST` is configured. | Expected for local dev/tests; configure Brevo in `.env` / Render for live delivery. |
| `backend/app/users/router.py:96` | Password reset token delivered via email only, never returned in HTTP response. | Keep permanently for security. |

---

## 5. Top 3 Concrete Next Steps for Tomorrow Morning

1. **Review & Merge `dev-auth-v3` → `main`:** Push `dev-auth-v3`, confirm both `quality-and-sqlite` and `postgres-integration` jobs pass in GitHub Actions, and merge into `main`.
2. **Build React + `shadcn/ui` Frontend from Zero (`frontend/`):** Initialize the Vite + React + `shadcn/ui` + CSS app inside `frontend/`, generate typed client/hooks from `frontend/contracts/openapi.json` (`53` endpoints), and follow `frontend/README.md` for `Bearer` auth, `my-access` permission gating, `X-Manage-Token` diner flows, and P1 views (bar, KDS kitchen, printable receipt, team invitations).
3. **Prepare `P2` VeriFactu & Production Hosting:** Resolve the VeriFactu certificate custody model (`ADR-006` in `docs/OPEN_QUESTIONS.md`) and provision persistent PostgreSQL + `PUBLIC_APP_URL` + `BREVO_API_KEY` + strong `SECRET_KEY` on Render (`P1.8`).
