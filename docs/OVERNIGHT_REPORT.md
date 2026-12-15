# Overnight Base Repository Report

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
   Implemented all 10 FastAPI + Pydantic v2 + SQLAlchemy 2.0 modules (`access`, `users`, `restaurants`, `tables`, `menu`, `payments`, `orders`, `billing`, `customers`, `reservations`), `P0.2` token-derived user, `P0.3` active membership & privilege guards, `P0.4` exact `Decimal` money arithmetic/serialization, and exported 36 OpenAPI 3.1 paths to `frontend/contracts/openapi.json`.
4. **Phase 4 Commit** *(this commit)* — `test(backend): add comprehensive pytest suite, CI workflow, synced docs, and overnight report`  
   Added 11 `pytest` test modules (21 test functions), `.github/workflows/ci.yml` (SQLite + PostgreSQL 16), synced `docs/STATE.md` and `docs/ROADMAP.md`, and wrote `docs/OVERNIGHT_REPORT.md`.

---

## 2. Verification Suite Outputs (All Exit Code 0)

- **Linter (`uv --directory backend run ruff check .`):**
  `All checks passed!`
- **Formatter (`uv --directory backend run ruff format --check .`):**
  `80 files already formatted`
- **Static Type Checker (`uv --directory backend run mypy app tests scripts`):**
  `Success: no issues found in 78 source files`
- **Test Suite (`uv --directory backend run pytest -v --cov=app --cov-report=term-missing`):**
  `21 passed, 1 warning in 2.40s` (`0 failed`, `0 skipped`, `94%` statement coverage across `2063` statements)
- **OpenAPI Export & Drift Check (`uv --directory backend run python scripts/export_openapi.py` + `git diff --exit-code frontend/contracts/openapi.json`):**
  `Exported OpenAPI schema to /Users/chus/WinShare/Prueba/frontend/contracts/openapi.json` (zero diff, 36 paths)
- **Unified Gate (`make check`):**
  All 4 checks (`lint`, `format`, `typecheck`, `test`) exited `0`.

*(Note: Local `pytest` ran against isolated temporary SQLite databases because Docker/PostgreSQL daemon is not running locally on this machine; `.github/workflows/ci.yml` includes a dedicated `postgres:16-alpine` service container job running `pytest` against `TEST_DATABASE_URL`.)*

---

## 3. Adversarial Audit Summary

- **No speculative features:** Only the 10 proven V3 modules and confirmed `P0.2`/`P0.3`/`P0.4`/`P0.6` requirements were built. `P1.1`, `P1.3`–`P1.7`, `P2` (VeriFactu), `P3`, and React UI pages remain deferred.
- **Security & Secret Hygiene:** `.env` was never read, printed, or committed; all tests and `export_openapi.py` use `Settings(_env_file=None, ...)` and scrub `DATABASE_URL`, `BREVO_API_KEY`, `SMTP_HOST`, and `RENDER`. Passwords use stdlib `hashlib.scrypt` with `hmac.compare_digest`.
- **Financial Precision (`P0.4`):** `grep` across `backend/app/` confirmed zero `float()` conversions in financial or billing code (only `email_timeout` parsing in `config.py`/`email.py`).
- **Schema Integrity:** `test_schema_doc.py` and `test_migrations.py` (`compare_metadata`) verified zero drift across all 19 tables, 154 columns, 37 foreign keys, and 8 partial unique indexes.

---

## 4. `shortcut:` Debt Ledger

| Location | Shortcut | Revisit Trigger |
|---|---|---|
| `backend/app/core/config.py:82` | Deterministic `DEFAULT_LOCAL_DEV_SECRET` fallback when `SECRET_KEY` is unset outside production/Render. | Never needed in prod (`RuntimeError` enforced); revisit if dev environments require per-developer secrets. |
| `backend/app/core/email.py:105` | Synchronous stdlib `urllib.request` / `smtplib` email delivery inside request lifecycle. | Move to a background task queue when email volume or provider latency impacts API response times. |
| `backend/app/core/email.py:139` | Log email content to stdout when neither `BREVO_API_KEY` nor `SMTP_HOST` is configured. | Expected for local dev/tests; configure Brevo in `.env` / Render for live delivery. |
| `backend/app/users/router.py:71` | Password reset token delivered via email only, never returned in HTTP response. | Keep permanently for security; add rate-limiting on `/api/auth/forgot-password` before public launch. |
| `backend/tests/conftest.py:21` | Falls back to isolated temporary SQLite DB when `TEST_DATABASE_URL` is unset. | Start `make db-up` (`docker-compose.yml`) and set `TEST_DATABASE_URL` for local PostgreSQL concurrency runs. |

---

## 5. Top 3 Concrete Next Steps for Tomorrow Morning

1. **Review & Merge `dev-auth-v3` → `main`:** Push `dev-auth-v3`, confirm both `quality-and-sqlite` and `postgres-integration` jobs pass in GitHub Actions, and merge into `main`.
2. **Bootstrap React + `shadcn/ui` Frontend (`frontend/`):** Initialize the Vite + React + `shadcn/ui` + CSS app inside `frontend/` and generate typed API hooks/models from `frontend/contracts/openapi.json` (referencing `frontend/legacy/` for existing UX flows).
3. **Resolve Open Questions & Start `P1` Sprint:** Review `docs/OPEN_QUESTIONS.md` with Javi & Guillermo, then pick up `P1.7` (team invitations), `P1.1` (bar orders with `table_id = NULL`), and `P1.3` (IVA/IGIC tax breakdown).
