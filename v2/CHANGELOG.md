## Ứng viên tích hợp V2.1 · chưa phát hành

Lõi V2 giữ 17 bảng, 21 FK, 31 CHECK, 15 trigger và 3 role. Số view / thủ tục / hàm lần lượt là 4 / 4 / 3 ở V1, 6 / 5 / 6 ở lõi V2 và 13 / 6 / 14 sau khi cài schema api. Hai user WITHOUT LOGIN thuộc các role hiện có. Có 11 màn hình, nhập CSV qua staging và kiểm tra Q17 sau demo 03.

Xem [cách chạy](app/README.md) và [quyết định phát hành](FINAL_RELEASE_AUDIT.md). Các số liệu và cổng kiểm thử bên dưới thuộc bản lõi trước tích hợp.

# CHANGELOG

## 2.2.0 — workstation ứng dụng quản trị dữ liệu thị trường (nhánh `upgrade/financial-workstation`)

Bổ sung, không sửa lõi V2 và không sửa `10_api_layer.sql` (giữ nguyên từng byte).

### Thêm
* **Schema `app`** (`app/sql/20_workstation_schema.sql`, `21_workstation_api.sql`, `22_workstation_seed.sql`): 10 bảng (`ProviderInstrument`, `SyncSettings`, `SyncRun`, `ImportPreview`, `TransactionDemoLog`, `WorkerHeartbeat`, `QueryLibrary`, `ProcedureInfo`, `FunctionInfo`, `ViewInfo`), 14 view, 12 thủ tục, 3 hàm trả bảng; hạt giống 16 truy vấn thư viện (W01–W16) và danh sách theo dõi 30 mã VN30. Mọi đối tượng do `dbo` sở hữu; cài đặt chặn bằng extended property `MarketLabWorkstation` (52901).
* **Chế độ dữ liệu `REAL_MARKET`**: nới `Dataset.DataKind`/`RightsStatus`; `tr_Dataset_Guard` cho phép `ObservedThrough` tiến lên chỉ với dataset thị trường thật; `tr_ModelRun_Guard` cấm gắn lần chạy mô hình vào dataset này.
* **Nạp dữ liệu thật** `marketlab_api/marketdata.py`: client VNDIRECT public API v4 (VN30, OHLCV ngày, không điều chỉnh), ghi staging rồi gọi `dbo.usp_ImportDailyPrices`; dòng bị từ chối nằm trong `dbo.ImportReject`.
* **Worker đồng bộ** `marketlab_api/worker.py`: đọc `app.vw_SyncStatus`, gọi `sync_market` khi đến chu kỳ, ghi nhịp tim vào `app.WorkerHeartbeat`. `--once` chạy một lượt.
* **API workstation** `marketlab_api/workstation.py`: 27 endpoint (dashboard, khám phá thị trường, duyệt CSDL, thư viện truy vấn, thủ tục, hàm, view, đồng bộ, minh hoạ toàn vẹn, chỉ mục, nhập hai bước, xuất CSV/XLSX/JSON). `sqlmap.py` có 44 mục / 89 đối tượng.
* **Giao diện tiếng Anh** thiết kế lại: sidebar 3 nhóm, 22 màn hình, light/dark, bảng có xuất dữ liệu, biểu đồ SVG, màn hình Database explorer / Query library / Stored procedures / Functions / Integrity & transactions / Index performance / Synchronization / Import & export / Reports & views.
* **Kiểm thử** `tests/t_workstation.py` (48 test, nhóm `WS`), `tests/run_suite.py` thêm `t_workstation`; `t_app.py` và `t_app_e2e.py` chuyển sang giao diện tiếng Anh và triển khai thêm lớp `app`.
* **Tài liệu**: `docs/REQUIREMENT_TRACEABILITY.md` (ma trận yêu cầu → đối tượng SQL → màn hình → test → mục báo cáo), mục mới trong báo cáo và 2 slide về lớp workstation; `ERROR_CODES.md` thêm mã 52901 và 53001–53022.

### Sửa
* `app.usp_StartSyncRun` đóng lần chạy `RUNNING` treo quá 30 phút thành `FAILED` (kèm lý do) trước khi mở lần mới.
* `app.usp_EnsureMarket` đọc đúng mảng JSON mã chứng khoán dạng object hoặc chuỗi.
* `errors.py`: thông điệp tiếng Anh; dịch thêm mã 53002/53007/53009/53012 thành 404.
* `Start-MarketLab.ps1`: kiểm tra đủ ba lớp, khởi động worker + API, chờ `/v1/health`, mở trình duyệt.

