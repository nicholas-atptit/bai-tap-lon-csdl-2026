"""UI function -> HTTP endpoint -> SQL object registry (served at GET /v1/meta/sql-map and checked against the live database by the tests).
`objects` = the SQL objects the endpoint calls directly; `core` = the verified V2 objects they build on (for the defence: where the logic really lives)."""
from __future__ import annotations

SQL_MAP: list[dict] = [
 {"id": "overview", "screen": "Tong quan", "method": "GET", "path": "/v1/overview", "role": "reader",
  "objects": ["api.vw_Overview"], "core": ["dbo.Dataset", "dbo.Stock", "dbo.DailyPrice", "dbo.TradingDay", "dbo.ModelRun", "dbo.Prediction", "dbo.ImportBatch", "dbo.ImportReject"],
  "what": "Cac con so dau trang: COUNT tren bang that."},
 {"id": "datasets", "screen": "Quan ly du lieu", "method": "GET", "path": "/v1/datasets", "role": "reader",
  "objects": ["api.vw_Dataset"], "core": ["dbo.Dataset", "dbo.Market", "dbo.DailyPrice", "dbo.TradingDay", "dbo.ModelRun", "dbo.ImportBatch"],
  "what": "Moi dataset: loai du lieu (SYNTHETIC/REAL_PRIVATE), quyen, ObservedThrough, so dong gia."},
 {"id": "stocks", "screen": "Danh muc co phieu", "method": "GET", "path": "/v1/datasets/{dataset_id}/stocks", "role": "reader",
  "objects": ["api.vw_Dataset", "api.fn_DatasetStocks"], "core": ["dbo.DailyPrice", "dbo.Dataset", "dbo.vw_StudyUniverse", "dbo.fn_IndexMembersAsOf", "dbo.Stock", "dbo.Industry", "dbo.IndexMembership"],
  "what": "Co phieu cua thi truong, so dong gia trong dataset, co thuoc universe tai ngay @AsOf hay khong."},
 {"id": "calendar", "screen": "Lich giao dich", "method": "GET", "path": "/v1/datasets/{dataset_id}/calendar", "role": "reader",
  "objects": ["api.vw_Dataset", "api.fn_TradingCalendar"], "core": ["dbo.TradingDay", "dbo.DailyPrice", "dbo.IndexMembership", "dbo.Dataset"],
  "what": "Tung phien: so ma co gia, so ma ky vong theo universe, so ma thieu."},
 {"id": "series", "screen": "Thi truong (gia / khoi luong)", "method": "GET", "path": "/v1/datasets/{dataset_id}/stocks/{ticker}/series", "role": "reader",
  "objects": ["api.vw_Dataset", "api.fn_DatasetStocks", "api.fn_PriceAnalytics", "api.fn_PriceSummary", "api.fn_PriceSeries"], "core": ["dbo.Stock", "dbo.Dataset", "dbo.Industry", "dbo.fn_CalculateReturn", "dbo.TradingDay", "dbo.DailyPrice"],
  "what": "OHLCV theo lich phien (thieu = NULL), loi suat ngay bang LAG, MA20/MA50, bien dong 252 ngay, tong ket ky."},
 {"id": "compare", "screen": "So sanh co phieu", "method": "GET", "path": "/v1/datasets/{dataset_id}/compare", "role": "reader",
  "objects": ["api.usp_CompareStocks"], "core": ["dbo.Dataset", "dbo.fn_CalculateReturn", "dbo.DailyPrice", "dbo.Stock"],
  "what": "2-3 ma tren cac ngay chung CHINH XAC, quy ve 100 tai ngay chung dau tien; kiem tra dau vao bang THROW 52001-52007."},
 {"id": "model-runs", "screen": "Du bao", "method": "GET", "path": "/v1/models/runs", "role": "reader",
  "objects": ["api.vw_ModelRun"], "core": ["dbo.Dataset", "dbo.ModelRun", "dbo.ForecastModel", "dbo.TargetDefinition", "dbo.Prediction"],
  "what": "Cac lan chay mo hinh va so du bao da luu."},
 {"id": "forecasts", "screen": "Du bao", "method": "GET", "path": "/v1/models/runs/{run_id}/forecasts", "role": "reader",
  "objects": ["api.vw_ModelRun", "api.fn_Forecasts"], "core": ["dbo.DailyPrice", "dbo.Stock", "dbo.ModelRun", "dbo.Dataset", "dbo.TradingDay", "dbo.fn_PredictionEvaluation", "dbo.fn_CalculateReturn", "dbo.Prediction", "dbo.ForecastOrigin"],
  "what": "Tung du bao voi EvalStatus duy nhat tai @AsOf; nhan/diem la NULL khi chua danh gia duoc."},
 {"id": "performance", "screen": "Hieu nang mo hinh", "method": "GET", "path": "/v1/models/performance", "role": "reader",
  "objects": ["dbo.fn_ModelPerformance", "api.vw_ModelRun"], "core": ["dbo.Prediction", "dbo.ModelRun", "dbo.Dataset", "dbo.ForecastOrigin", "dbo.DailyPrice", "dbo.Stock", "dbo.ForecastModel", "dbo.TargetDefinition", "dbo.TradingDay", "dbo.fn_PredictionEvaluation"],
  "what": "Accuracy/Brier/log-loss kem doi soat so dong (stored/evaluated/excluded) cho tung run."},
 {"id": "coverage", "screen": "Kiem tra chat luong", "method": "GET", "path": "/v1/datasets/{dataset_id}/quality", "role": "reader",
  "objects": ["api.vw_Dataset", "api.vw_DatasetCoverage", "api.fn_CellClass"], "core": ["dbo.Stock", "dbo.Dataset", "dbo.vw_DatasetCoverage", "dbo.IndexMembership", "dbo.TradingDay", "dbo.DailyPrice"],
  "what": "Do phu theo ma va 5 lop o (ma x phien); MISSING_IN_UNIVERSE la khoang trong that su."},
 {"id": "imports", "screen": "Lich su nhap", "method": "GET", "path": "/v1/imports", "role": "reader",
  "objects": ["api.vw_ImportBatch"], "core": ["dbo.vw_ImportBatchSummary", "dbo.ImportBatch", "dbo.DailyPrice"],
  "what": "So cai nhap: nguon, SHA-256, trang thai, so dong nhan/nhan thanh cong/da co/tu choi, doi soat voi DailyPrice."},
 {"id": "import-rejects", "screen": "Lich su nhap", "method": "GET", "path": "/v1/imports/{batch_id}/rejects", "role": "reader",
  "objects": ["api.vw_ImportBatch", "api.fn_ImportRejects", "api.vw_ImportRejectSummary"], "core": ["dbo.ImportBatch", "dbo.ImportReject"],
  "what": "Cac dong bi tu choi cua mot dot nhap, voi ma ly do."},
 {"id": "import-upload", "screen": "Quan ly du lieu (nhap CSV)", "method": "POST", "path": "/v1/imports", "role": "operator",
  "objects": ["stg.DailyPriceImport", "dbo.usp_ImportDailyPrices", "api.vw_ImportBatch"], "core": ["dbo.Stock", "dbo.Dataset", "dbo.ImportBatch", "dbo.ImportReject", "dbo.DailyPrice", "dbo.TradingDay"],
  "what": "Ung dung chi do CSV vao bang staging (chuoi) va goi usp_ImportDailyPrices; moi quy tac nghiep vu (9 ly do tu choi, ABORT/SKIP, SHA-256) nam trong SQL."},
]

def referenced_objects() -> list[str]:
    seen: list[str] = []
    for e in SQL_MAP:
        for o in e["objects"] + e["core"]:
            if o not in seen:
                seen.append(o)
    return seen
