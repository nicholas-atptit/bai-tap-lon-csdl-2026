## Lớp ứng dụng và demo

| Mã | Diễn giải |
|---|---|
| 52001 | Thiếu dataset hoặc danh sách mã |
| 52002 | Ngày đầu sau ngày cuối |
| 52003 | Dataset không tồn tại |
| 52004 | Token rỗng hoặc ký tự bất hợp lệ |
| 52005 | Cần 2–3 mã phân biệt |
| 52006 | Mã ngoài thị trường |
| 52007 | Không có phiên chung |
| 52900 | Chưa cài đúng lõi |
| 53017 | Q17 gặp giao dịch ngoài hoặc hết phiên trống |

HTTP 422 cho lỗi cấu trúc CSV, 413 khi vượt dung lượng hoặc số dòng, 403 khi origin bị chặn hoặc thiếu quyền, 404 với 51014 và 52003, 409 với 51052 và 51054, 422 với 51053. Lỗi kết nối trả 503. Tra request_id để đối chiếu log.

# ERROR_CODES — mã lỗi nghiệp vụ của MarketLab V2

Dải `51000–51999` (≥ 50000 là vùng dành cho ứng dụng của SQL Server). Mỗi mã được ném bằng `THROW` (state 1) và **được kiểm thử bằng cách bắt lỗi và so sánh số lỗi chính xác** (không chỉ “có lỗi”). Cột “Nơi ném” cho biết trigger (T), thủ tục (P). Số dòng tham chiếu `v2/sql/02_constraints_indexes.sql` và `06_stored_procedures.sql`.

Lỗi hệ thống thường gặp trong test: `547` (CHECK/FK), `2627`/`2601` (khoá/duy nhất), `1205` (deadlock), `1088` (không có quyền / không thấy đối tượng), `515` (NULL vào cột NOT NULL), `334` (OUTPUT không INTO trên bảng có trigger).

