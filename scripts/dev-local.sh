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
  set +e
  uv --directory backend run python -c '
import socket, sys
from urllib.parse import urlparse
from app.core.config import Settings

u = urlparse(Settings().database_url)
if not u.scheme.startswith("postgresql") or not u.hostname:
    sys.exit(0)
port = u.port or 5432
if u.hostname in {"localhost", "127.0.0.1", "::1"}:
    try:
        with socket.create_connection((u.hostname, port), timeout=0.5):
            sys.exit(0)
    except OSError:
        sys.exit(1)
try:
    with socket.create_connection((u.hostname, port), timeout=1.5):
        sys.exit(0)
except socket.gaierror:
    sys.exit(2)
except OSError:
    sys.exit(3)
'
  PROBE_RC=$?
  set -e

  case "$PROBE_RC" in
    0)
      echo "==> Using configured database (PostgreSQL / DATABASE_URL)"
      ;;
    1)
      export DATABASE_URL="sqlite:///$ROOT_DIR/local.db"
      echo "==> Local PostgreSQL on localhost:5432 is not running — falling back to SQLite (local.db)."
      echo "    (Start Docker & run 'make db-up' anytime to use PostgreSQL.)"
      ;;
    2)
      export DATABASE_URL="sqlite:///$ROOT_DIR/local.db"
      echo "==> Configured PostgreSQL host cannot be resolved locally (e.g. Render Internal Database URL)."
      echo "    Falling back to local SQLite (local.db). For remote Render DB locally, use Render's External Database URL in .env."
      ;;
    *)
      export DATABASE_URL="sqlite:///$ROOT_DIR/local.db"
      echo "==> Configured PostgreSQL host is unreachable — falling back to local SQLite (local.db)."
      ;;
  esac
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
