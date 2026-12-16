#!/usr/bin/env bash
set -euo pipefail

export PATH="$HOME/.local/bin:/opt/homebrew/bin:$PATH"

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "==> Syncing backend Python environment (uv)..."
uv --directory backend sync

echo "==> Exporting OpenAPI contract..."
uv --directory backend run python scripts/export_openapi.py

echo "==> Installing frontend dependencies & managed Node 22 (pnpm)..."
pnpm --dir frontend install

echo "==> Generating TypeScript types from OpenAPI..."
pnpm --dir frontend run generate:types

echo "==> Building frontend production bundle..."
pnpm --dir frontend run build

echo "Setup complete! Run './scripts/dev-local.sh --sqlite' (no Docker) or 'make db-up && ./scripts/dev-local.sh' (PostgreSQL)."
