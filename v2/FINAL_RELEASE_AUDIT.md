# Nghiệm thu tích hợp · 19/12/2026

**BLOCKED trước phát hành.** Bảng này thay thế kết luận của các đợt cũ bên dưới. Tiếp quản từ c75b44eaa78912f42e715123b2d374a2ac4ff27b. Bản b2d02b8134d2ef9c3ab9ea10a5ef62284ef5da98 đã chạy thử trong clone cục bộ. SHA của mỗi lần chạy mới nằm trong summary.json cùng clone_sha. Chưa có commit nào được nghiệm thu đầy đủ.

| Cổng | Trạng thái | Bằng chứng và giới hạn |
|---|---|---|
| Historical upstream baseline | PASS trong phạm vi đối chiếu | main c8f7c3924594e8b135e4f02a7548a9bdddcd8a38. Cả 8 file có tên máy vẫn công khai, giống từng byte với Git và SHA-256 trong v2/evidence/baseline_exceptions.json. Không sửa V1 hay lịch sử. |
| V2 và mọi file ngoài ngoại lệ | PASS khi quét ứng viên | 12/12 kiểm tra. Trong clone riêng, thử đổi một byte của log V1 và thêm tên máy viết khác hoa thường vào file V2 đều bị từ chối. Đã khôi phục và xác minh cây sạch. Ngoại lệ chỉ dành cho định danh máy có sẵn trong 8 blob cố định. Phải quét lại sau khi dựng tài liệu mới. |
| API cục bộ, web và tài liệu sinh tự động | PASS trên clone b2d02b8 | 5/5 kiểm tra hợp đồng, npm ci, Vitest 17/17, TypeScript, Vite, sáu bộ sinh và manifest. |
| SQL và clone đầy đủ | BLOCKED | SQLSTATE 08001 trong tài khoản sandbox. Hai dịch vụ SQL đang chạy, Driver 18 có mặt. Không thay đổi xác thực, không mở database nghiên cứu. |
| Kiểm thử cần database | NOT RUN | Kiểm tra DEMO-03c, APP-05/06, APP-41/42, E2E và toàn bộ các nhóm bằng results.json của lần chạy mới. Không gộp kết quả cũ. |
| Office và duyệt trực quan | BLOCKED | COM 0x80070520. Chưa có PDF tích hợp hoặc ảnh giao diện chạy với SQL. Bản Office/PDF trong Git vẫn thuộc đợt lõi. |
| Phạm vi loại trừ | NOT APPLICABLE chỉ khi có lý do trong từng bản ghi | Không nâng NOT RUN hoặc BLOCKED thành PASS. Chưa xác minh multi-instance, Availability Group, point-in-time restore, cache lạnh, edition khác và chuyển đổi từ 12 bảng. |

## Chạy trong tài khoản Windows có quyền SQL

Chạy từ PowerShell bằng Python 3, không cần thay đổi execution policy. Verify-Interactive.ps1 cũng dùng cùng bộ điều phối. Cần Git, uv, Python 3.14, npm, sqlcmd, Driver 18, Edge hoặc Chrome, Pandoc, Word và PowerPoint. Lần chuẩn bị cần cache hoặc quyền tải gói.

~~~powershell
python -X utf8 v2/scripts/verify_interactive.py
~~~

Lệnh trên chạy từ gốc repo. Thư mục MarketLab-Verification nằm cạnh repo và chứa LATEST.txt trỏ đến lần chạy riêng. Không công bố dữ liệu thô. Script kiểm tra HEAD sạch, clone, cài gói, chạy suite và benchmark trên database thử có GUID riêng, ghi scratch.jsonl, thu ảnh và soạn tài liệu trong clone khi cổng dữ liệu đạt. Thư mục pages chứa ảnh render để duyệt từng trang, không phải bằng chứng tự động đạt về bố cục. Xem summary.json, SUMMARY.md, SHA256SUMS, các log, clone/v2/evidence/runs và clone/v2/evidence/final. Không tự push.

---

## Hồ sơ lịch sử trước khi tách phạm vi công bố

# MarketLab V2.1 · kiểm tra phát hành ngày 19/12/2026

**BLOCKED. Không push, không tạo PR.** Hai cổng độc lập chưa đạt là kết nối SQL Server và định danh máy trong V1. Chưa nghiệm thu tài liệu tích hợp.

## Git và phạm vi

