# Local Data

This directory separates persistent local caches from disposable temporary files.

## `persistent/`

Stores local runtime data that should be treated as persistent. These files are
untracked because they are local, mutable, and can become large, but they should
not be deleted as part of routine cleanup.

Important files include:

- `persistent/market_data_cache.sqlite3`: cached K-line and daily basic market data used by all providers.
- `persistent/tushare_stock_basic_cache.json`: cached Tushare `stock_basic` data.
- `persistent/tushare_sw_industry_cache.json`: cached Tushare `index_member_all` Shenwan industry classification data.

Remove files in `persistent/` only when intentionally resetting local market data
caches.

## `tmp/`

Stores disposable temporary files, exports, and intermediate outputs. Files in
`tmp/` may be removed during cleanup.
