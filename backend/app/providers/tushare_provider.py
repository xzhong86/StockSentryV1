import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.core.runtime_config import get_tushare_rt_k_enabled
from app.providers.base import MarketDataProvider

STOCK_BASIC_FIELDS = ",".join(
    [
        "ts_code",
        "symbol",
        "name",
        "area",
        "industry",
        "fullname",
        "enname",
        "cnspell",
        "market",
        "exchange",
        "curr_type",
        "list_status",
        "list_date",
        "delist_date",
        "is_hs",
        "act_name",
        "act_ent_type",
    ]
)

DAILY_BASIC_FIELDS = ",".join(
    [
        "ts_code",
        "trade_date",
        "close",
        "turnover_rate",
        "volume_ratio",
        "pe",
        "pe_ttm",
        "pb",
        "ps",
        "ps_ttm",
        "dv_ratio",
        "dv_ttm",
        "total_share",
        "float_share",
        "free_share",
        "total_mv",
        "circ_mv",
    ]
)

INCOME_FIELDS = ",".join(
    [
        "ts_code",
        "ann_date",
        "f_ann_date",
        "end_date",
        "report_type",
        "comp_type",
        "total_revenue",
        "revenue",
        "n_income_attr_p",
        "basic_eps",
    ]
)

CASHFLOW_FIELDS = ",".join(
    [
        "ts_code",
        "ann_date",
        "f_ann_date",
        "end_date",
        "report_type",
        "comp_type",
        "n_cashflow_act",
        "free_cashflow",
    ]
)

BALANCESHEET_FIELDS = ",".join(
    [
        "ts_code",
        "ann_date",
        "f_ann_date",
        "end_date",
        "report_type",
        "comp_type",
        "total_assets",
        "total_liab",
        "money_cap",
        "total_hldr_eqy_exc_min_int",
    ]
)

FINA_INDICATOR_FIELDS = ",".join(
    [
        "ts_code",
        "ann_date",
        "end_date",
        "grossprofit_margin",
        "netprofit_margin",
        "roe",
        "debt_to_assets",
        "q_gr_yoy",
        "q_sales_yoy",
        "q_profit_yoy",
        "q_netprofit_yoy",
    ]
)

SW_INDUSTRY_FIELDS = ",".join(
    [
        "l1_code",
        "l1_name",
        "l2_code",
        "l2_name",
        "l3_code",
        "l3_name",
        "ts_code",
    ]
)

