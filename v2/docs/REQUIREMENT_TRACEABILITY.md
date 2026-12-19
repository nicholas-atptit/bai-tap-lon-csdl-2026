# Requirement traceability matrix — Database Management Systems assignment

Every row links one assignment requirement to the exact SQL object, application screen, automated
test and report section that satisfies it. Names and counts in this file were read from the
database and the test evidence; nothing here is claimed without a matching artefact.

Layers of the database (installed in this order):

| Layer | Script | Schema | What it adds |
|---|---|---|---|
| Core | `v2/sql/all_in_one.sql` | `dbo`, `stg` | 17 tables (16 business + 1 staging), 17 primary keys, 11 unique constraints, 21 FKs, 31 CHECKs, 15 defaults, 15 triggers, 6 views, 5 procedures, 6 functions, 3 roles |
| API layer | `v2/app/sql/10_api_layer.sql` | `api` | 7 views, 8 inline table-valued functions, 1 procedure; `ml_app_reader`, `ml_app_operator` |
| Workstation | `v2/app/sql/20_workstation_schema.sql`, `21_workstation_api.sql`, `22_workstation_seed.sql` | `app` | 10 tables (4 more FKs, 13 more CHECKs), 12 procedures, 3 table-valued functions, 14 views, 16 library queries, 30-ticker watchlist |

## 1. Mandatory assignment requirements

| Requirement | Evidence in this repository | Application screen | Test | Report |
|---|---|---|---|---|
| Application system | FastAPI service `v2/app/backend/marketlab_api` + React/TypeScript frontend `v2/app/frontend`, single-origin on `http://127.0.0.1:8000/` | all 22 screens (sidebar) | `APP-*`, `E2E-*`, `WS-*` | Section 20 |
| ≥ 6 genuine business tables | 16 tables in `dbo` (`v2/sql/01_create_tables.sql`): `Market`, `Industry`, `Stock`, `StockIndex`, `IndexMembership`, `Dataset`, `TradingDay`, `ImportBatch`, `ImportReject`, `DailyPrice`, `PriceCorrectionLog`, `ForecastModel`, `TargetDefinition`, `ModelRun`, `ForecastOrigin`, `Prediction` | Database explorer → `dbo` schema list | `DEP-*`, `INT-*`, `WS-16` | Section 5, 7 |
| Third normal form (3NF) | `v2/docs/NORMALIZATION_DESIGN.md` (functional dependencies per relation, no transitive dependency; deliberate denormalisation documented and rejected) | — | `DOCS-01` | Section 8, 9 |
| PK, FK, UNIQUE, NOT NULL, DEFAULT, CHECK | Core: 17 primary keys, 21 foreign keys, 11 unique constraints (e.g. `UQ_Dataset_Code`), 31 CHECKs, 15 defaults (`DF_Dataset_Rights`); the workstation layer adds 4 foreign keys and 13 CHECKs. NOT NULL is declared on every key and measure column | Database explorer → table → Columns / Constraints | `DEP-*`, `INT-*`, `WS-21` | Section 11 |
| ≥ 30 sample rows in main tables | `dbo.DailyPrice`: 534 synthetic observations (8 tickers × up to 42 sessions); `dbo.Stock`: 8; `dbo.TradingDay`: 126; `dbo.Prediction`: 482. Live VN30 dataset (separate): 21,314 observations over 30 tickers | Command center KPIs; Market data | `DEP-*`, `WS-46` | Section 10 |
| ≥ 10 business queries | 16 queries in `app.QueryLibrary` (W01–W16), each a single `SELECT`/`WITH` statement; plus the 30-query V2 bank in `v2/queries/query_bank_sql.py` | Query library | `WS-06` … `WS-11`, `QRY-*` | Section 12 |
| ≥ 3 stored procedures | Core: 5 — `dbo.usp_ImportDailyPrices`, `dbo.usp_InsertDailyPrice`, `dbo.usp_AddPrediction`, `dbo.usp_CorrectPrice`, `dbo.usp_RunModel`; API: `api.usp_CompareStocks`; workstation: 12 in `app` (`app.usp_RunLibraryQuery`, `app.usp_BrowseTable`, `app.usp_PreviewView`, `app.usp_EvaluateFunction`, `app.usp_IntegrityDemo`, `app.usp_EnsureMarket`, `app.usp_SetSyncSettings`, `app.usp_StartSyncRun`, `app.usp_FinishSyncRun`, `app.usp_Heartbeat`, `app.usp_IndexDemo`, `app.usp_PreviewImport`) | Stored procedures | `PROC-*`, `WS-31`, `WS-32` | Section 15 |
| ≥ 2 user-defined functions | Core scalar/table functions (`dbo.fn_CalculateReturn`, `dbo.fn_IndexMembersAsOf`, `dbo.fn_PredictionEvaluation`, `dbo.fn_ModelPerformance`, …); API: 8 inline TVFs; workstation: `app.fn_MarketInstruments`, `app.fn_PriceHistory`, `app.fn_MarketBreadth` | Functions | `PROC-*`, `WS-29` | Section 14 |
| ≥ 3 views | Core 6 (`dbo.vw_*`), API 7 (`api.vw_*`), workstation 14 (`app.vw_*`), e.g. `app.vw_Dashboard`, `app.vw_QueryLibrary`, `app.vw_SyncStatus`, `app.vw_ConstraintCatalog` | Reports & views | `WS-25` … `WS-28` | Section 13 |
| BEGIN TRAN / COMMIT / ROLLBACK | `app.usp_IntegrityDemo` executes PK/FK/UNIQUE/NOT NULL/CHECK/DEFAULT/COMMIT/ROLLBACK demonstrations; the commit case writes `app.TransactionDemoLog`, the rollback case discards its row; core transaction tests in `v2/tests/t_proc.py` | Integrity & transactions | `WS-33`, `WS-34`, `PROC-*` | Section 17 |
| Reproducible SQL scripts | `v2/sql/00`…`08` + `all_in_one.sql`; `v2/app/sql/10`, `20`, `21`, `22`; every script re-runnable; installation order guarded by extended properties `MarketLabApiLayer`, `MarketLabWorkstation` | `v2/app/Start-MarketLab.ps1` performs the preflight | `DEP-*`, `WS-01` | Section 19, Appendix A |
| README, PDF report, slides | `v2/README.md`, `v2/report/BAO_CAO_MarketLab_V2.pdf`, `v2/slides/TRINH_BAY_MarketLab_V2.pptx` (+ `.pdf`) | — | `DOCS-02`, `DOCS-08` | — |
| 10–15 minute live demonstration | `v2/docs/DEMO_GUIDE.md`, `v2/demo/MASTER_DEMO.sql`, `v2/demo/00_preflight` … `06_sql_complexity` | Synchronization, Query library, Integrity & transactions | `DEMO-*` | Section 22 |

