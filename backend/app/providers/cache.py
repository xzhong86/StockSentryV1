from __future__ import annotations

import json
import sqlite3
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any


QUOTE_METHOD_PERIODS = {
    "get_daily_quotes": "daily",
    "get_weekly_quotes": "weekly",
    "get_monthly_quotes": "monthly",
    "get_index_weekly_quotes": "weekly",
}
FINANCIAL_CACHE_TTL = timedelta(hours=24)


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

    def get_daily_basic(
        self,
        ts_codes: list[str],
        start_date: date,
        end_date: date,
    ) -> list[dict[str, Any]] | None:
        normalized_codes = sorted({code.strip().upper() for code in ts_codes if code.strip()})
        if not normalized_codes:
            return []

        with self._connect() as conn:
            for ts_code in normalized_codes:
                if not self._daily_basic_range_is_covered(conn, ts_code, start_date, end_date):
                    return None

            rows = conn.execute(
                f"""
                SELECT payload
                FROM daily_basic_cache
                WHERE ts_code IN ({",".join("?" for _ in normalized_codes)})
                    AND trade_date BETWEEN ? AND ?
                ORDER BY ts_code ASC, trade_date ASC
                """,
                (*normalized_codes, _fmt_date(start_date), _fmt_date(end_date)),
            ).fetchall()

        records: list[dict[str, Any]] = []
        for row in rows:
            try:
                payload = json.loads(row["payload"])
            except (TypeError, json.JSONDecodeError):
                continue
            if isinstance(payload, dict):
                records.append(payload)
        return records

    def store_daily_basic(
        self,
        ts_codes: list[str],
        start_date: date,
        end_date: date,
        source: str,
        records: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        normalized_codes = sorted({code.strip().upper() for code in ts_codes if code.strip()})
        normalized_records = _normalize_daily_basic_records(records)
        fetched_at = datetime.now(UTC).isoformat(timespec="seconds")

        with self._connect() as conn:
            conn.executemany(
                """
                INSERT INTO daily_basic_cache (
                    ts_code, trade_date, payload, source, fetched_at
                )
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(ts_code, trade_date) DO UPDATE SET
                    payload = excluded.payload,
                    source = excluded.source,
                    fetched_at = excluded.fetched_at
                """,
                [
                    (
                        record["ts_code"],
                        record["trade_date"],
                        json.dumps(record, ensure_ascii=False, sort_keys=True),
                        source,
                        fetched_at,
                    )
                    for record in normalized_records
                ],
            )
            conn.executemany(
                """
                INSERT INTO daily_basic_fetch_ranges (
                    ts_code, start_date, end_date, source, fetched_at
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                [
                    (ts_code, _fmt_date(start_date), _fmt_date(end_date), source, fetched_at)
                    for ts_code in normalized_codes
                ],
            )

        return normalized_records

    def get_realtime_quotes(
        self,
        ts_codes: list[str],
        ttl: timedelta,
    ) -> tuple[list[dict[str, Any]], list[str]]:
        normalized_codes = _normalize_ts_codes(ts_codes)
        if not normalized_codes:
            return [], []

        min_fetched_at = datetime.now(UTC) - ttl
        cached_by_code: dict[str, dict[str, Any]] = {}
        with self._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT ts_code, payload, source, fetched_at
                FROM realtime_quote_cache
                WHERE ts_code IN ({",".join("?" for _ in normalized_codes)})
                """,
                tuple(normalized_codes),
            ).fetchall()

        for row in rows:
            fetched_at = _parse_datetime(row["fetched_at"])
            if fetched_at is None or fetched_at < min_fetched_at:
                continue
            try:
                payload = json.loads(row["payload"])
            except (TypeError, json.JSONDecodeError):
                continue
            if isinstance(payload, dict):
                cached_by_code[row["ts_code"]] = {**payload, "source": row["source"]}

        missing = [ts_code for ts_code in normalized_codes if ts_code not in cached_by_code]
        return [cached_by_code[ts_code] for ts_code in normalized_codes if ts_code in cached_by_code], missing

    def get_financials(
        self,
        ts_code: str,
        start_date: date,
        end_date: date,
    ) -> list[dict[str, Any]] | None:
        normalized_code = ts_code.strip().upper()
        if not normalized_code:
            return []

        with self._connect() as conn:
            if not self._financial_range_is_covered(conn, normalized_code, start_date, end_date):
                return None

            rows = conn.execute(
                """
                SELECT payload
                FROM financial_cache
                WHERE ts_code = ? AND period BETWEEN ? AND ?
                ORDER BY period ASC
                """,
                (normalized_code, _fmt_date(start_date), _fmt_date(end_date)),
            ).fetchall()

        records: list[dict[str, Any]] = []
        for row in rows:
            try:
                payload = json.loads(row["payload"])
            except (TypeError, json.JSONDecodeError):
                continue
            if isinstance(payload, dict):
                records.append(payload)
        return records

    def store_financials(
        self,
        ts_code: str,
        start_date: date,
        end_date: date,
        source: str,
        records: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        normalized_code = ts_code.strip().upper()
        normalized_records = _normalize_financial_records(normalized_code, records)
        fetched_at = datetime.now(UTC).isoformat(timespec="seconds")

        with self._connect() as conn:
            conn.executemany(
                """
                INSERT INTO financial_cache (
                    ts_code, period, payload, source, fetched_at
                )
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(ts_code, period) DO UPDATE SET
                    payload = excluded.payload,
                    source = excluded.source,
                    fetched_at = excluded.fetched_at
                """,
                [
                    (
                        record["ts_code"],
                        record["end_date"],
                        json.dumps(record, ensure_ascii=False, sort_keys=True),
                        source,
                        fetched_at,
                    )
                    for record in normalized_records
                ],
            )
            conn.execute(
                """
                INSERT INTO financial_fetch_ranges (
                    ts_code, start_date, end_date, source, fetched_at
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (normalized_code, _fmt_date(start_date), _fmt_date(end_date), source, fetched_at),
            )

        return normalized_records

    def store_realtime_quotes(
        self,
        ts_codes: list[str],
        source: str,
        records: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        normalized_codes = _normalize_ts_codes(ts_codes)
        records_by_code = _match_realtime_records(normalized_codes, records)
        fetched_at = datetime.now(UTC).isoformat(timespec="seconds")

        with self._connect() as conn:
            conn.executemany(
                """
                INSERT INTO realtime_quote_cache (
                    ts_code, payload, source, fetched_at
                )
                VALUES (?, ?, ?, ?)
                ON CONFLICT(ts_code) DO UPDATE SET
                    payload = excluded.payload,
                    source = excluded.source,
                    fetched_at = excluded.fetched_at
                """,
                [
                    (
                        ts_code,
                        json.dumps(record, ensure_ascii=False, sort_keys=True),
                        source,
                        fetched_at,
                    )
                    for ts_code, record in records_by_code.items()
                ],
            )

        return [records_by_code[ts_code] for ts_code in normalized_codes if ts_code in records_by_code]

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
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS daily_basic_cache (
                    ts_code TEXT NOT NULL,
                    trade_date TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    source TEXT NOT NULL,
                    fetched_at TEXT NOT NULL,
                    PRIMARY KEY (ts_code, trade_date)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS daily_basic_fetch_ranges (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts_code TEXT NOT NULL,
                    start_date TEXT NOT NULL,
                    end_date TEXT NOT NULL,
                    source TEXT NOT NULL,
                    fetched_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS realtime_quote_cache (
                    ts_code TEXT NOT NULL PRIMARY KEY,
                    payload TEXT NOT NULL,
                    source TEXT NOT NULL,
                    fetched_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS financial_cache (
                    ts_code TEXT NOT NULL,
                    period TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    source TEXT NOT NULL,
                    fetched_at TEXT NOT NULL,
                    PRIMARY KEY (ts_code, period)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS financial_fetch_ranges (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts_code TEXT NOT NULL,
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

        if covered_until is None:
            return False
        return self._has_fresh_fetch_range(conn, "quote_fetch_ranges", ts_code, period, end_date)

    def _daily_basic_range_is_covered(
        self,
        conn: sqlite3.Connection,
        ts_code: str,
        start_date: date,
        end_date: date,
    ) -> bool:
        ranges = conn.execute(
            """
            SELECT start_date, end_date
            FROM daily_basic_fetch_ranges
            WHERE ts_code = ?
            ORDER BY start_date ASC
            """,
            (ts_code,),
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

        if covered_until is None:
            return False
        return self._has_fresh_fetch_range(conn, "daily_basic_fetch_ranges", ts_code, "daily", end_date)

    def _financial_range_is_covered(
        self,
        conn: sqlite3.Connection,
        ts_code: str,
        start_date: date,
        end_date: date,
    ) -> bool:
        ranges = conn.execute(
            """
            SELECT start_date, end_date
            FROM financial_fetch_ranges
            WHERE ts_code = ?
            ORDER BY start_date ASC
            """,
            (ts_code,),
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
                return self._has_recent_financial_fetch(conn, ts_code)

        return False

    def _has_recent_financial_fetch(self, conn: sqlite3.Connection, ts_code: str) -> bool:
        row = conn.execute(
            """
            SELECT fetched_at
            FROM financial_fetch_ranges
            WHERE ts_code = ?
            ORDER BY fetched_at DESC
            LIMIT 1
            """,
            (ts_code,),
        ).fetchone()
        if row is None:
            return False
        fetched_at = _parse_datetime(row["fetched_at"])
        if fetched_at is None:
            return False
        return fetched_at >= datetime.now(UTC) - FINANCIAL_CACHE_TTL

    def _has_fresh_fetch_range(
        self,
        conn: sqlite3.Connection,
        table: str,
        ts_code: str,
        period: str,
        end_date: date,
    ) -> bool:
        period_clause = "AND period = ?" if table == "quote_fetch_ranges" else ""
        params: tuple[Any, ...]
        if period_clause:
            params = (ts_code, period)
        else:
            params = (ts_code,)

        row = conn.execute(
            f"""
            SELECT fetched_at
            FROM {table}
            WHERE ts_code = ? {period_clause}
            ORDER BY fetched_at DESC
            LIMIT 1
            """,
            params,
        ).fetchone()
        if row is None:
            return False

        fetched_at = _parse_datetime(row["fetched_at"])
        if fetched_at is None:
            return False

        fetched_date = fetched_at.date()
        if period == "daily":
            return fetched_date >= end_date
        if period == "weekly":
            return fetched_date.isocalendar()[:2] == end_date.isocalendar()[:2]
        if period == "monthly":
            return fetched_date.year == end_date.year and fetched_date.month == end_date.month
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


def _normalize_daily_basic_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for record in records:
        ts_code = str(record.get("ts_code") or "").strip().upper()
        trade_date = _parse_date(record.get("trade_date"))
        if not ts_code or trade_date is None:
            continue

        cleaned = {
            key: _clean_json_value(value)
            for key, value in record.items()
            if isinstance(key, str)
        }
        cleaned["ts_code"] = ts_code
        cleaned["trade_date"] = _fmt_date(trade_date)
        normalized.append(cleaned)

    return sorted(normalized, key=lambda item: (item["ts_code"], item["trade_date"]))


def _normalize_financial_records(ts_code: str, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for record in records:
        period = _parse_date(record.get("end_date") or record.get("period"))
        if not ts_code or period is None:
            continue

        cleaned = {
            key: _clean_json_value(value)
            for key, value in record.items()
            if isinstance(key, str)
        }
        cleaned["ts_code"] = ts_code
        cleaned["end_date"] = _fmt_date(period)
        normalized.append(cleaned)

    return sorted(normalized, key=lambda item: item["end_date"])


def _normalize_ts_codes(ts_codes: list[str]) -> list[str]:
    return sorted({code.strip().upper() for code in ts_codes if code.strip()})


def _match_realtime_records(
    ts_codes: list[str],
    records: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    records_by_code: dict[str, dict[str, Any]] = {}
    requested_symbols = {_ts_code_symbol(ts_code): ts_code for ts_code in ts_codes}
    for record in records:
        ts_code = _record_ts_code(record)
        symbol = _record_symbol(record)
        matched_code = ts_code if ts_code in ts_codes else requested_symbols.get(symbol)
        if matched_code:
            records_by_code[matched_code] = record
    return records_by_code


def _record_ts_code(record: dict[str, Any]) -> str:
    value = record.get("ts_code")
    return str(value).strip().upper() if value else ""


def _record_symbol(record: dict[str, Any]) -> str:
    value = record.get("symbol") or record.get("code") or record.get("代码")
    return _normalize_realtime_symbol(value)


def _normalize_realtime_symbol(value: Any) -> str:
    text = str(value or "").strip().lower()
    for prefix in ("sh", "sz", "bj"):
        if text.startswith(prefix):
            text = text[len(prefix):]
            break
    return text.zfill(6) if text.isdigit() else text.upper()


def _ts_code_symbol(ts_code: str) -> str:
    return ts_code.split(".", 1)[0].strip().zfill(6)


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


def _parse_datetime(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    if parsed.tzinfo is not None:
        return parsed.astimezone(UTC)
    return parsed.replace(tzinfo=UTC)


def _fmt_date(value: date) -> str:
    return value.strftime("%Y%m%d")


def _to_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _clean_json_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, float) and value != value:
        return None
    if isinstance(value, (str, int, float, bool)):
        return value
    return str(value)