### Ghi chú kỹ thuật
* `app.PreviewImport` dùng cột `RowCnt` (tên `RowCount` trùng từ khoá).
* Nhập hai bước: token dùng một lần, hết hạn 2 giờ; staging của bản xem trước hết hạn được dọn trong lần xem trước kế tiếp.
* Xuất XLSX vô hiệu hoá ô bắt đầu bằng `=`, `+`, `-`, `@`.


## 2.0.0 — nhánh `improvement/marketlab-v2-database-hardening` (cơ sở: `main` @ `c8f7c39`)

Giữ nguyên V1 (các file V1 byte-identical với `c8f7c39`, kiểm bởi `COMPAT-00` và cổng công bố). Mọi thay đổi nằm trong `v2/`.

### Thêm
* Lược đồ 2.0: 17 bảng (3 bảng mới `ImportBatch`, `ImportReject`, `PriceCorrectionLog` + 1 staging), 21 FK, 31 CHECK, 15 trigger, 6 view, 5 thủ tục, 6 hàm, 3 vai trò.
* `fn_PredictionEvaluation(@AsOfDate)` — định nghĩa đánh giá duy nhất; `fn_EligiblePredictions`, `fn_IndexMembersAsOf`.
* Dấu ấn phiên bản (`MarketLabSchema`, `MarketLabDeployState`), triển khai chạy lại an toàn, migration V1→V2 (idempotent, có thể tiếp tục, từ chối CSDL không đúng V1).
* Quy tắc: dự báo đã lưu không UPDATE được (51040), dự báo thuộc vũ trụ tại ngày gốc (51041, 51043), dataset bất biến sau khi dùng (51007), sổ cái niêm phong (51045).
* Nhập liệu có sổ cái và từ chối chi tiết; hiệu chỉnh giá có lý do và nhật ký.
* 14 truy vấn mới (Q17–Q30); 8 truy vấn V1 được sửa (Q04, Q08, Q09, Q10, Q12, Q13, Q15, Q16).
* Bộ kiểm thử mới theo nhóm (`t_integrity`, `t_eval`, `t_proc`, `t_import`, `t_security`, `t_conc`, `t_migration`, `t_queries`, `t_demo`, `t_legacy_v1`, `t_docs`), kết quả máy-đọc-được.
* Tài liệu: kiểm toán nền, ma trận tích hợp nghiên cứu, chuẩn hoá, mã lỗi, giao dịch/đồng thời, bảo mật, chỉ mục/hiệu năng, sao lưu/khôi phục, sổ tay truy vấn, hướng dẫn demo, sổ tay vấn đáp, từ điển dữ liệu, ERD (khái niệm/logic/vật lý), báo cáo, bài trình bày.

### Sửa (so với V1; xem `docs/BASELINE_AUDIT.md`)
* 22 vấn đề được ghi nhận: 9 đã tái hiện, 10 xác nhận qua đọc mã, 3 chỉ phân tích mã (không gọi là “đã xác nhận”).
* `fn_CalculateReturn` tràn số (lỗi 8115) → kiểu trung gian rộng hơn.
* Nhánh savepoint vô hiệu dưới `XACT_ABORT ON` (mã chết) → `XACT_ABORT OFF` có chủ ý, đo bằng thí nghiệm.
* `usp_CompareModels` chấp nhận `'+1,2'` và báo sai mã cho `'1,,2'` → phân tích token nghiêm ngặt.

### Thay đổi hợp đồng có chủ ý (6 test V1 không còn áp dụng — `docs/V1_COMPATIBILITY.md`)
* `DailyPrice.BatchId NOT NULL`; số bảng; tập kết quả mở rộng của hai thủ tục; universe tại thời điểm; hiệu chỉnh giá cần lý do.

### Chưa được kiểm chứng (xem `docs/LIMITATIONS.md`)
* Nhiều instance/phiên bản SQL Server; point-in-time restore; leo thang khoá và thông lượng đồng thời cao; nâng cấp từ lược đồ 12 bảng.
