from collections.abc import Callable
from datetime import date, timedelta
from time import monotonic
from typing import Any

from app.core.config import get_settings
from app.providers.akshare_provider import AkShareProvider
from app.providers.base import MarketDataProvider
from app.providers.cache import QUOTE_METHOD_PERIODS, MarketDataCache
from app.providers.finshare_provider import FinShareProvider
from app.providers.tushare_provider import TushareProvider


DAILY_BASIC_CACHE_LOOKBACK_DAYS = 45
PROVIDER_FAILURE_TTL_SECONDS = 60


class ProviderManager:
    def __init__(self, providers: list[MarketDataProvider] | None = None) -> None:
        self.providers = providers or [TushareProvider(), FinShareProvider(), AkShareProvider()]
        self.cache = MarketDataCache(get_settings().market_data_cache_path)
        self._provider_failure_cache: dict[tuple[str, str], tuple[float, str]] = {}

    def call(self, method_name: str, *args, **kwargs) -> dict[str, Any]:
        if method_name in QUOTE_METHOD_PERIODS:
            return self._call_cached_quotes(method_name, *args, **kwargs)
        if method_name == "get_stock_daily_basic":
            return self._call_cached_daily_basic(*args, **kwargs)

        return self._call_provider(method_name, *args, **kwargs)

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

        end_date = date.today()
        start_date = end_date - timedelta(days=DAILY_BASIC_CACHE_LOOKBACK_DAYS)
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


provider_manager = ProviderManager()
