UV := uv --directory backend
PNPM := pnpm --dir frontend

.PHONY: install dev lint format typecheck test openapi db-up db-down check \
	fe-install fe-types fe-typecheck fe-dev fe-build fe-check setup dev-all dev-sqlite check-all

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

fe-install:
	$(PNPM) install

fe-types:
	$(PNPM) run generate:types

fe-typecheck:
	$(PNPM) run typecheck

fe-dev:
	$(PNPM) run dev

fe-build:
	$(PNPM) run build

fe-check: fe-typecheck fe-build

setup:
	./scripts/setup-local.sh

dev-all:
	./scripts/dev-local.sh

dev-sqlite:
	./scripts/dev-local.sh --sqlite

check-all: check fe-check
