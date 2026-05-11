from datetime import date
from typing import Any

from app.core.config import get_settings
from app.providers.base import MarketDataProvider


def _fmt_date(value: date | None) -> str | None:
    return value.strftime("%Y%m%d") if value else None


class TushareProvider(MarketDataProvider):
    name = "tushare"

    def __init__(self) -> None:
        self._settings = get_settings()
        self._pro = None

    @property
    def pro(self):
        if not self._settings.tushare_token:
            raise RuntimeError("TUSHARE_TOKEN is not configured")
        if self._pro is None:
            import tushare as ts

            ts.set_token(self._settings.tushare_token)
            self._pro = ts.pro_api()
        return self._pro

    def get_stock_basic(self) -> list[dict[str, Any]]:
        frame = self.pro.stock_basic(
            exchange="",
            list_status="L",
            fields="ts_code,symbol,name,area,industry,market,list_date",
        )
        return frame.to_dict("records")

    def get_daily_quotes(
        self, ts_code: str, start_date: date | None = None, end_date: date | None = None
    ) -> list[dict[str, Any]]:
        frame = self.pro.daily(
            ts_code=ts_code,
            start_date=_fmt_date(start_date),
            end_date=_fmt_date(end_date),
        )
        return frame.to_dict("records")

    def get_weekly_quotes(
        self, ts_code: str, start_date: date | None = None, end_date: date | None = None
    ) -> list[dict[str, Any]]:
        frame = self.pro.weekly(
            ts_code=ts_code,
            start_date=_fmt_date(start_date),
            end_date=_fmt_date(end_date),
        )
        return frame.to_dict("records")

    def get_monthly_quotes(
        self, ts_code: str, start_date: date | None = None, end_date: date | None = None
    ) -> list[dict[str, Any]]:
        frame = self.pro.monthly(
            ts_code=ts_code,
            start_date=_fmt_date(start_date),
            end_date=_fmt_date(end_date),
        )
        return frame.to_dict("records")

    def get_trade_calendar(self, start_date: date, end_date: date) -> list[dict[str, Any]]:
        frame = self.pro.trade_cal(
            exchange="SSE",
            start_date=_fmt_date(start_date),
            end_date=_fmt_date(end_date),
        )
        return frame.to_dict("records")

    def get_company_announcements(self, ts_code: str) -> list[dict[str, Any]]:
        frame = self.pro.anns(ts_code=ts_code)
        return frame.to_dict("records")
