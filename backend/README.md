# Backend (`unavidamejor-backend`)

FastAPI + Pydantic v2 + SQLAlchemy 2.0 + Alembic + PostgreSQL, managed with `uv`.

## Local Commands

```bash
uv sync
uv run uvicorn app.main:app --reload --port 8000
uv run ruff check .
uv run ruff format --check .
uv run mypy app tests
uv run pytest
uv run python scripts/export_openapi.py
```

## Render Deployment

- **Root Directory:** `backend`
- **Build Command:** `uv sync --frozen --no-dev`
- **Start Command:** `uv run uvicorn app.main:app --host 0.0.0.0 --port $PORT`
