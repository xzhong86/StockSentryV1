from datetime import date

from app.providers.cache import QUOTE_METHOD_PERIODS, MarketDataCache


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


def test_quote_cache_supports_monthly_provider_method():
    assert QUOTE_METHOD_PERIODS["get_monthly_quotes"] == "monthly"
