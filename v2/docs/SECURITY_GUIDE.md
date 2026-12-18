# SECURITY_GUIDE — phân quyền, GRANT/DENY/REVOKE và kiểm thử `EXECUTE AS`

Phạm vi: **quyền ở mức CSDL (database roles)**. Script triển khai `07_security.sql` **không tạo login, không đặt mật khẩu, không ghi tên máy chủ/DSN** (kiểm thử `SEC-01`, `DEP-08`). Việc gán người dùng thật vào vai trò là việc của DBA khi triển khai thật.

## 1. Mô hình

Nguyên tắc: *lớp luật nghiệp vụ* = thủ tục + trigger. Vai trò chỉ chặn người dùng thường **đi vòng** qua `INSERT/UPDATE/DELETE` trực tiếp. Thủ tục và view thuộc `dbo`, nên **chuỗi sở hữu (ownership chaining)** cho phép chúng ghi/đọc bảng thay cho người gọi chưa có quyền bảng.

| Vai trò | Được | Bị `DENY` / không được |
|---|---|---|
| `ml_data_operator` (nạp dữ liệu) | `EXECUTE` `usp_InsertDailyPrice`, `usp_AddPrediction`, `usp_ImportDailyPrices`; `SELECT/INSERT/DELETE` bảng staging `stg.DailyPriceImport`; `SELECT` `vw_ImportBatchSummary`, `vw_DatasetCoverage` | `DENY INSERT,UPDATE,DELETE ON SCHEMA::dbo` (không ghi bảng trực tiếp); không đọc bảng gốc; không chạy thủ tục đánh giá |
| `ml_research_analyst` (phân tích) | `SELECT` các view đã duyệt (`vw_LatestStockPrice`, `vw_StudyUniverse`, `vw_VN30SnapshotJune2026`, `vw_ModelPerformance`, `vw_DatasetCoverage`) và hàm bảng (`fn_IndexMembersAsOf`, `fn_PredictionEvaluation`, `fn_EligiblePredictions`, `fn_ModelPerformance`); `EXECUTE` hàm vô hướng và `usp_GetModelPerformance`, `usp_CompareModels` | `DENY INSERT,UPDATE,DELETE ON SCHEMA::dbo`; không thấy bảng gốc; không gọi thủ tục ghi |
| `ml_examiner_readonly` (giám khảo) | `SELECT ON SCHEMA::dbo` (đọc mọi bảng/view/hàm); `EXECUTE` hàm vô hướng và hai thủ tục đọc | `DENY INSERT,UPDATE,DELETE,ALTER ON SCHEMA::dbo`; `DENY EXECUTE` ba thủ tục ghi |

**Giới hạn thừa nhận:** `db_owner`/`sysadmin` luôn qua được mọi trigger (kể cả `DISABLE TRIGGER`) — đó là bản chất của quyền DBA, không phải lỗi. Mô hình bảo vệ *người dùng nghiệp vụ*, không bảo vệ trước DBA độc hại.

## 2. GRANT / DENY / REVOKE — quy tắc ưu tiên (để trả lời vấn đáp)

* `DENY` **thắng** `GRANT`, kể cả khi `GRANT` đến từ vai trò khác mà người dùng cũng thuộc.
* `REVOKE` chỉ **gỡ** một `GRANT` hoặc `DENY` đã cấp; nó **không** là một lệnh cấm. Sau `REVOKE`, quyền trở về “không cấp”.
* Vì sao `DENY INSERT,UPDATE,DELETE ON SCHEMA::dbo` mà thủ tục vẫn ghi được? Chuỗi sở hữu: khi thủ tục và bảng cùng chủ (`dbo`), engine **không kiểm tra lại** quyền trên bảng cho lời gọi nằm trong thủ tục → quyền `EXECUTE` là đủ. (`SEC-05`, `SEC-09`).
* Chuỗi sở hữu **không** có tác dụng với SQL động (`EXEC(...)`): V2 không dùng SQL động trong thủ tục ghi.
* Lỗi `229` = bị từ chối quyền rõ ràng; `1088` = đối tượng không thấy/không đủ quyền (cũng được tính là từ chối trong test).

