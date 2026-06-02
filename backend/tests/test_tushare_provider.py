import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.providers.tushare_provider import (
    BALANCESHEET_FIELDS,
    CASHFLOW_FIELDS,
    DAILY_BASIC_FIELDS,
    FINA_INDICATOR_FIELDS,
    INCOME_FIELDS,
    INDEX_BASIC_FIELDS,
    STOCK_BASIC_FIELDS,
    SW_INDUSTRY_FIELDS,
    TushareProvider,
)


def _provider_with_cache(path, ttl_hours=24):
    provider = TushareProvider.__new__(TushareProvider)
    provider._settings = SimpleNamespace(
        tushare_token="token",
        tushare_stock_basic_cache_path=str(path),
        tushare_sw_industry_cache_path=str(path.with_name("sw_industry.json")),
        tushare_stock_basic_cache_ttl_hours=ttl_hours,
        tushare_rt_k_enabled=False,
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


def test_financial_requests_core_statement_fields():
    for field in {"total_revenue", "revenue", "n_income_attr_p", "basic_eps"}:
        assert field in INCOME_FIELDS
    for field in {"n_cashflow_act", "free_cashflow"}:
        assert field in CASHFLOW_FIELDS
    for field in {"total_assets", "total_liab", "money_cap"}:
        assert field in BALANCESHEET_FIELDS
    for field in {"grossprofit_margin", "netprofit_margin", "roe", "debt_to_assets"}:
        assert field in FINA_INDICATOR_FIELDS


def test_sw_industry_requests_classification_fields():
    for field in {
        "l1_code",
        "l1_name",
        "l2_code",
        "l2_name",
        "l3_code",
        "l3_name",
        "ts_code",
    }:
        assert field in SW_INDUSTRY_FIELDS


def test_index_basic_requests_sw_index_fields():
    for field in {
        "ts_code",
        "name",
        "fullname",
        "market",
        "publisher",
        "index_type",
        "category",
        "base_date",
        "base_point",
        "list_date",
    }:
        assert field in INDEX_BASIC_FIELDS


def test_index_basic_filters_requested_sw_code(tmp_path):
    class FakeFrame:
        def notna(self):
            return True

        def where(self, *_args, **_kwargs):
            return self

        def to_dict(self, _orient):
            return [
                {"ts_code": "801001.SI", "name": "申万一级"},
                {"ts_code": "851911.SI", "name": "股份制银行"},
            ]

    class FakePro:
        def __init__(self):
            self.calls = []

        def index_basic(self, **kwargs):
            self.calls.append(kwargs)
            return FakeFrame()

    provider = _provider_with_cache(tmp_path / "stock_basic.json")
    provider._pro = FakePro()

    assert provider.get_index_basic("851911.SI") == [
        {"ts_code": "851911.SI", "name": "股份制银行"}
    ]
    assert provider._pro.calls == [{"market": "SW", "fields": INDEX_BASIC_FIELDS}]


def test_sw_industry_uses_fresh_cache_for_all_requested_codes(tmp_path):
    cache_path = tmp_path / "sw_industry.json"
    _write_cache(
        cache_path,
        datetime.now(UTC),
        [
            {
                "ts_code": "000001.SZ",
                "l1_name": "银行",
                "l2_name": "股份制银行",
                "l3_name": "股份制银行",
            }
        ],
    )
    provider = _provider_with_cache(tmp_path / "stock_basic.json")
    provider._settings.tushare_sw_industry_cache_path = str(cache_path)

    def fail_api_call(_ts_codes):
        raise AssertionError("fresh cache should avoid index_member_all API call")

    provider._fetch_sw_industry_from_api = fail_api_call

    assert provider.get_stock_industry_classification(["000001.SZ"]) == [
        {
            "ts_code": "000001.SZ",
            "l1_name": "银行",
            "l2_name": "股份制银行",
            "l3_name": "股份制银行",
        }
    ]


def test_sw_industry_fetches_missing_codes_and_merges_cache(tmp_path):
    cache_path = tmp_path / "sw_industry.json"
    _write_cache(
        cache_path,
        datetime.now(UTC),
        [{"ts_code": "000001.SZ", "l1_name": "银行"}],
    )
    provider = _provider_with_cache(tmp_path / "stock_basic.json")
    provider._settings.tushare_sw_industry_cache_path = str(cache_path)
    requested_codes = []

    def fetch_api_call(ts_codes):
        requested_codes.extend(ts_codes)
        return [{"ts_code": "000002.SZ", "l1_name": "房地产"}]

    provider._fetch_sw_industry_from_api = fetch_api_call

    assert provider.get_stock_industry_classification(["000001.SZ", "000002.SZ"]) == [
        {"ts_code": "000001.SZ", "l1_name": "银行"},
        {"ts_code": "000002.SZ", "l1_name": "房地产"},
    ]
    assert requested_codes == ["000002.SZ"]


def test_realtime_quotes_is_disabled_without_rt_k_permission(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "app.providers.tushare_provider.get_tushare_rt_k_enabled",
        lambda default=False: default,
    )
    provider = _provider_with_cache(tmp_path / "stock_basic.json")

    with pytest.raises(NotImplementedError, match="rt_k"):
        provider.get_realtime_quotes(["000001.SZ"])


def test_realtime_quotes_uses_rt_k_when_enabled(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "app.providers.tushare_provider.get_tushare_rt_k_enabled",
        lambda default=False: default,
    )

    class FakeFrame:
        def __init__(self, records):
            self.records = records

        def notna(self):
            return self

        def where(self, *_args, **_kwargs):
            return self

        def to_dict(self, orient):
            assert orient == "records"
            return self.records

    requested = []
    provider = _provider_with_cache(tmp_path / "stock_basic.json")
    provider._settings.tushare_rt_k_enabled = True
    provider._pro = SimpleNamespace(
        rt_k=lambda ts_code: requested.append(ts_code)
        or FakeFrame(
            [
                {
                    "ts_code": "000001.SZ",
                    "name": "平安银行",
                    "pre_close": 12.0,
                    "close": 12.34,
                    "vol": 123456,
                    "amount": 9876543,
                }
            ]
        )
    )

    records = provider.get_realtime_quotes(["000001.sz", " 600000.SH "])

    assert requested == ["000001.SZ,600000.SH"]
    assert records == [
        {
            "ts_code": "000001.SZ",
            "name": "平安银行",
            "pre_close": 12.0,
            "close": 12.34,
            "vol": 123456,
            "amount": 9876543,
        }
    ]
