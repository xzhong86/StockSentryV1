from datetime import UTC, date, datetime, timedelta

from app.providers.cache import QUOTE_METHOD_PERIODS, MarketDataCache
from app.providers.manager import ProviderManager, _parse_provider_sources


def _enable_realtime_cache(monkeypatch):
    monkeypatch.setattr(
        "app.providers.manager.get_realtime_quote_cache_enabled",
        lambda default=True: True,
    )


def test_provider_sources_parse_order_and_deduplicate():
    assert _parse_provider_sources("tushare, akshare, finshare, akshare") == [
        "tushare",
        "akshare",
        "finshare",
    ]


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


def test_provider_manager_caches_index_weekly_quotes(tmp_path):
    class FakeProvider:
        name = "fake"

        def __init__(self):
            self.calls = 0

        def get_index_weekly_quotes(self, ts_code, start_date=None, end_date=None):
            self.calls += 1
            return [
                {
                    "ts_code": ts_code,
                    "trade_date": start_date.strftime("%Y%m%d"),
                    "open": 1000,
                    "high": 1010,
                    "low": 990,
                    "close": 1005,
                }
            ]

    provider = FakeProvider()
    manager = ProviderManager(providers=[provider])
    manager.cache = MarketDataCache(str(tmp_path / "market_cache.sqlite3"))

    first = manager.call(
        "get_index_weekly_quotes",
        "851911.SI",
        start_date=date(2026, 1, 1),
        end_date=date(2026, 5, 29),
    )
    second = manager.call(
        "get_index_weekly_quotes",
        "851911.SI",
        start_date=date(2026, 1, 1),
        end_date=date(2026, 5, 29),
    )

    assert QUOTE_METHOD_PERIODS["get_index_weekly_quotes"] == "weekly"
    assert provider.calls == 1
    assert first["source"] == "fake+cache"
    assert second["source"] == "cache"
    assert second["data"] == [{**first["data"][0], "source": "fake"}]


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


def test_financial_cache_normalizes_and_reuses_vendor_records(tmp_path):
    cache = MarketDataCache(str(tmp_path / "market_data.sqlite3"))
    stored = cache.store_financials(
        ts_code="000001.SZ",
        start_date=date(2023, 1, 1),
        end_date=date(2026, 12, 31),
        source="tushare",
        records=[
            {
                "ts_code": "000001.SZ",
                "end_date": "20240331",
                "total_revenue": 100,
                "n_income_attr_p": 20,
            }
        ],
    )

    cached = cache.get_financials("000001.SZ", date(2023, 1, 1), date(2026, 12, 31))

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


def test_provider_manager_skips_recent_provider_failure(tmp_path, monkeypatch):
    _enable_realtime_cache(monkeypatch)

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
    assert second["source"] == "cache"
    assert second["errors"] == []


def test_provider_manager_falls_back_after_empty_realtime_result(tmp_path, monkeypatch):
    _enable_realtime_cache(monkeypatch)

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


def test_provider_manager_realtime_cache_fetches_only_missing_symbols(tmp_path, monkeypatch):
    _enable_realtime_cache(monkeypatch)

    class RealtimeProvider:
        name = "realtime"

        def __init__(self):
            self.calls = []

        def get_realtime_quotes(self, ts_codes):
            self.calls.append(ts_codes)
            return [
                {"代码": ts_code.split(".", 1)[0], "最新价": 10.0 + index}
                for index, ts_code in enumerate(ts_codes)
            ]

    provider = RealtimeProvider()
    manager = ProviderManager(providers=[provider])
    manager.cache = MarketDataCache(str(tmp_path / "market_cache.sqlite3"))
    manager._realtime_quote_ttl_seconds = lambda: 300

    first = manager.call("get_realtime_quotes", ["000001.SZ"])
    second = manager.call("get_realtime_quotes", ["000001.SZ", "000002.SZ"])

    assert provider.calls == [["000001.SZ"], ["000002.SZ"]]
    assert first["source"] == "realtime"
    assert second["source"] == "cache+realtime"
    assert {record["代码"] for record in second["data"]} == {"000001", "000002"}