## 3. Kiểm thử — `EXECUTE AS USER … WITHOUT LOGIN`

Người dùng thử là *user không có login* (tạo trong CSDL tạm, tự dọn). Mỗi test chuyển ngữ cảnh bằng `EXECUTE AS USER`, thử hành động, rồi `REVERT`.

| ID | Khẳng định |
|---|---|
| SEC-01 | Script triển khai không tạo login/mật khẩu/credential |
| SEC-02 | Có đúng ba vai trò; triển khai không tạo user nào ngoài `dbo/guest/system` |
| SEC-03 | **Đối chứng**: người dùng không thuộc vai trò nào không đọc được bảng, view, không chạy được thủ tục |
| SEC-04 | Operator: không đọc bảng gốc; `INSERT/UPDATE/DELETE/TRUNCATE` trực tiếp bị từ chối |
| SEC-05 | Operator **nạp được** qua `usp_InsertDailyPrice` (chuỗi sở hữu); sổ cái ghi `ImportedBy = SUSER_SNAME()` của chính principal đó |
| SEC-06 | Operator tới được `usp_AddPrediction` (lỗi nghiệp vụ 51013 chứng minh thủ tục đã chạy, không phải 229) |
| SEC-07 | Operator không chạy thủ tục đánh giá, không đọc view đánh giá |
| SEC-08 | Operator không thể `DISABLE TRIGGER` hay `ALTER TABLE` → không vô hiệu hoá được luật nghiệp vụ |
| SEC-09 | Operator đưa dòng vào staging và chạy `usp_ImportDailyPrices` trọn vẹn; lô mang tên operator |
| SEC-10 | Analyst đọc các view/hàm đã duyệt và chạy thủ tục chỉ-đọc |
| SEC-11 | Analyst không đọc bảng gốc, không ghi, không gọi thủ tục ghi |
| SEC-12 | Examiner đọc mọi bảng/view và chạy thủ tục chỉ-đọc |
| SEC-13 | Examiner không ghi dưới bất kỳ hình thức nào (DML, TRUNCATE, ALTER, ba thủ tục ghi) |
| SEC-14 | Ngay cả đường ghi hợp lệ vẫn bị trigger/thủ tục chặn: không thể viết lại dự báo (lặp y hệt = no-op; giá trị khác = 51015) |
| SEC-15 | Sau mọi lần mạo danh phiên trở về `dbo` (không rò ngữ cảnh `EXECUTE AS`) |
| SEC-16 | `sys.fn_my_permissions` khớp: operator không có quyền trên `dbo.Prediction`; examiner chỉ `SELECT/REFERENCES` |

Kết quả thực: xem `v2/evidence/final/results.json` (nhóm `SEC`).

## 4. Dữ liệu và bí mật

* Không có mật khẩu, khoá API, chuỗi kết nối, đường dẫn riêng trong bất kỳ file bàn giao (`V2_PUBLICATION_CHECK` quét mẫu bí mật và đường dẫn tuyệt đối; xem `scripts/check_v2_publication.py`).
* Dữ liệu công khai **chỉ là dữ liệu mô phỏng** (`DEMO01–DEMO08`, `RightsStatus='SYNTHETIC_OWN'`). `CK_Dataset_Rights` không cho dán nhãn `REAL_PRIVATE` là `SYNTHETIC_OWN` (`INT-44`).
* `ImportBatch.ImportedBy` ghi `SUSER_SNAME()` — với user không login là chuỗi SID, với login thật là tên đăng nhập.

## 5. Điều chưa làm

* Không có mã hoá cột/TDE, không có row-level security, không có kiểm toán cấp server (SQL Server Audit) — nằm ngoài phạm vi môn học; ghi ở `LIMITATIONS.md`.
* Chưa thử với **login** Windows/SQL thật (chỉ user `WITHOUT LOGIN`): ngữ nghĩa quyền ở mức CSDL giống nhau nhưng `ImportedBy` sẽ là tên login.
