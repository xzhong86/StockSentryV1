from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from time import monotonic
from typing import Any
from zoneinfo import ZoneInfo

from app.core.config import get_settings
from app.core.runtime_config import get_realtime_quote_cache_enabled
from app.providers.akshare_provider import AkShareProvider
from app.providers.base import MarketDataProvider
from app.providers.cache import QUOTE_METHOD_PERIODS, MarketDataCache
from app.providers.finshare_provider import FinShareProvider
from app.providers.tushare_provider import TushareProvider


DAILY_BASIC_CACHE_LOOKBACK_DAYS = 45
PROVIDER_FAILURE_TTL_SECONDS = 60
REALTIME_TRADING_TTL_SECONDS = 5 * 60
REALTIME_CLOSED_TTL_SECONDS = 1 * 60 * 60
A_SHARE_TRADING_SESSIONS = (
    (time(9, 30), time(11, 30)),
    (time(13, 0), time(15, 0)),
)
MARKET_TIMEZONE = ZoneInfo("Asia/Shanghai")


@dataclass
class TradingTimeStatus:
    is_trading_time: bool
    is_trading_day: bool
    checked_at: datetime
    source: str
    errors: list[dict[str, str]]


class ProviderManager:
    def __init__(self, providers: list[MarketDataProvider] | None = None) -> None:
        settings = get_settings()
        self.providers = providers if providers is not None else _build_providers(settings.provider_sources)
        self.cache = MarketDataCache(settings.market_data_cache_path)
        self._provider_failure_cache: dict[tuple[str, str], tuple[float, str]] = {}

    def call(self, method_name: str, *args, **kwargs) -> dict[str, Any]:
        if method_name == "get_realtime_quotes":
            return self._call_cached_realtime_quotes(*args, **kwargs)
        if method_name in QUOTE_METHOD_PERIODS:
            return self._call_cached_quotes(method_name, *args, **kwargs)
        if method_name == "get_stock_daily_basic":
            return self._call_cached_daily_basic(*args, **kwargs)
        if method_name == "get_stock_financials":
            return self._call_cached_financials(*args, **kwargs)

        return self._call_provider(method_name, *args, **kwargs)

    def is_trading_time(self, value: datetime | None = None) -> TradingTimeStatus:
        checked_at = _normalize_market_datetime(value)
        calendar_result = self.call("get_trade_calendar", checked_at.date(), checked_at.date())
        is_trading_day = _is_open_trading_day(calendar_result["data"], checked_at.date())
        return TradingTimeStatus(
            is_trading_time=is_trading_day and _is_in_a_share_trading_session(checked_at.time()),
            is_trading_day=is_trading_day,
            checked_at=checked_at,
            source=calendar_result["source"],
            errors=calendar_result["errors"],
        )

    def _call_cached_quotes(self, method_name: str, *args, **kwargs) -> dict[str, Any]:
        ts_code = args[0] if args else kwargs["ts_code"]
        start_date = kwargs.get("start_date") or (args[1] if len(args) > 1 else None)
        end_date = kwargs.get("end_date") or (args[2] if len(args) > 2 else None)

        if not isinstance(start_date, date) or not isinstance(end_date, date):
            return self._call_provider(method_name, *args, **kwargs)

        period = QUOTE_METHOD_PERIODS[method_name]
        cached = self.cache.get_quotes(ts_code, period, start_date, end_date)
        if cached is not None:
            return {"source": "cache", "data": cached, "errors": []}

        provider_result = self._call_provider(method_name, *args, **kwargs)
        cached_records = self.cache.store_quotes(
            ts_code=ts_code,
            period=period,
            start_date=start_date,
            end_date=end_date,
            source=provider_result["source"],
            records=provider_result["data"],
        )
        return {
            "source": f"{provider_result['source']}+cache",
            "data": cached_records,
            "errors": provider_result["errors"],
        }

    def _call_cached_daily_basic(self, *args, **kwargs) -> dict[str, Any]:
        ts_codes = args[0] if args else kwargs["ts_codes"]
        trade_date = kwargs.get("trade_date") or (args[1] if len(args) > 1 else None)
        if trade_date is not None:
            return self._call_provider("get_stock_daily_basic", *args, **kwargs)

        end_date = kwargs.get("end_date") or date.today()
        start_date = kwargs.get("start_date") or (end_date - timedelta(days=DAILY_BASIC_CACHE_LOOKBACK_DAYS))
        if not isinstance(start_date, date) or not isinstance(end_date, date):
            return self._call_provider("get_stock_daily_basic", *args, **kwargs)

        cached = self.cache.get_daily_basic(ts_codes, start_date, end_date)
        if cached is not None:
            return {"source": "cache", "data": cached, "errors": []}

        provider_result = self._call_provider("get_stock_daily_basic", *args, **kwargs)
        cached_records = self.cache.store_daily_basic(
            ts_codes=ts_codes,
            start_date=start_date,
            end_date=end_date,
            source=provider_result["source"],
            records=provider_result["data"],
        )
        return {
            "source": f"{provider_result['source']}+cache",
            "data": cached_records,
            "errors": provider_result["errors"],
        }

    def _call_cached_financials(self, *args, **kwargs) -> dict[str, Any]:
        ts_code = args[0] if args else kwargs["ts_code"]
        start_date = kwargs.get("start_date") or (args[1] if len(args) > 1 else None)
        end_date = kwargs.get("end_date") or (args[2] if len(args) > 2 else None)

        if not isinstance(start_date, date) or not isinstance(end_date, date):
            return self._call_provider("get_stock_financials", *args, **kwargs)

        cached = self.cache.get_financials(ts_code, start_date, end_date)
        if cached is not None:
            return {"source": "cache", "data": cached, "errors": []}

        provider_result = self._call_provider("get_stock_financials", *args, **kwargs)
        cached_records = self.cache.store_financials(
            ts_code=ts_code,
            start_date=start_date,
            end_date=end_date,
            source=provider_result["source"],
            records=provider_result["data"],
        )
        return {
            "source": f"{provider_result['source']}+cache",
            "data": cached_records,
            "errors": provider_result["errors"],
        }

    def _call_cached_realtime_quotes(self, *args, **kwargs) -> dict[str, Any]:
        ts_codes = args[0] if args else kwargs["ts_codes"]
        if not get_realtime_quote_cache_enabled():
            return self._call_provider("get_realtime_quotes", ts_codes)

        ttl = timedelta(seconds=self._realtime_quote_ttl_seconds())
        cached_records, missing_codes = self.cache.get_realtime_quotes(ts_codes, ttl)
        if not missing_codes:
            return {"source": "cache", "data": cached_records, "errors": []}

        provider_result = self._call_provider("get_realtime_quotes", missing_codes)
        stored_records = self.cache.store_realtime_quotes(
            missing_codes,
            provider_result["source"],
            provider_result["data"],
        )
        data = [*cached_records, *stored_records]
        source = provider_result["source"] if not cached_records else f"cache+{provider_result['source']}"
        return {
            "source": source,
            "data": data,
            "errors": provider_result["errors"],
        }

    def _realtime_quote_ttl_seconds(self) -> int:
        try:
            status = self.is_trading_time()
        except Exception:  # noqa: BLE001 - calendar failure should prefer fresher realtime data
            return REALTIME_TRADING_TTL_SECONDS
        return REALTIME_TRADING_TTL_SECONDS if status.is_trading_time else REALTIME_CLOSED_TTL_SECONDS

    def _call_provider(self, method_name: str, *args, **kwargs) -> dict[str, Any]:
        errors: list[dict[str, str]] = []
        for provider in self.providers:
            cached_error = self._get_provider_failure(provider.name, method_name)
            if cached_error is not None:
                errors.append({"source": provider.name, "error": cached_error})
                continue

            method: Callable[..., Any] = getattr(provider, method_name)
            try:
                data = method(*args, **kwargs)
                if method_name == "get_realtime_quotes" and _is_empty_realtime_result(data, *args, **kwargs):
                    errors.append({"source": provider.name, "error": "returned no realtime records"})
                    continue
                self._clear_provider_failure(provider.name, method_name)
                return {
                    "source": provider.name,
                    "data": data,
                    "errors": errors,
                }
            except Exception as exc:  # noqa: BLE001 - provider fallback should capture vendor failures
                error = str(exc)
                errors.append({"source": provider.name, "error": error})
                self._store_provider_failure(provider.name, method_name, error)
        raise RuntimeError(f"All providers failed for {method_name}: {errors}")

    def _get_provider_failure(self, provider_name: str, method_name: str) -> str | None:
        cached = self._provider_failure_cache.get((provider_name, method_name))
        if cached is None:
            return None

        expires_at, error = cached
        if monotonic() >= expires_at:
            self._provider_failure_cache.pop((provider_name, method_name), None)
            return None
        return error

    def _store_provider_failure(self, provider_name: str, method_name: str, error: str) -> None:
        self._provider_failure_cache[(provider_name, method_name)] = (
            monotonic() + PROVIDER_FAILURE_TTL_SECONDS,
            error,
        )

    def _clear_provider_failure(self, provider_name: str, method_name: str) -> None:
        self._provider_failure_cache.pop((provider_name, method_name), None)


