# LIMITATIONS — những gì V2 KHÔNG làm hoặc KHÔNG được xác minh

Danh sách này cố ý đặt trước mọi tuyên bố về thành tích. Mục nào ghi **NOT VERIFIED** nghĩa là tôi không chạy kiểm chứng; **BLOCKED** nghĩa là có chặn cụ thể.

## Dữ liệu và quyền sử dụng
* Mọi dữ liệu công khai là **mô phỏng** (`DEMO01–DEMO08`). Dữ liệu nghiên cứu thật bị giữ lại: quyền phân phối **chưa được xác lập** (BLOCKED, theo `LICENSE.md` của repo). Không có kết quả nào trong tài liệu là bằng chứng về thị trường thật.
* Nhánh `origin/feature/marketlab-working-product` chứa dữ liệu nghiên cứu thật và **không** được dùng.
* Không có khuyến nghị đầu tư; nhãn tăng/giảm chỉ để minh hoạ SQL.
* Cơ sở điều chỉnh giá mặc định `UNKNOWN`: V2 không giả định giá đã điều chỉnh cổ tức/chia tách.

## Kỹ thuật
* **Một instance, một máy, một phiên bản engine** (SQL Server 17.0.1165.4 Standard Developer). Không thử trên 2019/2022, Express, Azure SQL, Linux, Availability Group, replica. Tương thích với phiên bản khác: **NOT VERIFIED**.
* Cạnh tranh (`CONC-*`): mỗi race được chạy **8 lần** trên một instance; chứng minh bất biến (không bao giờ hỏng dữ liệu), không phải thông lượng. Leo thang khoá dưới tải và đồng thời cao: **NOT VERIFIED** (`CONC-20`).
* Benchmark: dữ liệu mô phỏng đều, **cache ấm**, một lần chạy mỗi cấu hình; không có I/O vật lý lạnh; chi phí ghi của chỉ mục **không kết luận được**; `IX_ModelRun_Model` **không được benchmark chứng minh**; nguyên nhân chậm 12× của truy vấn B10 khi thiếu `IX_Prediction_Date` **chưa điều tra** (`INDEXING_PERFORMANCE.md`).
* Sao lưu/khôi phục: chỉ full backup `COPY_ONLY` vào CSDL cô lập; **point-in-time restore NOT VERIFIED**; tệp `.bak` của lần chạy mẫu còn trong thư mục sao lưu của instance (script không có quyền xoá).
* Bảo mật: chỉ vai trò mức CSDL, thử bằng user `WITHOUT LOGIN`. Không TDE, không Row-Level Security, không SQL Server Audit, không login thật. `db_owner`/`sysadmin` luôn qua được trigger.
* Chuẩn hoá: phân tích **bằng tay**; `DailyPrice` vi phạm BCNF có chủ ý (`BatchId → DatasetId`); `ImportBatch` có bộ đếm dẫn xuất được bảo vệ bằng CHECK (`NORMALIZATION_DESIGN.md`). Không khẳng định BCNF cho toàn bộ lược đồ.
* Migration: V1 → V2 đã kiểm thử; **12 bảng → V1 → V2 chưa kiểm thử**; không có downgrade.
* Hiệu chỉnh xác suất (Q30) và so sánh mô hình (Q23) không có khoảng tin cậy hay kiểm định; mẫu nhỏ chỉ được gắn cờ.

## Nghiên cứu
* `RESEARCH_INTEGRATION_MATRIX.md` là bản đọc **khái niệm** từ README/manifest của 10 repo (commit đã ghi); tôi không chạy lại hay xác minh kết quả thực nghiệm của các bài, không trích chúng như tài liệu tham khảo học thuật. Các repo không có giấy phép mở → chỉ tham chiếu ý tưởng.
* Một số repo đã có commit mới hơn commit đã đọc; những thay đổi đó không được xét.

## Kiểm toán V1
* B-18, B-19, B-20 chỉ là **phân tích mã** (CODE-ANALYSIS ONLY), chưa tái hiện — không được coi là lỗi đã xác nhận.

## Phạm vi sản phẩm
* Không có giao diện, ứng dụng web, pipeline học máy hay mô hình; đây là hệ CSDL quan hệ T-SQL.
* `scripts/import_data.py` (V1) giữ nguyên; V2 nhập dữ liệu bằng `usp_ImportDailyPrices` + bảng staging. Việc tăng cường `import_data.py` bản V1 **không** thực hiện (V1 bất biến).
