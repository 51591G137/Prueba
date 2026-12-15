# Workspace Agent Guidelines

## Language Policy
- Keep all source code, tests, identifiers, git commits, and code comments in **English** (preserve existing Spanish user-facing UI strings and API error messages where the product is Spanish-facing).
- Keep `docs/STATE.md`, `docs/ROADMAP.md`, and `docs/DECISIONS.md` in **Spanish** so the whole team can read them easily.

## Mandatory Documentation Sync
Before finishing any task that makes a representative change, update the matching doc in the same commit/PR:
- **`docs/STATE.md`** — whenever an HTTP route, request/response payload, auth rule, stack dependency, or test suite changes.
- **`docs/ROADMAP.md`** — whenever a milestone is completed, split, or reprioritized.
- **`docs/DECISIONS.md`** — whenever a product, schema, or architecture decision is made (prepend a concise ADR: Fecha, Estado, Contexto, Opciones, Decisión, Consecuencias).
- **`docs/schema.dbml`** — whenever a SQLAlchemy model changes; verify alignment with `uv --directory backend run pytest tests/test_schema_doc.py`.

## Working Rules
- Read `docs/STATE.md`, `docs/DECISIONS.md`, and `docs/ARCHITECTURE_ALIGNMENT.md` before proposing structural or cross-cutting changes.
- Never read, print, or commit `.env` files, credentials, or private keys.
- Prefer the simplest solution that works (stdlib / native features before new dependencies).