def test_realtime_cache_matches_sina_prefixed_symbols(tmp_path):
    cache = MarketDataCache(str(tmp_path / "market_cache.sqlite3"))

    stored = cache.store_realtime_quotes(
        ["000001.SZ", "600000.SH"],
        "akshare",
        [
            {"代码": "sz000001", "最新价": 10.0},
            {"代码": "sh600000", "最新价": 20.0},
        ],
    )

    cached, missing = cache.get_realtime_quotes(["000001.SZ", "600000.SH"], timedelta(minutes=5))

    assert stored == [
        {"代码": "sz000001", "最新价": 10.0},
        {"代码": "sh600000", "最新价": 20.0},
    ]
    assert cached == [
        {"代码": "sz000001", "最新价": 10.0, "source": "akshare"},
        {"代码": "sh600000", "最新价": 20.0, "source": "akshare"},
    ]
    assert missing == []


def test_provider_manager_can_disable_realtime_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "app.providers.manager.get_realtime_quote_cache_enabled",
        lambda default=True: False,
    )

    class RealtimeProvider:
        name = "realtime"

        def __init__(self):
            self.calls = 0

        def get_realtime_quotes(self, ts_codes):
            self.calls += 1
            return [{"代码": ts_codes[0].split(".", 1)[0], "最新价": 10.0 + self.calls}]

    provider = RealtimeProvider()
    manager = ProviderManager(providers=[provider])
    manager.cache = MarketDataCache(str(tmp_path / "market_cache.sqlite3"))

    first = manager.call("get_realtime_quotes", ["000001.SZ"])
    second = manager.call("get_realtime_quotes", ["000001.SZ"])

    assert provider.calls == 2
    assert first["source"] == "realtime"
    assert second["source"] == "realtime"
    assert first["data"][0]["最新价"] == 11.0
    assert second["data"][0]["最新价"] == 12.0


def test_quote_cache_supports_monthly_provider_method():
    assert QUOTE_METHOD_PERIODS["get_monthly_quotes"] == "monthly"


def test_provider_manager_detects_a_share_trading_time(tmp_path):
    class CalendarProvider:
        name = "calendar"

        def get_trade_calendar(self, _start_date, _end_date):
            return [{"cal_date": "20260519", "is_open": 1}]

    manager = ProviderManager(providers=[CalendarProvider()])
    manager.cache = MarketDataCache(str(tmp_path / "market_cache.sqlite3"))

    status = manager.is_trading_time(datetime(2026, 5, 19, 2, 0, tzinfo=UTC))

    assert status.is_trading_day is True
    assert status.is_trading_time is True
    assert status.source == "calendar"


def test_provider_manager_rejects_lunch_break_and_closed_day(tmp_path):
    class CalendarProvider:
        name = "calendar"

        def get_trade_calendar(self, start_date, _end_date):
            return [{"cal_date": start_date.strftime("%Y%m%d"), "is_open": 0}]

    manager = ProviderManager(providers=[CalendarProvider()])
    manager.cache = MarketDataCache(str(tmp_path / "market_cache.sqlite3"))

    closed_status = manager.is_trading_time(datetime(2026, 5, 23, 10, 0))

    assert closed_status.is_trading_day is False
    assert closed_status.is_trading_time is False

    class OpenCalendarProvider:
        name = "open_calendar"

        def get_trade_calendar(self, start_date, _end_date):
            return [{"cal_date": start_date.strftime("%Y%m%d"), "is_open": 1}]

    manager = ProviderManager(providers=[OpenCalendarProvider()])
    manager.cache = MarketDataCache(str(tmp_path / "market_cache.sqlite3"))

    lunch_status = manager.is_trading_time(datetime(2026, 5, 19, 12, 0))

    assert lunch_status.is_trading_day is True
    assert lunch_status.is_trading_time is False
