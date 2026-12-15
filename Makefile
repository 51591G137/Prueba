UV := uv --directory backend

.PHONY: install dev lint format typecheck test openapi db-up db-down check

install:
	$(UV) sync

dev:
	$(UV) run uvicorn app.main:app --reload --port 8000

lint:
	$(UV) run ruff check .

format:
	$(UV) run ruff format --check .

typecheck:
	$(UV) run mypy app tests scripts

test:
	$(UV) run pytest

openapi:
	$(UV) run python scripts/export_openapi.py

db-up:
	docker compose up -d postgres

db-down:
	docker compose down

check: lint format typecheck test
