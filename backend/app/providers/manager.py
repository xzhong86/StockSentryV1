from collections.abc import Callable
from typing import Any

from app.providers.akshare_provider import AkShareProvider
from app.providers.base import MarketDataProvider
from app.providers.tushare_provider import TushareProvider


class ProviderManager:
    def __init__(self, providers: list[MarketDataProvider] | None = None) -> None:
        self.providers = providers or [TushareProvider(), AkShareProvider()]

    def call(self, method_name: str, *args, **kwargs) -> dict[str, Any]:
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
