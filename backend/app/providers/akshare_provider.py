import json
from datetime import date, datetime, time, timedelta
from pathlib import Path
from threading import Lock
from typing import Any
from zoneinfo import ZoneInfo

from app.core.config import get_settings
from app.providers.base import MarketDataProvider


MARKET_TIMEZONE = ZoneInfo("Asia/Shanghai")
REALTIME_TRADING_TTL = timedelta(minutes=10)
REALTIME_WEEKDAY_CLOSED_TTL = timedelta(hours=20)
REALTIME_WEEKEND_TTL = timedelta(hours=48)
TRADING_START = time(9, 30)
TRADING_END = time(15, 0)


class AkShareProvider(MarketDataProvider):
    name = "akshare"
    _realtime_spot_fetch_lock = Lock()

    def __init__(self) -> None:
        settings = get_settings()
        cache_path = Path(settings.market_data_cache_path)
        self._realtime_spot_cache_path = cache_path.with_name("akshare_realtime_spot_cache.json")

    def get_stock_basic(self) -> list[dict[str, Any]]:
        import akshare as ak

        frame = ak.stock_info_a_code_name()
        return frame.to_dict("records")

    def get_daily_quotes(
        self, ts_code: str, start_date: date | None = None, end_date: date | None = None
    ) -> list[dict[str, Any]]:
        import akshare as ak

        symbol = ts_code.split(".")[0]
        frame = ak.stock_zh_a_hist(
            symbol=symbol,
            period="daily",
            start_date=start_date.strftime("%Y%m%d") if start_date else "19900101",
            end_date=end_date.strftime("%Y%m%d") if end_date else "20991231",
            adjust="qfq",
        )
        return frame.to_dict("records")

    def get_weekly_quotes(
        self, ts_code: str, start_date: date | None = None, end_date: date | None = None
    ) -> list[dict[str, Any]]:
        import akshare as ak

        symbol = ts_code.split(".")[0]
        frame = ak.stock_zh_a_hist(
            symbol=symbol,
            period="weekly",
            start_date=start_date.strftime("%Y%m%d") if start_date else "19900101",
            end_date=end_date.strftime("%Y%m%d") if end_date else "20991231",
            adjust="qfq",
        )
        return frame.to_dict("records")

    def get_monthly_quotes(
        self, ts_code: str, start_date: date | None = None, end_date: date | None = None
    ) -> list[dict[str, Any]]:
        import akshare as ak

        symbol = ts_code.split(".")[0]
        frame = ak.stock_zh_a_hist(
            symbol=symbol,
            period="monthly",
            start_date=start_date.strftime("%Y%m%d") if start_date else "19900101",
            end_date=end_date.strftime("%Y%m%d") if end_date else "20991231",
            adjust="qfq",
        )
        return frame.to_dict("records")

    def get_realtime_quotes(self, ts_codes: list[str]) -> list[dict[str, Any]]:
        symbols = {code.split(".")[0] for code in ts_codes}
        return [
            record
            for record in self._get_realtime_spot_records()
            if _normalize_realtime_symbol(record.get("代码")) in symbols
        ]

    def _get_realtime_spot_records(self) -> list[dict[str, Any]]:
        now = self._now()
        cached_records = self._read_realtime_spot_cache(now)
        if cached_records is not None:
            return cached_records

        with self._realtime_spot_fetch_lock:
            now = self._now()
            cached_records = self._read_realtime_spot_cache(now)
            if cached_records is not None:
                return cached_records

            records = self._fetch_realtime_spot_records()
            self._write_realtime_spot_cache(records, now)
            return records

    def _fetch_realtime_spot_records(self) -> list[dict[str, Any]]:
        import akshare as ak

        # frame = ak.stock_zh_a_spot_em()  # from eastmoney
        frame = ak.stock_zh_a_spot()  # from sina
        frame = frame.where(frame.notna(), None)
        return frame.to_dict("records")

    def _read_realtime_spot_cache(self, now: datetime) -> list[dict[str, Any]] | None:
        path = self._realtime_spot_cache_path
        if not path.exists():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            fetched_at = _parse_cache_datetime(payload["fetched_at"])
            records = payload["records"]
        except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError):
            return None

        if not isinstance(records, list):
            return None
        if not _realtime_cache_is_fresh(fetched_at, now):
            return None
        return records

    def _write_realtime_spot_cache(self, records: list[dict[str, Any]], now: datetime) -> None:
        path = self._realtime_spot_cache_path
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "fetched_at": now.isoformat(timespec="seconds"),
            "records": records,
        }
        temp_path = path.with_suffix(f"{path.suffix}.tmp")
        temp_path.write_text(
            json.dumps(payload, ensure_ascii=False, default=str),
            encoding="utf-8",
        )
        temp_path.replace(path)

    def _now(self) -> datetime:
        return datetime.now(MARKET_TIMEZONE)

    def get_stock_daily_basic(
        self,
        ts_codes: list[str],
        trade_date: date | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[dict[str, Any]]:
        del ts_codes, trade_date, start_date, end_date
        raise NotImplementedError("AkShare daily basic adapter is not configured yet")

    def get_trade_calendar(self, start_date: date, end_date: date) -> list[dict[str, Any]]:
        import akshare as ak

        frame = ak.tool_trade_date_hist_sina()
        return frame.to_dict("records")

    def get_company_announcements(self, ts_code: str) -> list[dict[str, Any]]:
        raise NotImplementedError("AkShare announcement adapter is not configured yet")


def _realtime_cache_is_fresh(fetched_at: datetime, now: datetime) -> bool:
    if now < fetched_at:
        return False
    if _crossed_realtime_session_boundary(fetched_at, now):
        return False
    return now - fetched_at <= _realtime_cache_ttl(fetched_at)


def _crossed_realtime_session_boundary(fetched_at: datetime, now: datetime) -> bool:
    if fetched_at.date() != now.date() or not _is_weekday(now):
        return False

    now_time = now.time()
    fetched_time = fetched_at.time()
    if TRADING_START <= now_time <= TRADING_END and fetched_time < TRADING_START:
        return True
    if now_time > TRADING_END and fetched_time < TRADING_END:
        return True
    return False


def _realtime_cache_ttl(fetched_at: datetime) -> timedelta:
    if _is_weekday(fetched_at) and TRADING_START <= fetched_at.time() <= TRADING_END:
        return REALTIME_TRADING_TTL
    if _is_weekday(fetched_at):
        return REALTIME_WEEKDAY_CLOSED_TTL
    return REALTIME_WEEKEND_TTL


def _is_weekday(value: datetime) -> bool:
    return value.weekday() < 5


def _parse_cache_datetime(value: Any) -> datetime:
    parsed = datetime.fromisoformat(str(value))
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=MARKET_TIMEZONE)
    return parsed.astimezone(MARKET_TIMEZONE)


def _normalize_realtime_symbol(value: Any) -> str:
    text = str(value or "").strip().lower()
    for prefix in ("sh", "sz", "bj"):
        if text.startswith(prefix):
            text = text[len(prefix):]
            break
    return text.zfill(6) if text.isdigit() else text.upper()
