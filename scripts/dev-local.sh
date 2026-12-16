#!/usr/bin/env bash
set -euo pipefail

export PATH="$HOME/.local/bin:/opt/homebrew/bin:$PATH"

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

USE_SQLITE=0
for arg in "$@"; do
  case "$arg" in
    --sqlite)
      USE_SQLITE=1
      ;;
    *)
      echo "Unknown option: $arg" >&2
      echo "Usage: $0 [--sqlite]" >&2
      exit 2
      ;;
  esac
done

if [[ "$USE_SQLITE" -eq 1 ]]; then
  export DATABASE_URL="sqlite:///$ROOT_DIR/local.db"
  echo "==> Using local SQLite database: $DATABASE_URL"
else
  echo "==> Using PostgreSQL (if Postgres is not running on :5432, run 'make db-up' or use '$0 --sqlite')"
fi

BACKEND_PID=""
FRONTEND_PID=""

cleanup() {
  echo ""
  echo "==> Stopping local servers..."
  [[ -n "$BACKEND_PID" ]] && kill "$BACKEND_PID" 2>/dev/null || true
  [[ -n "$FRONTEND_PID" ]] && kill "$FRONTEND_PID" 2>/dev/null || true
}

trap cleanup INT TERM EXIT

echo "==> Starting FastAPI backend on http://localhost:8000 ..."
uv --directory backend run uvicorn app.main:app --reload --port 8000 &
BACKEND_PID=$!

echo "==> Starting React + Vite frontend on http://localhost:5173 ..."
pnpm --dir frontend run dev &
FRONTEND_PID=$!

wait "$BACKEND_PID" "$FRONTEND_PID"
