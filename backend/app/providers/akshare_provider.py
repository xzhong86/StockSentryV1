from datetime import date
from typing import Any

from app.providers.base import MarketDataProvider


class AkShareProvider(MarketDataProvider):
    name = "akshare"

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
        import akshare as ak

        frame = ak.stock_zh_a_spot_em()
        symbols = {code.split(".")[0] for code in ts_codes}
        if "代码" in frame.columns:
            frame = frame[frame["代码"].isin(symbols)]
        return frame.to_dict("records")

    def get_stock_daily_basic(
        self, ts_codes: list[str], trade_date: date | None = None
    ) -> list[dict[str, Any]]:
        raise NotImplementedError("AkShare daily basic adapter is not configured yet")

    def get_trade_calendar(self, start_date: date, end_date: date) -> list[dict[str, Any]]:
        import akshare as ak

        frame = ak.tool_trade_date_hist_sina()
        return frame.to_dict("records")

    def get_company_announcements(self, ts_code: str) -> list[dict[str, Any]]:
        raise NotImplementedError("AkShare announcement adapter is not configured yet")