## 2. Required SQL constructs in the query collection

All sixteen library queries live in `app.QueryLibrary` and run through `app.usp_RunLibraryQuery`
(allowlisted id + bound parameters; client SQL text is never accepted).

| Construct | Library query | Also in the V2 bank |
|---|---|---|
| SELECT | W01, W02 | Q01–Q30 |
| INNER JOIN | W01, W02, W04, W05, W09, W10, W14, W15 | Q03, Q07 |
| LEFT JOIN | W01, W04, W06, W11, W13 | Q05, Q18 |
| RIGHT JOIN | W06 (trading calendar anti-join) | Q18 |
| FULL OUTER JOIN | W11 (price keys ∪ forecast keys) | Q19 |
| GROUP BY | W03, W05, W08, W13, W15, W16 | Q09, Q12 |
| HAVING | W05 (`HAVING COUNT(*) >= @MinSessions`), W08 | Q09 |
| Scalar subquery | W06, W12, W13 | Q04 |
| Table subquery | W04, W07, W16 | Q11 |
| UNION | W11, W15 | Q22 |
| INTERSECT | W09 | Q23 |
| EXCEPT | W10 | Q24 |
| LIKE (with ESCAPE) | W01 | Q01 |
| BETWEEN | W03, W12 | Q08 |
| TOP / TOP PERCENT | W07 (`TOP (@Limit)`), W08 (`TOP (10) PERCENT`) | Q06 |

## 3. Mandatory workstation capabilities

| Capability | SQL / endpoint | Screen | Test |
|---|---|---|---|
| Genuine market-data ingestion | `v2/app/backend/marketlab_api/marketdata.py` → `dbo.usp_ImportDailyPrices` → `dbo.DailyPrice`; VNDIRECT public endpoint | Synchronization | `WS-12` … `WS-15`; live run recorded in `app.SyncRun` |
| Automatic synchronisation | `v2/app/backend/marketlab_api/worker.py` reads `app.vw_SyncStatus` and calls `app.usp_Heartbeat`; schedule stored in `app.SyncSettings` | Synchronization (heartbeat card) | `WS-14`, `WS-47` |
| Transactional import | two-step: `POST /v1/workstation/imports/preview` (`app.usp_PreviewImport` → `app.ImportPreview`) then `POST /v1/workstation/imports/confirm` (`dbo.usp_ImportDailyPrices`) | Import & export | `WS-37` … `WS-43` |
| Export | `POST /v1/workstation/export` (CSV, XLSX, JSON) over `app.usp_RunLibraryQuery` / `app.usp_PreviewView` / `app.usp_BrowseTable` | Export buttons on query, view and table screens | `WS-44`, `WS-45` |
| Database explorer | `app.vw_TableCatalog`, `app.vw_ColumnCatalog`, `app.vw_ConstraintCatalog`, `app.vw_IndexCatalog`, `app.vw_RelationshipCatalog`, `app.vw_ObjectCatalog`, `app.usp_BrowseTable` | Database explorer | `WS-16` … `WS-24` |
| Integrity demonstration | `app.usp_IntegrityDemo` | Integrity & transactions | `WS-33` … `WS-35` |
| Index measurement | `app.usp_IndexDemo` with `SET STATISTICS IO ON` | Index performance | `WS-36` |
| SQL provenance for every screen | `GET /v1/meta/sql-map` (44 entries, 89 objects) | SQL provenance panel on each screen; UI → SQL map | `WS-03`, `WS-04`, `WS-46` |

## 4. Error codes added by the workstation layer

| Code | Raised by | Meaning |
|---|---|---|
| 52901 | `20_workstation_schema.sql`, `21_workstation_api.sql` | Install order: API layer / schema layer missing |
| 53001–53022 | `app.*` procedures | Argument, allowlist, demo-case, sync-state and worker-status validation |
| 2627 / 547 / 515 | engine | Primary-key/unique, foreign-key/check, NOT NULL violations shown by `app.usp_IntegrityDemo` |

Documented in `v2/docs/ERROR_CODES.md`.
