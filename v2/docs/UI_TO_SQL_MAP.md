# Từ giao diện đến SQL Server

Các mã dưới đây chỉ đến phép thử trong tests/t_app.py và tests/t_app_e2e.py. Trạng thái chạy ghi trong FINAL_RELEASE_AUDIT.md.
R là ml_app_reader (ml_research_analyst), SELECT hoặc EXECUTE qua schema api và quyền đọc hàm đánh giá. W là ml_app_operator (ml_data_operator), ghi và dọn staging, EXECUTE thủ tục nhập và đọc sổ cái qua view.

| Màn hình | HTTP | Đối tượng SQL | Bảng và phụ thuộc chính | Quyền | Kiểm thử |
|---|---|---|---|---|---|
| Tổng quan | GET /v1/overview | api.vw_Overview | dbo.Dataset, dbo.Stock, dbo.DailyPrice, dbo.TradingDay, dbo.ModelRun, dbo.Prediction, dbo.ImportBatch, dbo.ImportReject | R | APP-11, 11b, E2E-01 |
| Quản lý dữ liệu | GET /v1/datasets | api.vw_Dataset | dbo.Dataset, dbo.Market, dbo.DailyPrice, dbo.TradingDay, dbo.ModelRun, dbo.ImportBatch | R | APP-12, E2E-02 |
| Danh mục | GET /v1/datasets/{dataset_id}/stocks | api.vw_Dataset, api.fn_DatasetStocks | dbo.DailyPrice, dbo.Dataset, dbo.vw_StudyUniverse, dbo.fn_IndexMembersAsOf, dbo.Stock, dbo.Industry, dbo.IndexMembership | R | APP-13–14, E2E-03 |
| Lịch giao dịch | GET /v1/datasets/{dataset_id}/calendar | api.vw_Dataset, api.fn_TradingCalendar | dbo.TradingDay, dbo.DailyPrice, dbo.IndexMembership, dbo.Dataset | R | APP-15, E2E-04 |
| Thị trường | GET /v1/datasets/{dataset_id}/stocks/{ticker}/series | api.vw_Dataset, api.fn_DatasetStocks, api.fn_PriceAnalytics, api.fn_PriceSummary, api.fn_PriceSeries | dbo.Stock, dbo.Dataset, dbo.Industry, dbo.fn_CalculateReturn, dbo.TradingDay, dbo.DailyPrice | R | APP-16–18, E2E-05 |
| So sánh | GET /v1/datasets/{dataset_id}/compare | api.usp_CompareStocks | dbo.Dataset, dbo.fn_CalculateReturn, dbo.DailyPrice, dbo.Stock | R | APP-19–20, E2E-06 |
| Danh sách mô hình | GET /v1/models/runs | api.vw_ModelRun | dbo.Dataset, dbo.ModelRun, dbo.ForecastModel, dbo.TargetDefinition, dbo.Prediction | R | APP-21, E2E-07 |
| Dự báo | GET /v1/models/runs/{run_id}/forecasts | api.vw_ModelRun, api.fn_Forecasts | dbo.DailyPrice, dbo.Stock, dbo.ModelRun, dbo.Dataset, dbo.TradingDay, dbo.fn_PredictionEvaluation, dbo.fn_CalculateReturn, dbo.Prediction, dbo.ForecastOrigin | R | APP-22–23, E2E-07 |
| Hiệu năng | GET /v1/models/performance | dbo.fn_ModelPerformance, api.vw_ModelRun | dbo.Prediction, dbo.ModelRun, dbo.Dataset, dbo.ForecastOrigin, dbo.DailyPrice, dbo.Stock, dbo.ForecastModel, dbo.TargetDefinition, dbo.TradingDay, dbo.fn_PredictionEvaluation | R | APP-24–25, E2E-08 |
| Chất lượng | GET /v1/datasets/{dataset_id}/quality | api.vw_Dataset, api.vw_DatasetCoverage, api.fn_CellClass | dbo.Stock, dbo.Dataset, dbo.vw_DatasetCoverage, dbo.IndexMembership, dbo.TradingDay, dbo.DailyPrice | R | APP-26, E2E-09 |
| Lịch sử nhập | GET /v1/imports | api.vw_ImportBatch | dbo.vw_ImportBatchSummary, dbo.ImportBatch, dbo.DailyPrice | R | APP-27, E2E-10 |
| Dòng lỗi | GET /v1/imports/{batch_id}/rejects | api.vw_ImportBatch, api.fn_ImportRejects, api.vw_ImportRejectSummary | dbo.ImportBatch, dbo.ImportReject | R | APP-32, E2E-10 |
| Nhập CSV | POST /v1/imports | stg.DailyPriceImport, dbo.usp_ImportDailyPrices, api.vw_ImportBatch | dbo.Stock, dbo.Dataset, dbo.ImportBatch, dbo.ImportReject, dbo.DailyPrice, dbo.TradingDay | W | APP-28–34, E2E-10 |
| Bản đồ SQL | GET /v1/meta/sql-map | SQL_MAP trong sqlmap.py | Không đọc bảng | HTTP cục bộ | APP-03, APP-04, E2E-11 |
| Kiểm tra kết nối | GET /v1/health | DB_NAME, SERVERPROPERTY | sys.extended_properties | R | APP-39 và kiểm tra khi khởi động |
