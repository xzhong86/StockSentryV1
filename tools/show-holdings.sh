#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"

usage() {
  cat <<'EOF'
Usage:
  tools/show-holdings.sh [options]

Options:
  --user USERNAME_OR_ID      Show records for one user.
  --stock CODE_OR_NAME       Filter by stock ts_code, symbol, or name.
  --limit N                  Max current holding rows. Default: 100.
  --history-limit N          Max holding history rows. Default: 100.
  --no-history               Only show the holding table.
  -h, --help                 Show this help.

Examples:
  tools/show-holdings.sh
  tools/show-holdings.sh --user bruce
  tools/show-holdings.sh --stock 000001.SZ --history-limit 20
EOF
}

USER_FILTER=""
STOCK_FILTER=""
LIMIT="100"
HISTORY_LIMIT="100"
SHOW_HISTORY="1"

while [ $# -gt 0 ]; do
  case "$1" in
    --user)
      USER_FILTER="${2:-}"
      shift 2
      ;;
    --stock)
      STOCK_FILTER="${2:-}"
      shift 2
      ;;
    --limit)
      LIMIT="${2:-}"
      shift 2
      ;;
    --history-limit)
      HISTORY_LIMIT="${2:-}"
      shift 2
      ;;
    --no-history)
      SHOW_HISTORY="0"
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "[StockSentry] Unknown option: $1"
      usage
      exit 1
      ;;
  esac
done

if [ ! -d "$BACKEND_DIR/.venv" ]; then
  echo "[StockSentry] Creating backend virtual environment..."
  python3 -m venv "$BACKEND_DIR/.venv"
fi

if [ ! -x "$BACKEND_DIR/.venv/bin/python" ]; then
  echo "[StockSentry] Python executable not found in backend/.venv"
  exit 1
fi

if ! "$BACKEND_DIR/.venv/bin/python" -c "import sqlmodel" >/dev/null 2>&1; then
  echo "[StockSentry] Installing backend dependencies..."
  "$BACKEND_DIR/.venv/bin/pip" install -e "$BACKEND_DIR"
fi

export STOCKSENTRY_HOLDINGS_USER="$USER_FILTER"
export STOCKSENTRY_HOLDINGS_STOCK="$STOCK_FILTER"
export STOCKSENTRY_HOLDINGS_LIMIT="$LIMIT"
export STOCKSENTRY_HOLDINGS_HISTORY_LIMIT="$HISTORY_LIMIT"
export STOCKSENTRY_HOLDINGS_SHOW_HISTORY="$SHOW_HISTORY"

(
  cd "$BACKEND_DIR"
  .venv/bin/python - <<'PY'
import os
from datetime import datetime
from typing import Any

from sqlmodel import Session, select

from app.core.database import engine, init_db
from app.models import Holding, HoldingHistory, Stock, User


def parse_limit(name: str, default: int) -> int:
    raw_value = os.environ.get(name, "").strip()
    if not raw_value:
        return default
    try:
        value = int(raw_value)
    except ValueError as exc:
        raise SystemExit(f"{name} must be an integer") from exc
    if value <= 0:
        raise SystemExit(f"{name} must be greater than 0")
    return value


def format_datetime(value: datetime | None) -> str:
    if value is None:
        return "-"
    return value.strftime("%Y-%m-%d %H:%M:%S")


def format_value(value: Any) -> str:
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:.4f}".rstrip("0").rstrip(".")
    if isinstance(value, datetime):
        return format_datetime(value)
    return str(value)


def print_table(title: str, headers: list[str], rows: list[list[Any]]) -> None:
    print(f"\n== {title} ==")
    if not rows:
        print("(empty)")
        return
    text_rows = [[format_value(value) for value in row] for row in rows]
    widths = [
        max(len(header), *(len(row[index]) for row in text_rows))
        for index, header in enumerate(headers)
    ]
    header_line = " | ".join(header.ljust(widths[index]) for index, header in enumerate(headers))
    print(header_line)
    print("-+-".join("-" * width for width in widths))
    for row in text_rows:
        print(" | ".join(value.ljust(widths[index]) for index, value in enumerate(row)))


def apply_filters(statement, user_filter: str, stock_filter: str):
    if user_filter:
        if user_filter.isdigit():
            statement = statement.where(User.id == int(user_filter))
        else:
            statement = statement.where(User.username == user_filter)
    if stock_filter:
        pattern = f"%{stock_filter}%"
        statement = statement.where(
            (Stock.ts_code == stock_filter)
            | (Stock.symbol == stock_filter)
            | (Stock.name.like(pattern))
        )
    return statement


user_filter = os.environ.get("STOCKSENTRY_HOLDINGS_USER", "").strip()
stock_filter = os.environ.get("STOCKSENTRY_HOLDINGS_STOCK", "").strip()
limit = parse_limit("STOCKSENTRY_HOLDINGS_LIMIT", 100)
history_limit = parse_limit("STOCKSENTRY_HOLDINGS_HISTORY_LIMIT", 100)
show_history = os.environ.get("STOCKSENTRY_HOLDINGS_SHOW_HISTORY") != "0"

init_db()

with Session(engine) as session:
    holding_statement = (
        select(Holding, Stock, User)
        .join(Stock, Holding.stock_id == Stock.id)
        .outerjoin(User, Holding.user_id == User.id)
        .order_by(User.username, Stock.ts_code, Holding.id)
        .limit(limit)
    )
    holding_statement = apply_filters(holding_statement, user_filter, stock_filter)
    holding_rows = [
        [
            holding.id,
            user.username if user else "-",
            stock.ts_code,
            stock.name,
            holding.quantity,
            holding.average_cost,
            holding.broker,
            holding.trade_strategy,
            holding.position_note,
            holding.updated_at,
        ]
        for holding, stock, user in session.exec(holding_statement).all()
    ]
    print_table(
        "holding",
        [
            "id",
            "user",
            "ts_code",
            "name",
            "quantity",
            "average_cost",
            "broker",
            "strategy",
            "note",
            "updated_at",
        ],
        holding_rows,
    )

    if show_history:
        history_statement = (
            select(HoldingHistory, Stock, User)
            .join(Stock, HoldingHistory.stock_id == Stock.id)
            .outerjoin(User, HoldingHistory.user_id == User.id)
            .order_by(HoldingHistory.updated_at.desc(), HoldingHistory.id.desc())
            .limit(history_limit)
        )
        history_statement = apply_filters(history_statement, user_filter, stock_filter)
        history_rows = [
            [
                history.id,
                history.holding_id,
                user.username if user else "-",
                stock.ts_code,
                stock.name,
                history.quantity,
                history.average_cost,
                history.broker,
                history.trade_strategy,
                history.position_note,
                history.updated_at,
                history.archived_at,
            ]
            for history, stock, user in session.exec(history_statement).all()
        ]
        print_table(
            "holdinghistory",
            [
                "id",
                "holding_id",
                "user",
                "ts_code",
                "name",
                "quantity",
                "average_cost",
                "broker",
                "strategy",
                "note",
                "updated_at",
                "archived_at",
            ],
            history_rows,
        )
PY
)
