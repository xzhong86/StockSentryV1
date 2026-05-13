import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.providers.tushare_provider import DAILY_BASIC_FIELDS, STOCK_BASIC_FIELDS, TushareProvider


def _provider_with_cache(path, ttl_hours=24):
    provider = TushareProvider.__new__(TushareProvider)
    provider._settings = SimpleNamespace(
        tushare_token="token",
        tushare_stock_basic_cache_path=str(path),
        tushare_stock_basic_cache_ttl_hours=ttl_hours,
    )
    provider._pro = None
    return provider


def _write_cache(path, fetched_at: datetime, records: list[dict]):
    path.write_text(
        json.dumps(
            {
                "fetched_at": fetched_at.isoformat(timespec="seconds"),
                "records": records,
            }
        ),
        encoding="utf-8",
    )


def test_stock_basic_uses_fresh_cache_without_api_call(tmp_path):
    cache_path = tmp_path / "stock_basic.json"
    records = [{"ts_code": "000001.SZ", "industry": "银行"}]
    _write_cache(cache_path, datetime.now(UTC), records)
    provider = _provider_with_cache(cache_path)

    def fail_api_call():
        raise AssertionError("fresh cache should avoid stock_basic API call")

    provider._fetch_stock_basic_from_api = fail_api_call

    assert provider.get_stock_basic() == records


def test_stock_basic_falls_back_to_stale_cache_when_api_fails(tmp_path):
    cache_path = tmp_path / "stock_basic.json"
    records = [{"ts_code": "000001.SZ", "industry": "银行"}]
    _write_cache(cache_path, datetime.now(UTC) - timedelta(days=2), records)
    provider = _provider_with_cache(cache_path)

    def fail_api_call():
        raise RuntimeError("rate limited")

    provider._fetch_stock_basic_from_api = fail_api_call

    assert provider.get_stock_basic() == records


def test_stock_basic_requests_extended_fields():
    for field in {
        "fullname",
        "enname",
        "cnspell",
        "exchange",
        "curr_type",
        "list_status",
        "delist_date",
        "is_hs",
        "act_name",
        "act_ent_type",
    }:
        assert field in STOCK_BASIC_FIELDS


def test_daily_basic_requests_core_snapshot_fields():
    for field in {
        "close",
        "pe_ttm",
        "pb",
        "ps_ttm",
        "dv_ttm",
        "total_share",
        "total_mv",
    }:
        assert field in DAILY_BASIC_FIELDS


def test_realtime_quotes_is_disabled_without_rt_k_permission(tmp_path):
    provider = _provider_with_cache(tmp_path / "stock_basic.json")

    with pytest.raises(NotImplementedError, match="rt_k"):
        provider.get_realtime_quotes(["000001.SZ"])