def _is_empty_realtime_result(data: Any, *args, **kwargs) -> bool:
    ts_codes = args[0] if args else kwargs.get("ts_codes", [])
    return bool(ts_codes) and isinstance(data, list) and not data


def _normalize_market_datetime(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(MARKET_TIMEZONE)
    if value.tzinfo is None:
        return value.replace(tzinfo=MARKET_TIMEZONE)
    return value.astimezone(MARKET_TIMEZONE)


def _is_in_a_share_trading_session(value: time) -> bool:
    return any(start <= value <= end for start, end in A_SHARE_TRADING_SESSIONS)


def _is_open_trading_day(records: list[dict[str, Any]], target_date: date) -> bool:
    target_texts = {target_date.isoformat(), target_date.strftime("%Y%m%d")}
    for record in records:
        record_date = _record_trade_date(record)
        if record_date not in target_texts:
            continue
        is_open = record.get("is_open")
        if is_open is None:
            return True
        return str(is_open).strip() in {"1", "True", "true", "open", "开"}
    return False


def _record_trade_date(record: dict[str, Any]) -> str | None:
    value = record.get("cal_date") or record.get("trade_date") or record.get("交易日期")
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value).strip()


def _build_providers(provider_sources: str) -> list[MarketDataProvider]:
    provider_factories: dict[str, type[MarketDataProvider]] = {
        "tushare": TushareProvider,
        "finshare": FinShareProvider,
        "akshare": AkShareProvider,
    }
    names = _parse_provider_sources(provider_sources)
    unknown_names = [name for name in names if name not in provider_factories]
    if unknown_names:
        supported = ", ".join(provider_factories)
        unknown = ", ".join(unknown_names)
        raise RuntimeError(f"Unknown provider source(s): {unknown}. Supported sources: {supported}")
    if not names:
        raise RuntimeError("PROVIDER_SOURCES must include at least one provider source")
    return [provider_factories[name]() for name in names]


def _parse_provider_sources(provider_sources: str) -> list[str]:
    names: list[str] = []
    for source in provider_sources.split(","):
        name = source.strip().lower()
        if name and name not in names:
            names.append(name)
    return names


provider_manager = ProviderManager()
