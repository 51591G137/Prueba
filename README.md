# Mi Restaurante (`unavidamejor`)

Restaurant management platform with a decoupled FastAPI + PostgreSQL backend and a React + `shadcn/ui` frontend consuming an OpenAPI 3.1 contract.

## Repository Structure

```
backend/                 FastAPI + Pydantic v2 + SQLAlchemy 2.0 + Alembic (managed with uv)
  app/                   Application modules, core utilities, ORM models, and routers
  migrations/            Alembic migrations (0001 -> 0002 V3 schema)
  scripts/               OpenAPI schema exporter
  tests/                 pytest unit, integration, migration, and schema-doc tests
frontend/                Isolated frontend workspace (React + shadcn/ui + CSS)
  contracts/             Generated openapi.json contract from backend
  legacy/                Original Vanilla JS prototype preserved for reference
docs/                    Reconciled architecture, decisions (ADR), roadmap, and DBML schema
docker-compose.yml       Local PostgreSQL 16 service for production parity
Makefile                 Developer workflow shortcuts
```

## Quick Start

1. Start local PostgreSQL and copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   make db-up
   ```
2. Install backend dependencies and run the API:
   ```bash
   make install
   make dev
   ```
3. Run quality gates:
   ```bash
   make check
   ```

## Documentation

- [`docs/ARCHITECTURE_ALIGNMENT.md`](docs/ARCHITECTURE_ALIGNMENT.md) — Target architecture, conflict matrix, and MVP boundaries
- [`docs/STATE.md`](docs/STATE.md) — Current system state & API contract
- [`docs/ROADMAP.md`](docs/ROADMAP.md) — Roadmap (`P0`–`P3`)
- [`docs/DECISIONS.md`](docs/DECISIONS.md) — Architecture Decision Records (`ADR-001`–`ADR-010`)
- [`docs/OPEN_QUESTIONS.md`](docs/OPEN_QUESTIONS.md) — Unresolved product/domain questions
- [`docs/schema.dbml`](docs/schema.dbml) — Canonical V3 database schema
