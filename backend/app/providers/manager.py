from collections.abc import Callable
from datetime import date
from typing import Any

from app.core.config import get_settings
from app.providers.akshare_provider import AkShareProvider
from app.providers.base import MarketDataProvider
from app.providers.cache import QUOTE_METHOD_PERIODS, MarketDataCache
from app.providers.tushare_provider import TushareProvider


class ProviderManager:
    def __init__(self, providers: list[MarketDataProvider] | None = None) -> None:
        self.providers = providers or [TushareProvider(), AkShareProvider()]
        self.cache = MarketDataCache(get_settings().market_data_cache_path)

    def call(self, method_name: str, *args, **kwargs) -> dict[str, Any]:
        if method_name in QUOTE_METHOD_PERIODS:
            return self._call_cached_quotes(method_name, *args, **kwargs)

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

    def _call_provider(self, method_name: str, *args, **kwargs) -> dict[str, Any]:
        errors: list[dict[str, str]] = []
        for provider in self.providers:
            method: Callable[..., Any] = getattr(provider, method_name)
            try:
                return {
                    "source": provider.name,
                    "data": method(*args, **kwargs),
                    "errors": errors,
                }
            except Exception as exc:  # noqa: BLE001 - provider fallback should capture vendor failures
                errors.append({"source": provider.name, "error": str(exc)})
        raise RuntimeError(f"All providers failed for {method_name}: {errors}")


provider_manager = ProviderManager()
