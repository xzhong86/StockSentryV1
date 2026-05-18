from datetime import date, timedelta

from app.providers.cache import QUOTE_METHOD_PERIODS, MarketDataCache
from app.providers.manager import ProviderManager


def test_quote_cache_normalizes_and_reuses_vendor_records(tmp_path):
    cache = MarketDataCache(str(tmp_path / "market_cache.sqlite3"))

    records = [
        {
            "日期": "2026-05-08",
            "开盘": 10.0,
            "最高": 10.5,
            "最低": 9.8,
            "收盘": 10.2,
            "成交量": 1000,
            "成交额": 10200,
            "涨跌幅": 1.2,
        }
    ]
    stored = cache.store_quotes(
        ts_code="000001.SZ",
        period="daily",
        start_date=date(2026, 5, 1),
        end_date=date(2026, 5, 10),
        source="akshare",
        records=records,
    )

    cached = cache.get_quotes(
        ts_code="000001.SZ",
        period="daily",
        start_date=date(2026, 5, 1),
        end_date=date(2026, 5, 10),
    )

    assert stored == [
        {
            "ts_code": "000001.SZ",
            "trade_date": "20260508",
            "open": 10.0,
            "high": 10.5,
            "low": 9.8,
            "close": 10.2,
            "volume": 1000.0,
            "amount": 10200.0,
            "pct_chg": 1.2,
        }
    ]
    assert cached == [
        {
            **stored[0],
            "source": "akshare",
        }
    ]


def test_quote_cache_misses_uncovered_ranges(tmp_path):
    cache = MarketDataCache(str(tmp_path / "market_cache.sqlite3"))
    cache.store_quotes(
        ts_code="000001.SZ",
        period="daily",
        start_date=date(2026, 5, 1),
        end_date=date(2026, 5, 10),
        source="tushare",
        records=[
            {
                "trade_date": "20260508",
                "open": 10.0,
                "high": 10.5,
                "low": 9.8,
                "close": 10.2,
            }
        ],
    )

    cached = cache.get_quotes(
        ts_code="000001.SZ",
        period="daily",
        start_date=date(2026, 4, 1),
        end_date=date(2026, 5, 10),
    )

    assert cached is None


def test_weekly_quote_cache_reuses_fresh_fetch_within_same_week(tmp_path):
    cache = MarketDataCache(str(tmp_path / "market_cache.sqlite3"))
    today = date.today()
    cached_end = today - timedelta(days=1) if today.isoweekday() != 1 else today
    cache.store_quotes(
        ts_code="000001.SZ",
        period="weekly",
        start_date=date(2026, 1, 1),
        end_date=cached_end,
        source="tushare",
        records=[
            {
                "trade_date": "20260508",
                "open": 10.0,
                "high": 10.5,
                "low": 9.8,
                "close": 10.2,
            }
        ],
    )

    cached = cache.get_quotes(
        ts_code="000001.SZ",
        period="weekly",
        start_date=date(2026, 1, 1),
        end_date=today,
    )

    assert cached is not None


def test_monthly_quote_cache_reuses_fresh_fetch_within_same_month(tmp_path):
    cache = MarketDataCache(str(tmp_path / "market_cache.sqlite3"))
    today = date.today()
    cached_end = today - timedelta(days=1) if today.day != 1 else today
    cache.store_quotes(
        ts_code="000001.SZ",
        period="monthly",
        start_date=date(2020, 1, 1),
        end_date=cached_end,
        source="tushare",
        records=[
            {
                "trade_date": "20260430",
                "open": 10.0,
                "high": 10.5,
                "low": 9.8,
                "close": 10.2,
            }
        ],
    )

    cached = cache.get_quotes(
        ts_code="000001.SZ",
        period="monthly",
        start_date=date(2020, 1, 1),
        end_date=today,
    )

    assert cached is not None


def test_daily_basic_cache_normalizes_and_reuses_vendor_records(tmp_path):
    cache = MarketDataCache(str(tmp_path / "market_cache.sqlite3"))

    stored = cache.store_daily_basic(
        ts_codes=["000001.SZ"],
        start_date=date.today(),
        end_date=date.today(),
        source="tushare",
        records=[
            {
                "ts_code": "000001.SZ",
                "trade_date": date.today().strftime("%Y%m%d"),
                "close": 10.2,
                "pe_ttm": 5.1,
                "total_mv": 1000,
            }
        ],
    )
    cached = cache.get_daily_basic(
        ts_codes=["000001.SZ"],
        start_date=date.today(),
        end_date=date.today(),
    )

    assert stored == [
        {
            "ts_code": "000001.SZ",
            "trade_date": date.today().strftime("%Y%m%d"),
            "close": 10.2,
            "pe_ttm": 5.1,
            "total_mv": 1000,
        }
    ]
    assert cached == stored


def test_provider_manager_reuses_daily_basic_cache(tmp_path):
    class FakeProvider:
        name = "fake"

        def __init__(self):
            self.calls = 0

        def get_stock_daily_basic(self, ts_codes, trade_date=None):
            self.calls += 1
            return [
                {
                    "ts_code": ts_codes[0],
                    "trade_date": date.today().strftime("%Y%m%d"),
                    "close": 10.2,
                    "pe_ttm": 5.1,
                }
            ]

    provider = FakeProvider()
    manager = ProviderManager(providers=[provider])
    manager.cache = MarketDataCache(str(tmp_path / "market_cache.sqlite3"))

    first = manager.call("get_stock_daily_basic", ["000001.SZ"])
    second = manager.call("get_stock_daily_basic", ["000001.SZ"])

    assert provider.calls == 1
    assert first["source"] == "fake+cache"
    assert second["source"] == "cache"
    assert second["data"] == first["data"]


def test_provider_manager_skips_recent_provider_failure(tmp_path):
    class FailingProvider:
        name = "failing"

        def __init__(self):
            self.calls = 0

        def get_realtime_quotes(self, _ts_codes):
            self.calls += 1
            raise RuntimeError("not available")

    class FallbackProvider:
        name = "fallback"

        def get_realtime_quotes(self, _ts_codes):
            return [{"代码": "000001", "最新价": 10.0}]

    failing = FailingProvider()
    manager = ProviderManager(providers=[failing, FallbackProvider()])
    manager.cache = MarketDataCache(str(tmp_path / "market_cache.sqlite3"))

    first = manager.call("get_realtime_quotes", ["000001.SZ"])
    second = manager.call("get_realtime_quotes", ["000001.SZ"])

    assert failing.calls == 1
    assert first["source"] == "fallback"
    assert second["source"] == "fallback"
    assert second["errors"] == [{"source": "failing", "error": "not available"}]


def test_provider_manager_falls_back_after_empty_realtime_result(tmp_path):
    class EmptyProvider:
        name = "empty"

        def get_realtime_quotes(self, _ts_codes):
            return []

    class FallbackProvider:
        name = "fallback"

        def get_realtime_quotes(self, _ts_codes):
            return [{"代码": "000001", "最新价": 10.0}]

    manager = ProviderManager(providers=[EmptyProvider(), FallbackProvider()])
    manager.cache = MarketDataCache(str(tmp_path / "market_cache.sqlite3"))

    result = manager.call("get_realtime_quotes", ["000001.SZ"])

    assert result["source"] == "fallback"
    assert result["data"] == [{"代码": "000001", "最新价": 10.0}]
    assert result["errors"] == [{"source": "empty", "error": "returned no realtime records"}]


def test_quote_cache_supports_monthly_provider_method():
    assert QUOTE_METHOD_PERIODS["get_monthly_quotes"] == "monthly"
