"""UI function -> HTTP endpoint -> SQL object registry (served at GET /v1/meta/sql-map and checked against the live database by the tests).
`objects` = the SQL objects the endpoint calls directly; `core` = the verified V2 objects they build on (for the defence: where the logic really lives)."""
from __future__ import annotations

SQL_MAP: list[dict] = [
 {
  "id": "overview",
  "screen": "Tong quan",
  "method": "GET",
  "path": "/v1/overview",
  "role": "reader",
  "objects": [
   "api.vw_Overview"
  ],
  "core": [
   "dbo.Dataset",
   "dbo.Stock",
   "dbo.DailyPrice",
   "dbo.TradingDay",
   "dbo.ModelRun",
   "dbo.Prediction",
   "dbo.ImportBatch",
   "dbo.ImportReject"
  ],
  "what": "Cac con so dau trang: COUNT tren bang that."
 },
 {
  "id": "datasets",
  "screen": "Quan ly du lieu",
  "method": "GET",
  "path": "/v1/datasets",
  "role": "reader",
  "objects": [
   "api.vw_Dataset"
  ],
  "core": [
   "dbo.Dataset",
   "dbo.Market",
   "dbo.DailyPrice",
   "dbo.TradingDay",
   "dbo.ModelRun",
   "dbo.ImportBatch"
  ],
  "what": "Moi dataset: loai du lieu (SYNTHETIC/REAL_PRIVATE), quyen, ObservedThrough, so dong gia."
 },
 {
  "id": "stocks",
  "screen": "Danh muc co phieu",
  "method": "GET",
  "path": "/v1/datasets/{dataset_id}/stocks",
  "role": "reader",
  "objects": [
   "api.vw_Dataset",
   "api.fn_DatasetStocks"
  ],
  "core": [
   "dbo.DailyPrice",
   "dbo.Dataset",
   "dbo.vw_StudyUniverse",
   "dbo.fn_IndexMembersAsOf",
   "dbo.Stock",
   "dbo.Industry",
   "dbo.IndexMembership"
  ],
  "what": "Co phieu cua thi truong, so dong gia trong dataset, co thuoc universe tai ngay @AsOf hay khong."
 },
 {
  "id": "calendar",
  "screen": "Lich giao dich",
  "method": "GET",
  "path": "/v1/datasets/{dataset_id}/calendar",
  "role": "reader",
  "objects": [
   "api.vw_Dataset",
   "api.fn_TradingCalendar"
  ],
  "core": [
   "dbo.TradingDay",
   "dbo.DailyPrice",
   "dbo.IndexMembership",
   "dbo.Dataset"
  ],
  "what": "Tung phien: so ma co gia, so ma ky vong theo universe, so ma thieu."
 },
 {
  "id": "series",
  "screen": "Thi truong (gia / khoi luong)",
  "method": "GET",
  "path": "/v1/datasets/{dataset_id}/stocks/{ticker}/series",
  "role": "reader",
  "objects": [
   "api.vw_Dataset",
   "api.fn_DatasetStocks",
   "api.fn_PriceAnalytics",
   "api.fn_PriceSummary",
   "api.fn_PriceSeries"
  ],
  "core": [
   "dbo.Stock",
   "dbo.Dataset",
   "dbo.Industry",
   "dbo.fn_CalculateReturn",
   "dbo.TradingDay",
   "dbo.DailyPrice"
  ],
  "what": "OHLCV theo lich phien (thieu = NULL), loi suat ngay bang LAG, MA20/MA50, bien dong 252 ngay, tong ket ky."
 },
 {
  "id": "compare",
  "screen": "So sanh co phieu",
  "method": "GET",
  "path": "/v1/datasets/{dataset_id}/compare",
  "role": "reader",
  "objects": [
   "api.usp_CompareStocks"
  ],
  "core": [
   "dbo.Dataset",
   "dbo.fn_CalculateReturn",
   "dbo.DailyPrice",
   "dbo.Stock"
  ],
  "what": "2-3 ma tren cac ngay chung CHINH XAC, quy ve 100 tai ngay chung dau tien; kiem tra dau vao bang THROW 52001-52007."
 },
 {
  "id": "model-runs",
  "screen": "Du bao",
  "method": "GET",
  "path": "/v1/models/runs",
  "role": "reader",
  "objects": [
   "api.vw_ModelRun"
  ],
  "core": [
   "dbo.Dataset",
   "dbo.ModelRun",
   "dbo.ForecastModel",
   "dbo.TargetDefinition",
   "dbo.Prediction"
  ],
  "what": "Cac lan chay mo hinh va so du bao da luu."
 },
 {
  "id": "forecasts",
  "screen": "Du bao",
  "method": "GET",
  "path": "/v1/models/runs/{run_id}/forecasts",
  "role": "reader",
  "objects": [
   "api.vw_ModelRun",
   "api.fn_Forecasts"
  ],
  "core": [
   "dbo.DailyPrice",
   "dbo.Stock",
   "dbo.ModelRun",
   "dbo.Dataset",
   "dbo.TradingDay",
   "dbo.fn_PredictionEvaluation",
   "dbo.fn_CalculateReturn",
   "dbo.Prediction",
   "dbo.ForecastOrigin"
  ],
  "what": "Tung du bao voi EvalStatus duy nhat tai @AsOf; nhan/diem la NULL khi chua danh gia duoc."
 },
 {
  "id": "performance",
  "screen": "Hieu nang mo hinh",
  "method": "GET",
  "path": "/v1/models/performance",
  "role": "reader",
  "objects": [
   "dbo.fn_ModelPerformance",
   "api.vw_ModelRun"
  ],
  "core": [
   "dbo.Prediction",
   "dbo.ModelRun",
   "dbo.Dataset",
   "dbo.ForecastOrigin",
   "dbo.DailyPrice",
   "dbo.Stock",
   "dbo.ForecastModel",
   "dbo.TargetDefinition",
   "dbo.TradingDay",
   "dbo.fn_PredictionEvaluation"
  ],
  "what": "Accuracy/Brier/log-loss kem doi soat so dong (stored/evaluated/excluded) cho tung run."
 },
 {
  "id": "coverage",
  "screen": "Kiem tra chat luong",
  "method": "GET",
  "path": "/v1/datasets/{dataset_id}/quality",
  "role": "reader",
  "objects": [
   "api.vw_Dataset",
   "api.vw_DatasetCoverage",
   "api.fn_CellClass"
  ],
  "core": [
   "dbo.Stock",
   "dbo.Dataset",
   "dbo.vw_DatasetCoverage",
   "dbo.IndexMembership",
   "dbo.TradingDay",
   "dbo.DailyPrice"
  ],
  "what": "Do phu theo ma va 5 lop o (ma x phien); MISSING_IN_UNIVERSE la khoang trong that su."
 },
 {
  "id": "imports",
  "screen": "Lich su nhap",
  "method": "GET",
  "path": "/v1/imports",
  "role": "reader",
  "objects": [
   "api.vw_ImportBatch"
  ],
  "core": [
   "dbo.vw_ImportBatchSummary",
   "dbo.ImportBatch",
   "dbo.DailyPrice"
  ],
  "what": "So cai nhap: nguon, SHA-256, trang thai, so dong nhan/nhan thanh cong/da co/tu choi, doi soat voi DailyPrice."
 },
 {
  "id": "import-rejects",
  "screen": "Lich su nhap",
  "method": "GET",
  "path": "/v1/imports/{batch_id}/rejects",
  "role": "reader",
  "objects": [
   "api.vw_ImportBatch",
   "api.fn_ImportRejects",
   "api.vw_ImportRejectSummary"
  ],
  "core": [
   "dbo.ImportBatch",
   "dbo.ImportReject"
  ],
  "what": "Cac dong bi tu choi cua mot dot nhap, voi ma ly do."
 },
 {
  "id": "import-upload",
  "screen": "Quan ly du lieu (nhap CSV)",
  "method": "POST",
  "path": "/v1/imports",
  "role": "operator",
  "objects": [
   "stg.DailyPriceImport",
   "dbo.usp_ImportDailyPrices",
   "api.vw_ImportBatch"
  ],
  "core": [
   "dbo.Stock",
   "dbo.Dataset",
   "dbo.ImportBatch",
   "dbo.ImportReject",
   "dbo.DailyPrice",
   "dbo.TradingDay"
  ],
  "what": "Ung dung chi do CSV vao bang staging (chuoi) va goi usp_ImportDailyPrices; moi quy tac nghiep vu (9 ly do tu choi, ABORT/SKIP, SHA-256) nam trong SQL."
 },
 {
  "id": "ws-dashboard",
  "screen": "Workstation dashboard",
  "method": "GET",
  "path": "/v1/workstation/dashboard",
  "role": "reader",
  "objects": [
   "app.vw_Dashboard"
  ],
  "core": [
   "dbo.Dataset",
   "dbo.Stock",
   "dbo.DailyPrice",
   "dbo.ImportBatch",
   "dbo.ImportReject"
  ],
  "what": "Cross-dataset summary: instruments, observations, imports, last successful import, empty REAL_MARKET datasets."
 },
 {
  "id": "ws-worker",
  "screen": "Synchronization",
  "method": "GET",
  "path": "/v1/workstation/worker",
  "role": "reader",
  "objects": [
   "app.vw_WorkerStatus"
  ],
  "core": [
   "app.WorkerHeartbeat"
  ],
  "what": "Heartbeat of the background synchronization worker (status, last seen, seconds since heartbeat)."
 },
 {
  "id": "ws-instruments",
  "screen": "Market data explorer",
  "method": "GET",
  "path": "/v1/workstation/market/instruments",
  "role": "reader",
  "objects": [
   "app.fn_MarketInstruments"
  ],
  "core": [
   "dbo.DailyPrice",
   "dbo.Stock",
   "dbo.Market",
   "dbo.ImportBatch",
   "dbo.Dataset"
  ],
  "what": "Searchable, sortable, paged instrument directory with the latest session, close, change and volume per ticker."
 },
 {
  "id": "ws-history",
  "screen": "Market data explorer",
  "method": "GET",
  "path": "/v1/workstation/market/history",
  "role": "reader",
  "objects": [
   "app.fn_PriceHistory"
  ],
  "core": [
   "dbo.DailyPrice",
   "dbo.Stock",
   "dbo.ImportBatch"
  ],
  "what": "Price history of one ticker with previous close, change and source batch."
 },
 {
  "id": "ws-breadth",
  "screen": "Market overview",
  "method": "GET",
  "path": "/v1/workstation/market/breadth",
  "role": "reader",
  "objects": [
   "app.fn_MarketBreadth"
  ],
  "core": [
   "dbo.DailyPrice",
   "dbo.Dataset"
  ],
  "what": "Per-session market breadth: traded instruments, advancers, decliners, unchanged, turnover."
 },
 {
  "id": "ws-tables",
  "screen": "Database explorer",
  "method": "GET",
  "path": "/v1/workstation/db/tables",
  "role": "reader",
  "objects": [
   "app.vw_TableCatalog"
  ],
  "core": [
   "sys.tables",
   "sys.columns",
   "sys.indexes",
   "sys.foreign_keys"
  ],
  "what": "Table inventory with estimated rows, column count, FK count, index count and primary-key flag."
 },
 {
  "id": "ws-columns",
  "screen": "Database explorer",
  "method": "GET",
  "path": "/v1/workstation/db/tables/{schema}/{table}/columns",
  "role": "reader",
  "objects": [
   "app.vw_ColumnCatalog"
  ],
  "core": [
   "sys.columns",
   "sys.types",
   "sys.foreign_keys",
   "sys.index_columns"
  ],
  "what": "Column catalogue for one table: type, nullability, identity, default, PK/UNIQUE/FK/index flags."
 },
 {
  "id": "ws-rows",
  "screen": "Database explorer",
  "method": "GET",
  "path": "/v1/workstation/db/tables/{schema}/{table}/rows",
  "role": "reader",
  "objects": [
   "app.usp_BrowseTable"
  ],
  "core": [
   "dbo.DailyPrice",
   "dbo.Dataset",
   "sys.columns"
  ],
  "what": "Allowlisted, parameterised table browser with offset paging, search and sort; never accepts SQL text."
 },
 {
  "id": "ws-constraints",
  "screen": "Database explorer",
  "method": "GET",
  "path": "/v1/workstation/db/constraints",
  "role": "reader",
  "objects": [
   "app.vw_ConstraintCatalog"
  ],
  "core": [
   "sys.check_constraints",
   "sys.default_constraints",
   "sys.key_constraints",
   "sys.foreign_keys"
  ],
  "what": "Every declared constraint with its SQL definition."
 },
 {
  "id": "ws-indexes",
  "screen": "Database explorer",
  "method": "GET",
  "path": "/v1/workstation/db/indexes",
  "role": "reader",
  "objects": [
   "app.vw_IndexCatalog"
  ],
  "core": [
   "sys.indexes",
   "sys.index_columns"
  ],
  "what": "Index inventory: type, uniqueness, key and included columns, filter definition."
 },
 {
  "id": "ws-relationships",
  "screen": "Database explorer",
  "method": "GET",
  "path": "/v1/workstation/db/relationships",
  "role": "reader",
  "objects": [
   "app.vw_RelationshipCatalog"
  ],
  "core": [
   "sys.foreign_keys",
   "sys.foreign_key_columns"
  ],
  "what": "Foreign-key graph: parent/child table and columns, delete/update rule, trusted/disabled state."
 },
 {
  "id": "ws-objects",
  "screen": "Programmable objects",
  "method": "GET",
  "path": "/v1/workstation/db/objects",
  "role": "reader",
  "objects": [
   "app.vw_ObjectCatalog"
  ],
  "core": [
   "sys.sql_modules",
   "sys.objects"
  ],
  "what": "Catalogue of views, procedures and functions with their live definitions."
 },
 {
  "id": "ws-object-def",
  "screen": "Programmable objects",
  "method": "GET",
  "path": "/v1/workstation/db/objects/{schema}/{name}/definition",
  "role": "reader",
  "objects": [
   "app.vw_ObjectCatalog"
  ],
  "core": [
   "sys.sql_modules"
  ],
  "what": "Live T-SQL definition of one view, procedure or function."
 },
 {
  "id": "ws-library",
  "screen": "Query library",
  "method": "GET",
  "path": "/v1/workstation/query-library",
  "role": "reader",
  "objects": [
   "app.vw_QueryLibrary"
  ],
  "core": [
   "app.QueryLibrary"
  ],
  "what": "The 16 assignment query-library entries with objective, SQL constructs, parameters and T-SQL source."
 },
 {
  "id": "ws-library-run",
  "screen": "Query library",
  "method": "POST",
  "path": "/v1/workstation/query-library/{query_id}/run",
  "role": "reader",
  "objects": [
   "app.usp_RunLibraryQuery",
   "app.vw_QueryLibrary"
  ],
  "core": [
   "dbo.DailyPrice",
   "dbo.Stock"
  ],
  "what": "Runs an allowlisted library query by id with typed parameters (values bound, never concatenated)."
 },
 {
  "id": "ws-procedures",
  "screen": "Stored procedures",
  "method": "GET",
  "path": "/v1/workstation/procedures",
  "role": "reader",
  "objects": [
   "app.vw_ProcedureCatalog"
  ],
  "core": [
   "app.ProcedureInfo",
   "sys.parameters"
  ],
  "what": "Procedure catalogue: title, purpose, notes, live parameter signature."
 },
 {
  "id": "ws-compare-stocks",
  "screen": "Stored procedures",
  "method": "POST",
  "path": "/v1/workstation/procedures/compare-stocks",
  "role": "reader",
  "objects": [
   "api.usp_CompareStocks"
  ],
  "core": [
   "dbo.DailyPrice",
   "dbo.fn_CalculateReturn"
  ],
  "what": "Executes the verified core comparison procedure for 2-3 tickers and returns its two result sets."
 },
 {
  "id": "ws-functions",
  "screen": "Functions",
  "method": "GET",
  "path": "/v1/workstation/functions",
  "role": "reader",
  "objects": [
   "app.vw_FunctionCatalog"
  ],
  "core": [
   "app.FunctionInfo",
   "sys.parameters"
  ],
  "what": "Function catalogue: title, purpose, parameters, example call, live signature."
 },
 {
  "id": "ws-fn-eval",
  "screen": "Functions",
  "method": "POST",
  "path": "/v1/workstation/functions/{name}/evaluate",
  "role": "reader",
  "objects": [
   "app.usp_EvaluateFunction"
  ],
  "core": [
   "dbo.fn_CalculateReturn",
   "app.fn_PriceHistory"
  ],
  "what": "Evaluates an allowlisted scalar or table-valued function with typed arguments."
 },
 {
  "id": "ws-views",
  "screen": "Views and reports",
  "method": "GET",
  "path": "/v1/workstation/views",
  "role": "reader",
  "objects": [
   "app.vw_ViewCatalog"
  ],
  "core": [
   "app.ViewInfo"
  ],
  "what": "View catalogue with title, purpose and dataset-filter support."
 },
 {
  "id": "ws-view-def",
  "screen": "Views and reports",
  "method": "GET",
  "path": "/v1/workstation/views/{name}/definition",
  "role": "reader",
  "objects": [
   "app.vw_ViewCatalog"
  ],
  "core": [
   "sys.sql_modules"
  ],
  "what": "Live definition of one exposed view."
 },
 {
  "id": "ws-view-preview",
  "screen": "Views and reports",
  "method": "GET",
  "path": "/v1/workstation/views/{name}/preview",
  "role": "reader",
  "objects": [
   "app.usp_PreviewView"
  ],
  "core": [
   "app.vw_Dashboard"
  ],
  "what": "Paged preview of the first result set of an exposed reporting view."
 },
 {
  "id": "ws-sync-status",
  "screen": "Synchronization",
  "method": "GET",
  "path": "/v1/workstation/sync/status",
  "role": "reader",
  "objects": [
   "app.vw_SyncStatus"
  ],
  "core": [
   "app.SyncSettings",
   "app.SyncRun",
   "dbo.DailyPrice"
  ],
  "what": "Dataset-level synchronization state: stored observations, last session, settings, last status."
 },
 {
  "id": "ws-sync-runs",
  "screen": "Synchronization",
  "method": "GET",
  "path": "/v1/workstation/sync/runs",
  "role": "reader",
  "objects": [
   "app.vw_SyncRun"
  ],
  "core": [
   "app.SyncRun"
  ],
  "what": "Recent synchronization attempts with counts, duration, provider and batch."
 },
 {
  "id": "ws-sync-now",
  "screen": "Synchronization",
  "method": "POST",
  "path": "/v1/workstation/sync/now",
  "role": "operator",
  "objects": [
   "app.usp_StartSyncRun",
   "app.usp_FinishSyncRun",
   "app.usp_EnsureMarket",
   "dbo.usp_ImportDailyPrices",
   "app.vw_SyncStatus"
  ],
  "core": [
   "dbo.DailyPrice",
   "dbo.ImportBatch",
   "app.ProviderInstrument",
   "app.SyncRun"
  ],
  "what": "Runs a genuine provider backfill or manual incremental sync and records the result in the sync run ledger."
 },
 {
  "id": "ws-sync-settings",
  "screen": "Synchronization",
  "method": "POST",
  "path": "/v1/workstation/sync/settings",
  "role": "operator",
  "objects": [
   "app.usp_SetSyncSettings"
  ],
  "core": [
   "app.SyncSettings",
   "dbo.Dataset"
  ],
  "what": "Updates automatic synchronization: enabled flag, interval in minutes, backfill start date."
 },
 {
  "id": "ws-integrity",
  "screen": "Integrity and transactions",
  "method": "POST",
  "path": "/v1/workstation/integrity/{case}",
  "role": "operator",
  "objects": [
   "app.usp_IntegrityDemo"
  ],
  "core": [
   "dbo.Dataset",
   "app.TransactionDemoLog"
  ],
  "what": "Runs one PK/FK/UNIQUE/NOT NULL/CHECK/DEFAULT/COMMIT/ROLLBACK demonstration and reports the observed SQL error."
 },
 {
  "id": "ws-index-demo",
  "screen": "Index and performance",
  "method": "GET",
  "path": "/v1/workstation/performance/index-demo",
  "role": "operator",
  "objects": [
   "app.usp_IndexDemo"
  ],
  "core": [
   "dbo.DailyPrice"
  ],
  "what": "Runs the same aggregate via the filter index and via a scan; reports logical reads from STATISTICS IO."
 },
 {
  "id": "ws-import-preview",
  "screen": "Transactional import",
  "method": "POST",
  "path": "/v1/workstation/imports/preview",
  "role": "operator",
  "objects": [
   "app.usp_PreviewImport",
   "stg.DailyPriceImport",
   "app.ImportPreview"
  ],
  "core": [
   "dbo.Stock",
   "dbo.TradingDay",
   "dbo.DailyPrice"
  ],
  "what": "Stages an uploaded CSV/XLSX and validates every row, returning a preview token and per-row reason codes."
 },
 {
  "id": "ws-import-confirm",
  "screen": "Transactional import",
  "method": "POST",
  "path": "/v1/workstation/imports/confirm",
  "role": "operator",
  "objects": [
   "dbo.usp_ImportDailyPrices",
   "api.vw_ImportBatch"
  ],
  "core": [
   "dbo.DailyPrice",
   "dbo.ImportBatch",
   "dbo.ImportReject",
   "app.ImportPreview"
  ],
  "what": "Commits a staged preview through the verified import procedure and returns the closed or failed batch."
 },
 {
  "id": "ws-export",
  "screen": "Export",
  "method": "POST",
  "path": "/v1/workstation/export",
  "role": "reader",
  "objects": [
   "app.usp_RunLibraryQuery",
   "app.usp_PreviewView",
   "app.usp_BrowseTable"
  ],
  "core": [
   "dbo.DailyPrice"
  ],
  "what": "Exports a query result, view preview or table page as CSV, XLSX or JSON from the live database."
 }
]

def referenced_objects() -> list[str]:
    seen: list[str] = []
    for e in SQL_MAP:
        for o in e["objects"] + e["core"]:
            if o not in seen:
                seen.append(o)
    return seen
