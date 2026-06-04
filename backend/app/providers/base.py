from abc import ABC, abstractmethod
from datetime import date
from typing import Any


class MarketDataProvider(ABC):
    name: str

    @abstractmethod
    def get_stock_basic(self) -> list[dict[str, Any]]:
        raise NotImplementedError

    @abstractmethod
    def get_daily_quotes(
        self, ts_code: str, start_date: date | None = None, end_date: date | None = None
    ) -> list[dict[str, Any]]:
        raise NotImplementedError

    def get_weekly_quotes(
        self, ts_code: str, start_date: date | None = None, end_date: date | None = None
    ) -> list[dict[str, Any]]:
        raise NotImplementedError

    def get_monthly_quotes(
        self, ts_code: str, start_date: date | None = None, end_date: date | None = None
    ) -> list[dict[str, Any]]:
        raise NotImplementedError

    def get_realtime_quotes(self, ts_codes: list[str]) -> list[dict[str, Any]]:
        raise NotImplementedError

    def get_stock_daily_basic(
        self,
        ts_codes: list[str],
        trade_date: date | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[dict[str, Any]]:
        raise NotImplementedError

    def get_stock_financials(
        self, ts_code: str, start_date: date | None = None, end_date: date | None = None
    ) -> list[dict[str, Any]]:
        raise NotImplementedError

    def get_stock_industry_classification(self, ts_codes: list[str]) -> list[dict[str, Any]]:
        raise NotImplementedError

    def get_index_basic(self, ts_code: str) -> list[dict[str, Any]]:
        raise NotImplementedError

    def get_index_weekly_quotes(
        self, ts_code: str, start_date: date | None = None, end_date: date | None = None
    ) -> list[dict[str, Any]]:
        raise NotImplementedError

    def get_trade_calendar(self, start_date: date, end_date: date) -> list[dict[str, Any]]:
        raise NotImplementedError

    def get_company_announcements(self, ts_code: str) -> list[dict[str, Any]]:
        raise NotImplementedError


class NewsProvider(ABC):
    name: str

    @abstractmethod
    def get_stock_news(self, ts_code: str) -> list[dict[str, Any]]:
        raise NotImplementedError

    @abstractmethod
    def get_market_news(self) -> list[dict[str, Any]]:
        raise NotImplementedError
