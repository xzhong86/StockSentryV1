#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"
BACKEND_HOST="${BACKEND_HOST:-127.0.0.1}"
BACKEND_PORT="${BACKEND_PORT:-8000}"
FRONTEND_HOST="${FRONTEND_HOST:-127.0.0.1}"
FRONTEND_PORT="${FRONTEND_PORT:-5173}"

log() {
  printf '[StockSentry] %s\n' "$1"
}

ensure_backend() {
  if [ ! -d "$BACKEND_DIR/.venv" ]; then
    log "Creating backend virtual environment..."
    python3 -m venv "$BACKEND_DIR/.venv"
  fi

  if [ ! -x "$BACKEND_DIR/.venv/bin/uvicorn" ]; then
    log "Installing backend dependencies..."
    "$BACKEND_DIR/.venv/bin/pip" install -e "$BACKEND_DIR"
  fi

  if [ ! -f "$BACKEND_DIR/.env" ] && [ -f "$BACKEND_DIR/.env.example" ]; then
    log "Creating backend/.env from .env.example..."
    cp "$BACKEND_DIR/.env.example" "$BACKEND_DIR/.env"
  fi
}

ensure_frontend() {
  if [ ! -d "$FRONTEND_DIR/node_modules" ]; then
    log "Installing frontend dependencies..."
    npm --prefix "$FRONTEND_DIR" install
  fi
}

cleanup() {
  log "Stopping services..."
  if [ -n "${BACKEND_PID:-}" ]; then
    kill "$BACKEND_PID" 2>/dev/null || true
  fi
  if [ -n "${FRONTEND_PID:-}" ]; then
    kill "$FRONTEND_PID" 2>/dev/null || true
  fi
}

trap cleanup INT TERM EXIT

ensure_backend
ensure_frontend

log "Starting backend at http://$BACKEND_HOST:$BACKEND_PORT"
(
  cd "$BACKEND_DIR"
  .venv/bin/uvicorn app.main:app --reload --host "$BACKEND_HOST" --port "$BACKEND_PORT"
) &
BACKEND_PID=$!

log "Starting frontend at http://$FRONTEND_HOST:$FRONTEND_PORT"
(
  cd "$FRONTEND_DIR"
  npm run dev -- --host "$FRONTEND_HOST" --port "$FRONTEND_PORT"
) &
FRONTEND_PID=$!

cat <<EOF

StockSentry is starting:
  Frontend: http://$FRONTEND_HOST:$FRONTEND_PORT
  Backend:  http://$BACKEND_HOST:$BACKEND_PORT
  API docs: http://$BACKEND_HOST:$BACKEND_PORT/docs

Press Ctrl+C to stop both services.

EOF

wait "$BACKEND_PID" "$FRONTEND_PID"
