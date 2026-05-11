from __future__ import annotations

import sqlite3
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any


QUOTE_METHOD_PERIODS = {
    "get_daily_quotes": "daily",
    "get_weekly_quotes": "weekly",
    "get_monthly_quotes": "monthly",
}


class MarketDataCache:
    def __init__(self, path: str) -> None:
        self.path = Path(path)
        if self.path.parent != Path("."):
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def get_quotes(
        self,
        ts_code: str,
        period: str,
        start_date: date,
        end_date: date,
    ) -> list[dict[str, Any]] | None:
        with self._connect() as conn:
            if not self._range_is_covered(conn, ts_code, period, start_date, end_date):
                return None

            rows = conn.execute(
                """
                SELECT trade_date, open, high, low, close, volume, amount, pct_chg, source
                FROM quote_cache
                WHERE ts_code = ? AND period = ? AND trade_date BETWEEN ? AND ?
                ORDER BY trade_date ASC
                """,
                (ts_code, period, _fmt_date(start_date), _fmt_date(end_date)),
            ).fetchall()

        return [
            {
                "ts_code": ts_code,
                "trade_date": row["trade_date"],
                "open": row["open"],
                "high": row["high"],
                "low": row["low"],
                "close": row["close"],
                "volume": row["volume"],
                "amount": row["amount"],
                "pct_chg": row["pct_chg"],
                "source": row["source"],
            }
            for row in rows
        ]

    def store_quotes(
        self,
        ts_code: str,
        period: str,
        start_date: date,
        end_date: date,
        source: str,
        records: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        normalized = _normalize_quote_records(ts_code, records)
        fetched_at = datetime.now(UTC).isoformat(timespec="seconds")

        with self._connect() as conn:
            conn.executemany(
                """
                INSERT INTO quote_cache (
                    ts_code, period, trade_date, open, high, low, close,
                    volume, amount, pct_chg, source, fetched_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(ts_code, period, trade_date) DO UPDATE SET
                    open = excluded.open,
                    high = excluded.high,
                    low = excluded.low,
                    close = excluded.close,
                    volume = excluded.volume,
                    amount = excluded.amount,
                    pct_chg = excluded.pct_chg,
                    source = excluded.source,
                    fetched_at = excluded.fetched_at
                """,
                [
                    (
                        ts_code,
                        period,
                        record["trade_date"],
                        record["open"],
                        record["high"],
                        record["low"],
                        record["close"],
                        record.get("volume"),
                        record.get("amount"),
                        record.get("pct_chg"),
                        source,
                        fetched_at,
                    )
                    for record in normalized
                ],
            )
            conn.execute(
                """
                INSERT INTO quote_fetch_ranges (
                    ts_code, period, start_date, end_date, source, fetched_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (ts_code, period, _fmt_date(start_date), _fmt_date(end_date), source, fetched_at),
            )

        return normalized

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS quote_cache (
                    ts_code TEXT NOT NULL,
                    period TEXT NOT NULL,
                    trade_date TEXT NOT NULL,
                    open REAL NOT NULL,
                    high REAL NOT NULL,
                    low REAL NOT NULL,
                    close REAL NOT NULL,
                    volume REAL,
                    amount REAL,
                    pct_chg REAL,
                    source TEXT NOT NULL,
                    fetched_at TEXT NOT NULL,
                    PRIMARY KEY (ts_code, period, trade_date)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS quote_fetch_ranges (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts_code TEXT NOT NULL,
                    period TEXT NOT NULL,
                    start_date TEXT NOT NULL,
                    end_date TEXT NOT NULL,
                    source TEXT NOT NULL,
                    fetched_at TEXT NOT NULL
                )
                """
            )

    def _range_is_covered(
        self,
        conn: sqlite3.Connection,
        ts_code: str,
        period: str,
        start_date: date,
        end_date: date,
    ) -> bool:
        ranges = conn.execute(
            """
            SELECT start_date, end_date
            FROM quote_fetch_ranges
            WHERE ts_code = ? AND period = ?
            ORDER BY start_date ASC
            """,
            (ts_code, period),
        ).fetchall()
        if not ranges:
            return False

        target_start = _fmt_date(start_date)
        target_end = _fmt_date(end_date)
        covered_until: str | None = None

        for row in ranges:
            row_start = row["start_date"]
            row_end = row["end_date"]
            if covered_until is None:
                if row_start <= target_start <= row_end:
                    covered_until = row_end
            elif row_start <= covered_until:
                covered_until = max(covered_until, row_end)

            if covered_until is not None and covered_until >= target_end:
                return True

        return False


def _normalize_quote_records(ts_code: str, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for record in records:
        trade_date = _parse_date(record.get("trade_date") or record.get("日期") or record.get("date"))
        open_price = _to_float(record.get("open") or record.get("开盘"))
        high = _to_float(record.get("high") or record.get("最高"))
        low = _to_float(record.get("low") or record.get("最低"))
        close = _to_float(record.get("close") or record.get("收盘"))

        if trade_date is None or None in {open_price, high, low, close}:
            continue

        normalized.append(
            {
                "ts_code": ts_code,
                "trade_date": _fmt_date(trade_date),
                "open": open_price,
                "high": high,
                "low": low,
                "close": close,
                "volume": _to_float(
                    record.get("vol") or record.get("volume") or record.get("成交量")
                ),
                "amount": _to_float(record.get("amount") or record.get("成交额")),
                "pct_chg": _to_float(record.get("pct_chg") or record.get("涨跌幅")),
            }
        )

    return sorted(normalized, key=lambda item: item["trade_date"])


def _parse_date(value: Any) -> date | None:
    if not value:
        return None
    text = str(value).strip()
    for pattern in ("%Y%m%d", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    return None


def _fmt_date(value: date) -> str:
    return value.strftime("%Y%m%d")


def _to_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