INDEX_BASIC_FIELDS = ",".join(
    [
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
        "weight_rule",
        "desc",
        "exp_date",
    ]
)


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

            self._pro = ts.pro_api(self._settings.tushare_token)
        return self._pro

    def get_stock_basic(self) -> list[dict[str, Any]]:
        cached = self._read_stock_basic_cache(fresh_only=True)
        if cached is not None:
            return cached

        try:
            records = self._fetch_stock_basic_from_api()
        except Exception:
            cached = self._read_stock_basic_cache(fresh_only=False)
            if cached is not None:
                return cached
            raise

        self._write_stock_basic_cache(records)
        return records

    def get_stock_industry_classification(self, ts_codes: list[str]) -> list[dict[str, Any]]:
        normalized_codes = _normalize_ts_codes(ts_codes)
        if not normalized_codes:
            return []

        cached = self._read_sw_industry_cache(fresh_only=True)
        cached_index = _index_records_by_ts_code(cached or [])
        missing_codes = [ts_code for ts_code in normalized_codes if ts_code not in cached_index]
        if not missing_codes:
            return [cached_index[ts_code] for ts_code in normalized_codes]

        try:
            records = self._fetch_sw_industry_from_api(missing_codes)
        except Exception:
            stale_cached = self._read_sw_industry_cache(fresh_only=False)
            stale_index = _index_records_by_ts_code(stale_cached or [])
            if stale_index:
                return [
                    stale_index[ts_code]
                    for ts_code in normalized_codes
                    if ts_code in stale_index
                ]
            raise

        merged_index = {**cached_index, **_index_records_by_ts_code(records)}
        self._write_sw_industry_cache(list(merged_index.values()))
        return [
            merged_index[ts_code]
            for ts_code in normalized_codes
            if ts_code in merged_index
        ]

    def get_index_basic(self, ts_code: str) -> list[dict[str, Any]]:
        normalized_code = ts_code.strip().upper()
        if not normalized_code:
            return []

        frame = self.pro.index_basic(
            market="SW",
            fields=INDEX_BASIC_FIELDS,
        )
        frame = frame.where(frame.notna(), None)
        records = [_clean_record(record) for record in frame.to_dict("records")]
        return [
            record
            for record in records
            if str(record.get("ts_code") or "").strip().upper() == normalized_code
        ]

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

    def get_index_weekly_quotes(
        self, ts_code: str, start_date: date | None = None, end_date: date | None = None
    ) -> list[dict[str, Any]]:
        frame = self.pro.index_weekly(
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

    def get_realtime_quotes(self, ts_codes: list[str]) -> list[dict[str, Any]]:
        if not get_tushare_rt_k_enabled(self._settings.tushare_rt_k_enabled):
            raise NotImplementedError(
                "Tushare rt_k realtime quote permission is disabled; "
                "set TUSHARE_RT_K_ENABLED=true to enable"
            )
        if not ts_codes:
            return []

        frame = self.pro.rt_k(ts_code=",".join(_normalize_rt_k_codes(ts_codes)))
        frame = frame.where(frame.notna(), None)
        return [_clean_record(record) for record in frame.to_dict("records")]

    def get_stock_daily_basic(
        self,
        ts_codes: list[str],
        trade_date: date | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[dict[str, Any]]:
        records: list[dict[str, Any]] = []
        range_end_date = end_date or date.today()
        range_start_date = start_date or (range_end_date - timedelta(days=45))
        for ts_code in ts_codes:
            frame = self.pro.daily_basic(
                ts_code=ts_code,
                trade_date=_fmt_date(trade_date),
                start_date=None if trade_date else _fmt_date(range_start_date),
                end_date=None if trade_date else _fmt_date(range_end_date),
                fields=DAILY_BASIC_FIELDS,
            )
            frame = frame.where(frame.notna(), None)
            records.extend(_clean_record(record) for record in frame.to_dict("records"))
        return records

    def get_stock_financials(
        self, ts_code: str, start_date: date | None = None, end_date: date | None = None
    ) -> list[dict[str, Any]]:
        records_by_period: dict[str, dict[str, Any]] = {}
        for frame in (
            self.pro.income(
                ts_code=ts_code,
                start_date=_fmt_date(start_date),
                end_date=_fmt_date(end_date),
                fields=INCOME_FIELDS,
            ),
            self.pro.cashflow(
                ts_code=ts_code,
                start_date=_fmt_date(start_date),
                end_date=_fmt_date(end_date),
                fields=CASHFLOW_FIELDS,
            ),
            self.pro.balancesheet(
                ts_code=ts_code,
                start_date=_fmt_date(start_date),
                end_date=_fmt_date(end_date),
                fields=BALANCESHEET_FIELDS,
            ),
            self.pro.fina_indicator(
                ts_code=ts_code,
                start_date=_fmt_date(start_date),
                end_date=_fmt_date(end_date),
                fields=FINA_INDICATOR_FIELDS,
            ),
        ):
            frame = frame.where(frame.notna(), None)
            for record in frame.to_dict("records"):
                cleaned = _clean_record(record)
                period = str(cleaned.get("end_date") or "").strip()
                if not period:
                    continue
                existing = records_by_period.get(period, {})
                records_by_period[period] = {**existing, **cleaned, "ts_code": ts_code}

        return [records_by_period[period] for period in sorted(records_by_period)]

    def get_trade_calendar(self, start_date: date, end_date: date) -> list[dict[str, Any]]:
        frame = self.pro.trade_cal(
            exchange="SSE",
            start_date=_fmt_date(start_date),
            end_date=_fmt_date(end_date),
            fields="exchange,cal_date,is_open,pretrade_date",
        )
        return frame.to_dict("records")

    def get_company_announcements(self, ts_code: str) -> list[dict[str, Any]]:
        frame = self.pro.anns(ts_code=ts_code)
        return frame.to_dict("records")

    def _fetch_stock_basic_from_api(self) -> list[dict[str, Any]]:
        frame = self.pro.stock_basic(
            exchange="",
            list_status="L",
            fields=STOCK_BASIC_FIELDS,
        )
        frame = frame.where(frame.notna(), None)
        return [_clean_record(record) for record in frame.to_dict("records")]

    def _fetch_sw_industry_from_api(self, ts_codes: list[str]) -> list[dict[str, Any]]:
        records: list[dict[str, Any]] = []
        for ts_code in ts_codes:
            frame = self.pro.index_member_all(
                ts_code=ts_code,
                is_new="Y",
                fields=SW_INDUSTRY_FIELDS,
            )
            frame = frame.where(frame.notna(), None)
            records.extend(_clean_record(record) for record in frame.to_dict("records"))
        return records

    def _read_stock_basic_cache(self, fresh_only: bool) -> list[dict[str, Any]] | None:
        path = Path(self._settings.tushare_stock_basic_cache_path)
        if not path.exists():
            return None

        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            fetched_at = datetime.fromisoformat(payload["fetched_at"])
            records = payload["records"]
        except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError):
            return None

        if fresh_only and datetime.now(UTC) - fetched_at > self._stock_basic_cache_ttl:
            return None
        if not isinstance(records, list):
            return None
        return records

    def _write_stock_basic_cache(self, records: list[dict[str, Any]]) -> None:
        path = Path(self._settings.tushare_stock_basic_cache_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "records": records,
        }
        temp_path = path.with_suffix(f"{path.suffix}.tmp")
        temp_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        temp_path.replace(path)

    def _read_sw_industry_cache(self, fresh_only: bool) -> list[dict[str, Any]] | None:
        path = Path(self._settings.tushare_sw_industry_cache_path)
        if not path.exists():
            return None

        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            fetched_at = datetime.fromisoformat(payload["fetched_at"])
            records = payload["records"]
        except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError):
            return None

        if fresh_only and datetime.now(UTC) - fetched_at > self._stock_basic_cache_ttl:
            return None
        if not isinstance(records, list):
            return None
        return records

    def _write_sw_industry_cache(self, records: list[dict[str, Any]]) -> None:
        path = Path(self._settings.tushare_sw_industry_cache_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "records": records,
        }
        temp_path = path.with_suffix(f"{path.suffix}.tmp")
        temp_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        temp_path.replace(path)

    @property
    def _stock_basic_cache_ttl(self) -> timedelta:
        return timedelta(hours=self._settings.tushare_stock_basic_cache_ttl_hours)


def _clean_record(record: dict[str, Any]) -> dict[str, Any]:
    return {key: _clean_value(value) for key, value in record.items()}


def _normalize_rt_k_codes(ts_codes: list[str]) -> list[str]:
    return [ts_code.strip().upper() for ts_code in ts_codes if ts_code.strip()]


def _normalize_ts_codes(ts_codes: list[str]) -> list[str]:
    normalized: list[str] = []
    for ts_code in ts_codes:
        code = ts_code.strip().upper()
        if code and code not in normalized:
            normalized.append(code)
    return normalized


def _index_records_by_ts_code(records: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    for record in records:
        ts_code = record.get("ts_code")
        if isinstance(ts_code, str) and ts_code.strip():
            index[ts_code.strip().upper()] = record
    return index


def _clean_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, float) and value != value:
        return None
    if isinstance(value, (str, int, float, bool)):
        return value
    return str(value)