| Mã | Ý nghĩa | Nơi ném |
|---|---|---|
| 51001 | Giá không cùng thị trường/loại dữ liệu với dataset, hoặc ngày vượt `ObservedThrough` | T `tr_DailyPrice_Scope` (02:79); P `usp_InsertDailyPrice` (06:30,34) |
| 51002 | Dự báo sai lịch phiên/horizon/phạm vi/không ngoài mẫu; hoặc sai thị trường/loại dữ liệu | T `tr_ForecastOrigin_Eligibility`, `tr_Prediction_Eligibility`; P `usp_AddPrediction` |
| 51003 | Chỉ số/thành phần chỉ số không cùng thị trường | T `tr_StockIndex_Guard`, `tr_IndexMembership_Overlap` |
| 51004 | Khoảng hiệu lực thành viên chỉ số bị chồng lấn | T `tr_IndexMembership_Overlap` |
| 51005 | Loại model run không khớp loại dataset | T `tr_ModelRun_Guard` |
| 51006 | Run đã có dự báo là bất biến | T `tr_ModelRun_Guard` |
| 51007 | Ngữ nghĩa dataset (mã, thị trường, loại, cơ sở giá, đơn vị, `ObservedThrough`, cơ sở điều chỉnh) hoặc universe đã dùng là bất biến | T `tr_Dataset_Guard` |
| 51008 | Không đổi thị trường/loại mã đã có giá | T `tr_Stock_Guard` |
| 51009 | Định nghĩa mục tiêu đã dùng là bất biến | T `tr_TargetDefinition_Guard` |
| 51010 | OHLCV không hợp lệ | P `usp_InsertDailyPrice` |
| 51011 | Ngày không thuộc lịch phiên của dataset | P `usp_InsertDailyPrice` |
| 51012 | Khoá giá đã tồn tại với giá trị khác — cần `@AllowUpdate=1` và `@Reason` | P `usp_InsertDailyPrice` |
| 51013 | Ngày/xác suất dự báo không hợp lệ | P `usp_AddPrediction` |
| 51014 | Dataset/mã/model run không tồn tại | P (các thủ tục) |
| 51015 | Ngày mục tiêu khác ngày đã lưu; hoặc dự báo trùng khoá nhưng khác giá trị | P `usp_AddPrediction` |
| 51016 | Bộ lọc ngày/horizon không hợp lệ | P `usp_GetModelPerformance` |
| 51017 | Model/dataset không tồn tại, hoặc không có run khớp model/dataset/horizon | P `usp_GetModelPerformance` |
| 51018 | Danh sách run/khoảng ngày không hợp lệ: token rỗng, không phải số nguyên dương, trùng | P `usp_CompareModels` |
| 51019 | Cần 2–8 run tồn tại | P `usp_CompareModels` |
| 51020 | Không so sánh khác dataset hoặc định nghĩa mục tiêu | P `usp_CompareModels` |
| 51021 | Không có quan sát trưởng thành chung cho mọi run | P `usp_CompareModels` |
| 51022 | Thay đổi lịch làm sai horizon của dự báo đã lưu | T `tr_TradingDay_Guard` |
| 51040 | Dự báo đã lưu không được UPDATE (sửa phải qua DELETE + INSERT có thẩm quyền; DELETE bị chặn bằng phân quyền, không bằng trigger) | T `tr_Prediction_Immutable` |
| 51041 | Mã không thuộc universe của dataset tại ngày gốc (point-in-time) | T `tr_Prediction_Eligibility`; P `usp_AddPrediction` |
| 51043 | Thay đổi thành viên chỉ số làm dự báo đã lưu nằm ngoài universe | T `tr_IndexMembership_Dependents` |
| 51044 | Lô nhập không tồn tại / khác dataset / không còn OPEN | T `tr_DailyPrice_Scope`; P `usp_InsertDailyPrice` |
| 51045 | Lô nhập đã đóng/thất bại là bất biến | T `tr_ImportBatch_Seal` |
| 51046 | Sổ cái nhập chỉ thêm, không xoá | T `tr_ImportBatch_NoDelete` |
| 51047 | Nhật ký hiệu chỉnh giá chỉ thêm, không sửa/xoá | T `tr_PriceCorrectionLog_AppendOnly` |
| 51050 | `usp_ImportDailyPrices` phải chạy ngoài transaction (sổ cái phải bền) | P `usp_ImportDailyPrices` |
| 51051 | Tham số nhập không hợp lệ / không có dòng staging cho `StageKey` | P `usp_ImportDailyPrices` |
| 51052 | Nguồn có cùng SHA-256 đã được nhập vào dataset này | P `usp_ImportDailyPrices` (ghi vào sổ cái FAILED) |
| 51053 | Nhập bị huỷ (chế độ `ABORT`) vì có dòng bị từ chối; không ghi dòng nào | P `usp_ImportDailyPrices` |
| 51054 | Xung đột khoá đồng thời; thử lại | P `usp_ImportDailyPrices` |
| 51055 | Hiệu chỉnh giá cần lý do (`@Reason`) | P `usp_InsertDailyPrice` |
| 51100 | Xung đột khi nạp dữ liệu mẫu (mã hạt giống) | `03_insert_sample_data.sql` |

## Quy tắc diễn giải

* **Mức khả phục hồi.** Lỗi do thủ tục tự kiểm tra (ví dụ 51041 qua `usp_AddPrediction`) đến ở `XACT_STATE() = 1`: người gọi có thể tiếp tục. Lỗi do **trigger** `THROW` bên trong `TRY…CATCH` của người gọi đưa giao dịch về `XACT_STATE() = -1` (phải `ROLLBACK`); nếu không có `TRY…CATCH`, engine huỷ **toàn bộ** giao dịch. Chi tiết và số liệu đo ở `TRANSACTIONS_CONCURRENCY.md`.
* Ba mã 51052/51053/51054 được ghi vào cột lỗi của lô nhập thất bại (`ImportBatch.Status='FAILED'`) **trước** khi ném, nên bản ghi còn lại sau khi người gọi rollback (đã kiểm thử ở nhóm `IMP`).
* Thông báo hiện ASCII không dấu có chủ ý, để không phụ thuộc code page của máy khách; nhãn tiếng Việt có dấu nằm ở tài liệu và tên cột mô tả (`DEP-06` kiểm tra UTF-8 round-trip).