* Baseline 1af5615821118c5f795afc07841a7b2e9c63c6dd trên improvement/marketlab-v2-database-hardening. Đã đối chiếu bản sao của 8 file sửa và 32 file mới trước khi tiếp quản.
* cd58af355d495797f00a496c236be7d183addd70 tích hợp ứng dụng, kiểm thử và quy trình kiểm tra.
* 1f6a740ff541e05af24001832486d9cb2c98eec3 bổ sung hướng dẫn, đối chiếu và manifest.
* 52cdcc2c4a0f93cbc1ba985d95794109e189ae60 là commit ứng viên đã chạy kiểm tra, gồm quét PDF và kiểm tra upload. So với baseline có 61 file thay đổi, +6105 / −86 dòng. Trong v2/sql chỉ 07_business_queries.sql thay đổi. Không sửa DDL lõi.
* Commit đóng gói tiếp theo chỉ thêm audit, biên nhận rút gọn và cập nhật manifest. Không tự nhúng SHA của commit đóng gói vào chính nó.
* Remote main c8f7c3924594e8b135e4f02a7548a9bdddcd8a38. Không thấy ref nhánh ứng viên trên origin. Không có upstream hoặc PR mới.

## Kết quả độc lập

Clone cục bộ từ cây sạch đúng SHA, cây clone sạch sau chạy. Xem [biên nhận](evidence/integration_clone.json). Kết luận toàn bộ clone là **FAIL**, verified=false.

| Hạng mục | Kết quả |
|---|---|
| Python 3.14 | Đã cài 21 gói khóa phiên bản có SHA-256. API contract 5/5, kiểm tra cấu trúc CSV, đường dẫn, biên số, origin, ánh xạ lỗi. Có cảnh báo deprecation của TestClient với httpx. |
| Frontend | npm ci ngoại tuyến, Vitest 17/17, tsc --noEmit và Vite build đạt |
| Edge | Kiểm tra riêng đường lỗi với Uvicorn thật và bundle React. /v1/datasets trả 503, trang hiển thị DATABASE_UNAVAILABLE. Không tính vào E2E dữ liệu. |
| SQL Server | BLOCKED SQLSTATE 08001 tại master, Windows không cấp được thông tin xác thực cho ODBC 18. Không tạo database thử. Không có tổng số test SQL mới. |
| NOT RUN | Fresh/repeat deploy, toàn vẹn, 30 truy vấn, migration, import, transaction, concurrency, permissions, APP, E2E, đối chiếu UI với SQL, ERD với catalog và DOCS trên engine |
| Sinh tài liệu | build_v2, build_master_demo, build_data_dictionary, build_query_handbook, build_queries, build_sql_map đồng bộ. Manifest --verify đạt trên 172 file của ứng viên. |
| Công bố | 10 đạt, 1 lỗi trên 313 file ứng viên. Tên máy trong report/MarketLabVN30_Report.{md,docx,pdf}, tests/publication_evidence/{controlled_import_conflict,preflight}.log và tests/reference_evidence/{10_preflight,expected_import_conflict_demo,expected_migration_refusal}.log. Giữ nguyên V1 vì COMPAT-00 so sánh với main. Cần giải quyết tại baseline trước công bố. Quét tự động không chứng nhận quyền chia sẻ. |
| Báo cáo | Chạy hai builder trong bản sao. Sinh được DOCX và PPTX 19 slide, kiểm tra ZIP đạt. Office COM lỗi phiên đăng nhập, chưa xuất được PDF mới hoặc duyệt bố cục. PDF cũ đã đọc và render bằng PyMuPDF, chưa duyệt trực quan từng trang. report/ và slides/ trong Git vẫn là bản lõi. Chưa có ảnh UI đối chiếu SQL. |
| Demo | Cú pháp PowerShell đạt. Execution policy chặn chạy ps1. Có lệnh Uvicorn trực tiếp ở app/README.md. Chưa chạy demo thành công với database. |

## Lỗi và cách xác minh lại

* Demo 03 ghi khóa (3,1,2025-01-02) mà Q17 chèn cố định. Q17 nay chọn phiên trống, tránh rollback giao dịch của người gọi và dọn giao dịch khi lỗi. DEMO-03c so sánh giá trước/sau và số lô. Chưa xác nhận trên engine.
* Hai lần gửi cùng nội dung có thể đọc nhầm lô qua TOP 1 theo SHA. Nhãn thêm UUID staging, lọc cả nhãn và SHA. Phản hồi thành công đòi hỏi CLOSED. APP-28 đến APP-34 chờ chạy.
* Tắt pooling trước kết nối đầu, kiểm tra XACT_STATE và REVERT. APP-41 luân phiên hai user với giao dịch mở. Chưa chứng minh đã hết lỗi pooling.
* Giới hạn khóa và offset, chặn POST từ origin ngoài, kiểm tra CSV sai dấu nháy, cột dư, lỗi quá dài và danh mục rỗng. Không xác thực HTTP. Chỉ dùng localhost.
* Đã che tên máy trong v2/evidence/final/v1_tests_on_v2.log, kiểm tra cả chữ hoa/thường, Office XML và PDF. Không đưa log thô của clone vào bản phát hành.

