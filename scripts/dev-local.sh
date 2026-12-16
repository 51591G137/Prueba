#!/usr/bin/env bash
set -euo pipefail

export PATH="$HOME/.local/bin:/opt/homebrew/bin:$PATH"

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

MODE="auto"
for arg in "$@"; do
  case "$arg" in
    --sqlite)
      MODE="sqlite"
      ;;
    --postgres)
      MODE="postgres"
      ;;
    *)
      echo "Unknown option: $arg" >&2
      echo "Usage: $0 [--sqlite | --postgres]" >&2
      exit 2
      ;;
  esac
done

if [[ "$MODE" == "sqlite" ]]; then
  export DATABASE_URL="sqlite:///$ROOT_DIR/local.db"
  echo "==> Using local SQLite database: $DATABASE_URL"
elif [[ "$MODE" == "postgres" ]]; then
  echo "==> Using PostgreSQL (requires PostgreSQL reachable on DATABASE_URL)"
else
  if ! uv --directory backend run python -c '
import socket, sys
from urllib.parse import urlparse
from app.core.config import Settings

u = urlparse(Settings().database_url)
if u.scheme.startswith("postgresql") and u.hostname in {"localhost", "127.0.0.1", "::1"}:
    s = socket.socket()
    s.settimeout(0.3)
    ok = s.connect_ex((u.hostname, u.port or 5432)) == 0
    s.close()
    sys.exit(0 if ok else 1)
sys.exit(0)
'; then
    export DATABASE_URL="sqlite:///$ROOT_DIR/local.db"
    echo "==> Local PostgreSQL on localhost:5432 is not running — falling back to SQLite (local.db)."
    echo "    (Start Docker & run 'make db-up' anytime to use PostgreSQL.)"
  else
    echo "==> Using configured database (PostgreSQL / DATABASE_URL)"
  fi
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
