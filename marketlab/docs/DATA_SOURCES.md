# Data sources, provenance and limits

| Source | Used for | Access |
|---|---|---|
| DNSE (Entrade) chart API `services.entrade.com.vn/chart-api/v2` | daily OHLCV of shares and indexes; trading calendar (dates on which an index traded) | public, no key |
| VNDIRECT `api-finfo.vndirect.com.vn/v4` | company reference data, ICB industries, VN30 and HNX30 members; cross-check of the latest close | public, no key |
| HOSE disclosure | the VN30 list published for review period 1/2026 (recorded 2026-01-21) | public document |
| USER_UPLOAD | rows a user imports from a CSV or XLSX file | local |

* Prices are **provider-adjusted**, in thousand VND per share. Adjusted history can be restated after a corporate
  action; a restated bar is queued in `ops.PriceRevision` and replaces the stored one only after review.
* Index values come from DNSE; VNDIRECT's unadjusted close is used only as a sanity comparison.
* The database records the source of every row: `DailyPrice -> ImportBatch -> Dataset -> DataSource`.
* The DNSE realtime API (key required) is not used. Nothing here is real time.
* **Redistribution rights are not established** for any provider data. It is stored for local academic use. Do not
  publish `deliverables/sql/02_populate_genuine_data.sql`, database backups or exported data. The file is generated
  locally by `scripts/bootstrap_real_data.py`, which retrieves the same rows from the public endpoints; Git never
  carries the rows themselves.
* Nothing is synthesised. If a provider is unavailable, stored data stays and the interface shows its date.
  Test fixtures exist only inside disposable `MarketLab_t_*` databases.

Known gaps: a share that was suspended has no bar for those sessions (listed under Data quality > coverage);
membership history is limited to the recorded snapshots; corporate actions themselves are not stored.