## Kiểm kê theo mã nguồn

Lõi có 21 tham chiếu FK, 31 CHECK. Xem docs/erd và docs/UI_TO_SQL_MAP.md. Đây là đếm tĩnh, chưa đối chiếu sys.* trên bản tích hợp.

* TABLE (17) — dbo.Market, dbo.Industry, dbo.Stock, dbo.StockIndex, dbo.IndexMembership, dbo.Dataset, dbo.TradingDay, dbo.ImportBatch, dbo.ImportReject, dbo.DailyPrice, dbo.PriceCorrectionLog, dbo.ForecastModel, dbo.TargetDefinition, dbo.ModelRun, dbo.ForecastOrigin, dbo.Prediction, stg.DailyPriceImport
* TRIGGER (15) — dbo.tr_ModelRun_Guard, dbo.tr_Dataset_Guard, dbo.tr_Stock_Guard, dbo.tr_TargetDefinition_Guard, dbo.tr_TradingDay_Guard, dbo.tr_StockIndex_Guard, dbo.tr_DailyPrice_Scope, dbo.tr_ForecastOrigin_Eligibility, dbo.tr_Prediction_Eligibility, dbo.tr_Prediction_Immutable, dbo.tr_IndexMembership_Overlap, dbo.tr_IndexMembership_Dependents, dbo.tr_ImportBatch_Seal, dbo.tr_ImportBatch_NoDelete, dbo.tr_PriceCorrectionLog_AppendOnly
* VIEW (6) — dbo.vw_LatestStockPrice, dbo.vw_StudyUniverse, dbo.vw_VN30SnapshotJune2026, dbo.vw_ModelPerformance, dbo.vw_DatasetCoverage, dbo.vw_ImportBatchSummary
* FUNCTION (6) — dbo.fn_CalculateReturn, dbo.fn_CheckPredictionDirection, dbo.fn_IndexMembersAsOf, dbo.fn_PredictionEvaluation, dbo.fn_EligiblePredictions, dbo.fn_ModelPerformance
* PROCEDURE (5) — dbo.usp_InsertDailyPrice, dbo.usp_AddPrediction, dbo.usp_GetModelPerformance, dbo.usp_CompareModels, dbo.usp_ImportDailyPrices
* ROLE (3) — ml_data_operator, ml_research_analyst, ml_examiner_readonly

Lớp bổ sung

* VIEW (7) — api.vw_Overview, api.vw_Dataset, api.vw_DailyPrice, api.vw_ModelRun, api.vw_DatasetCoverage, api.vw_ImportBatch, api.vw_ImportRejectSummary
* FUNCTION (8) — api.fn_DatasetStocks, api.fn_TradingCalendar, api.fn_PriceSeries, api.fn_PriceAnalytics, api.fn_PriceSummary, api.fn_Forecasts, api.fn_CellClass, api.fn_ImportRejects
* PROCEDURE (1) — api.usp_CompareStocks
* USER (2) — ml_app_reader, ml_app_operator

Tổng dự kiến 17 bảng, 13 view, 6 thủ tục, 14 hàm, 15 trigger, 3 role. Hai user không login dùng lại role.

## Bằng chứng cũ và giới hạn

evidence/final thuộc lõi, 293 bản ghi gồm 286 PASS, 0 FAIL, 1 NOT RUN và 6 NOT APPLICABLE. Không cộng với test mới. Benchmark lịch sử B3 trên 1 triệu dòng giá với cache ấm ghi 11 logical reads với đầy đủ chỉ mục và 5.828 khi bỏ IX_DailyPrice_Date. Không suy rộng thời gian hoặc chi phí ghi.

Chưa xác minh multi-instance, Availability Group, point-in-time restore, cold cache, phiên bản hoặc edition khác và migration từ hệ 12 bảng. Hai backup do người bàn giao báo còn tồn tại chưa được xác minh hay xóa.

## Chạy lại

Dùng [hướng dẫn](app/README.md) trong phiên Windows có quyền, sau đó python v2/scripts/clone_repro.py từ cây sạch. Đọc từng bước và tổng SQL, xử lý cổng V1, thu thập ảnh từ E2E thật, dựng lại báo cáo và slide với bằng chứng mới, duyệt từng trang rồi xác minh lại manifest và clone trước khi cân nhắc push.
