#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"

usage() {
  cat <<'EOF'
Usage:
  tools/create-user.sh USERNAME

Optional environment variables:
  DISPLAY_NAME="Bruce"
  EMAIL="name@example.com"
  PASSWORD="secret"

If PASSWORD is not set, the script prompts for it.
EOF
}

if [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ] || [ $# -ne 1 ]; then
  usage
  exit 0
fi

USERNAME="$1"
DISPLAY_NAME="${DISPLAY_NAME:-}"
EMAIL="${EMAIL:-}"

if [ ! -d "$BACKEND_DIR/.venv" ]; then
  echo "[StockSentry] Creating backend virtual environment..."
  python3 -m venv "$BACKEND_DIR/.venv"
fi

if [ ! -x "$BACKEND_DIR/.venv/bin/python" ]; then
  echo "[StockSentry] Python executable not found in backend/.venv"
  exit 1
fi

if ! "$BACKEND_DIR/.venv/bin/python" -c "import fastapi" >/dev/null 2>&1; then
  echo "[StockSentry] Installing backend dependencies..."
  "$BACKEND_DIR/.venv/bin/pip" install -e "$BACKEND_DIR"
fi

if [ -z "${PASSWORD:-}" ]; then
  read -rsp "Password: " PASSWORD
  printf '\n'
  read -rsp "Confirm password: " PASSWORD_CONFIRM
  printf '\n'
  if [ "$PASSWORD" != "$PASSWORD_CONFIRM" ]; then
    echo "[StockSentry] Passwords do not match"
    exit 1
  fi
fi

export STOCKSENTRY_CREATE_USERNAME="$USERNAME"
export STOCKSENTRY_CREATE_PASSWORD="$PASSWORD"
export STOCKSENTRY_CREATE_DISPLAY_NAME="$DISPLAY_NAME"
export STOCKSENTRY_CREATE_EMAIL="$EMAIL"

(
  cd "$BACKEND_DIR"
  .venv/bin/python - <<'PY'
import os
from sqlmodel import Session, select

from app.core.database import engine, init_db
from app.core.security import hash_password
from app.models import User

username = os.environ["STOCKSENTRY_CREATE_USERNAME"].strip()
password = os.environ["STOCKSENTRY_CREATE_PASSWORD"]
display_name = os.environ.get("STOCKSENTRY_CREATE_DISPLAY_NAME") or None
email = os.environ.get("STOCKSENTRY_CREATE_EMAIL") or None

if not username:
    raise SystemExit("Username is required")
if not password:
    raise SystemExit("Password is required")

init_db()

with Session(engine) as session:
    existing = session.exec(select(User).where(User.username == username)).first()
    if existing:
        raise SystemExit(f"User already exists: {username}")

    user = User(
        username=username,
        password_hash=hash_password(password),
        display_name=display_name,
        email=email,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    print(f"Created user #{user.id}: {user.username}")
PY
)
