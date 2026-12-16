# Mi Restaurante (`unavidamejor`)

Restaurant management platform with a decoupled FastAPI + PostgreSQL backend and a React + `shadcn/ui` frontend consuming an OpenAPI 3.1 contract.

## Repository Structure

```
backend/                 FastAPI + Pydantic v2 + SQLAlchemy 2.0 + Alembic (managed with uv)
  app/                   Application modules, core utilities, ORM models, and routers
  migrations/            Alembic migrations (0001 -> 0004)
  scripts/               OpenAPI schema exporter
  tests/                 pytest unit, integration, migration, and schema-doc tests
frontend/                Isolated React + TypeScript + shadcn/ui + CSS staff (/app) and diner (/cliente) apps (managed with pnpm)
  contracts/             Generated openapi.json contract from backend
  legacy/                Original Vanilla JS prototype preserved for reference
docs/                    Reconciled architecture, decisions (ADR), roadmap, and DBML schema
scripts/                 Local setup and full-stack dev runner scripts
docker-compose.yml       Local PostgreSQL 16 service for production parity
Makefile                 Developer workflow shortcuts
```

## Quick Start

1. Build both backend (`uv`) and frontend (`pnpm` + pinned Node 22):
   ```bash
   ./scripts/setup-local.sh
   ```
2. Run both backend (`:8000`) and frontend (`:5173`) locally:
   - **Quickest (SQLite, no Docker required):**
     ```bash
     ./scripts/dev-local.sh --sqlite
     ```
   - **Production parity (PostgreSQL 16 via Docker):**
     ```bash
     cp .env.example .env
     make db-up
     ./scripts/dev-local.sh
     ```
## Quality Gates

```bash
make check-all
```

## Deploy on Render

Configure the Backend and Frontend as two separate services in Render:

- **Backend (Web Service):** `Root Directory: backend` · Build: `uv sync --frozen --no-dev` · Start: `uv run uvicorn app.main:app --host 0.0.0.0 --port $PORT` · Health Check: `/health`. Set `ENVIRONMENT=production`, `DATABASE_URL`, `SECRET_KEY`, `PUBLIC_APP_URL`, and `CORS_ORIGINS`.
  > **Note on Fresh DB Reset:** If the Render PostgreSQL database previously booted `main`'s divergent `0003` migration, reset the schema once (`DROP SCHEMA public CASCADE; CREATE SCHEMA public;` or recreate the Render DB) so `AUTO_MIGRATE=1` applies `0001 -> 0002 -> 0003 -> 0004` cleanly.
- **Frontend (Static Site):** `Root Directory: frontend` · Build: `pnpm install --frozen-lockfile && pnpm build` · Publish: `dist` · Rewrite: `/*` → `/index.html` (serves both `/app` and `/cliente`). Set `NODE_VERSION=22.24.0` and `VITE_API_BASE_URL`.

## Documentation

- [`docs/ARCHITECTURE_ALIGNMENT.md`](docs/ARCHITECTURE_ALIGNMENT.md) — Target architecture, conflict matrix, and MVP boundaries
- [`docs/STATE.md`](docs/STATE.md) — Current system state & API contract
- [`docs/ROADMAP.md`](docs/ROADMAP.md) — Roadmap (`P0`–`P3`)
- [`docs/DECISIONS.md`](docs/DECISIONS.md) — Architecture Decision Records (`ADR-001`–`ADR-012`)
- [`docs/OPEN_QUESTIONS.md`](docs/OPEN_QUESTIONS.md) — Unresolved product/domain questions
- [`docs/schema.dbml`](docs/schema.dbml) — Canonical V3 database schema
