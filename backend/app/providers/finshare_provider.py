from datetime import date
from typing import Any

from app.providers.base import MarketDataProvider


class FinShareProvider(MarketDataProvider):
    name = "finshare"

    def get_stock_basic(self) -> list[dict[str, Any]]:
        import finshare as fs

        return [_normalize_stock(record) for record in fs.get_stock_list()]

    def get_daily_quotes(
        self, ts_code: str, start_date: date | None = None, end_date: date | None = None
    ) -> list[dict[str, Any]]:
        return self._get_historical_quotes(ts_code, "daily", start_date, end_date)

    def get_weekly_quotes(
        self, ts_code: str, start_date: date | None = None, end_date: date | None = None
    ) -> list[dict[str, Any]]:
        return self._get_historical_quotes(ts_code, "weekly", start_date, end_date)

    def get_monthly_quotes(
        self, ts_code: str, start_date: date | None = None, end_date: date | None = None
    ) -> list[dict[str, Any]]:
        return self._get_historical_quotes(ts_code, "monthly", start_date, end_date)

    def get_realtime_quotes(self, ts_codes: list[str]) -> list[dict[str, Any]]:
        import finshare as fs

        normalized_codes = [_normalize_ts_code(ts_code) for ts_code in ts_codes]
        records: list[dict[str, Any]] = []
        for ts_code in normalized_codes:
            snapshot = fs.get_snapshot_data(ts_code)
            if snapshot is not None:
                records.append(_normalize_snapshot(ts_code, snapshot))
        return records

    def get_stock_daily_basic(
        self,
        ts_codes: list[str],
        trade_date: date | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[dict[str, Any]]:
        del ts_codes, trade_date, start_date, end_date
        raise NotImplementedError("FinShare daily basic adapter is not configured yet")

    def get_trade_calendar(self, start_date: date, end_date: date) -> list[dict[str, Any]]:
        raise NotImplementedError("FinShare trade calendar adapter is not configured yet")

    def get_company_announcements(self, ts_code: str) -> list[dict[str, Any]]:
        raise NotImplementedError("FinShare announcement adapter is not configured yet")

    def _get_historical_quotes(
        self,
        ts_code: str,
        period: str,
        start_date: date | None,
        end_date: date | None,
    ) -> list[dict[str, Any]]:
        import finshare as fs

        frame = fs.get_historical_data(
            _normalize_ts_code(ts_code),
            start=_fmt_date(start_date),
            end=_fmt_date(end_date),
            period=period,
            adjust="qfq",
        )
        if frame is None:
            return []
        if hasattr(frame, "to_dict"):
            records = frame.to_dict("records")
        else:
            records = list(frame)
        return [_normalize_quote(record) for record in records]


def _normalize_ts_code(ts_code: str) -> str:
    stripped = ts_code.strip().upper()
    if "." in stripped:
        symbol, suffix = stripped.split(".", 1)
        return f"{symbol.zfill(6)}.{suffix}"
    if stripped.isdigit():
        symbol = stripped.zfill(6)
        if symbol.startswith(("4", "8", "920")):
            return f"{symbol}.BJ"
        if symbol.startswith(("6", "9")):
            return f"{symbol}.SH"
        return f"{symbol}.SZ"
    return stripped


def _fmt_date(value: date | None) -> str | None:
    return value.isoformat() if value else None


def _normalize_stock(record: dict[str, Any]) -> dict[str, Any]:
    code = _normalize_ts_code(str(record.get("ts_code") or record.get("code") or ""))
    symbol = code.split(".", 1)[0] if code else str(record.get("symbol") or "").zfill(6)
    return {
        "ts_code": code or _normalize_ts_code(symbol),
        "symbol": symbol,
        "code": symbol,
        "name": record.get("name") or record.get("名称"),
        "market": record.get("market"),
        "industry": record.get("industry"),
        "area": record.get("area"),
        "list_date": record.get("list_date"),
    }


def _normalize_quote(record: Any) -> dict[str, Any]:
    return {
        "trade_date": _get_value(record, "trade_date", "date", "日期"),
        "open": _get_value(record, "open", "open_price", "开盘"),
        "high": _get_value(record, "high", "high_price", "最高"),
        "low": _get_value(record, "low", "low_price", "最低"),
        "close": _get_value(record, "close", "close_price", "收盘"),
        "volume": _get_value(record, "volume", "成交量"),
        "amount": _get_value(record, "amount", "成交额"),
        "pct_chg": _get_value(record, "pct_chg", "change_pct", "涨跌幅"),
    }


def _normalize_snapshot(ts_code: str, snapshot: Any) -> dict[str, Any]:
    symbol = ts_code.split(".", 1)[0]
    return {
        "ts_code": ts_code,
        "symbol": symbol,
        "code": symbol,
        "price": _get_value(snapshot, "last_price", "price", "最新价"),
        "close": _get_value(snapshot, "last_price", "price", "最新价"),
        "previous_close": _get_value(snapshot, "prev_close", "pre_close", "昨收"),
        "open": _get_value(snapshot, "day_open", "open", "今开"),
        "high": _get_value(snapshot, "day_high", "high", "最高"),
        "low": _get_value(snapshot, "day_low", "low", "最低"),
        "change": _get_value(snapshot, "change", "涨跌额"),
        "change_percent": _get_value(snapshot, "change_pct", "pct_chg", "涨跌幅"),
        "volume": _get_value(snapshot, "volume", "成交量"),
        "amount": _get_value(snapshot, "amount", "成交额"),
        "trade_time": _get_value(snapshot, "timestamp", "time", "时间"),
    }


def _get_value(record: Any, *keys: str) -> Any:
    if record is None:
        return None
    for key in keys:
        if isinstance(record, dict):
            value = record.get(key)
        else:
            value = getattr(record, key, None)
        if value is not None:
            return value
    return None
