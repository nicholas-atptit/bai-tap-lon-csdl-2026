## Ứng viên tích hợp V2.1 · chưa phát hành

Lõi V2 giữ 17 bảng, 21 FK, 31 CHECK, 15 trigger và 3 role. Số view / thủ tục / hàm lần lượt là 4 / 4 / 3 ở V1, 6 / 5 / 6 ở lõi V2 và 13 / 6 / 14 sau khi cài schema api. Hai user WITHOUT LOGIN thuộc các role hiện có. Có 11 màn hình, nhập CSV qua staging và kiểm tra Q17 sau demo 03.

Xem [cách chạy](app/README.md) và [quyết định phát hành](FINAL_RELEASE_AUDIT.md). Các số liệu và cổng kiểm thử bên dưới thuộc bản lõi trước tích hợp.

# START_HERE — năm việc cần làm

Yêu cầu: SQL Server (đã kiểm chứng trên 17.0 Developer; phiên bản khác **chưa** kiểm chứng), SSMS hoặc `sqlcmd`, quyền tạo CSDL. Để chạy test: [`uv`](https://docs.astral.sh/uv/) và ODBC Driver 18 for SQL Server. Không cần cài gói Python vào hệ thống.

## 1. Cài đặt
* **SSMS:** mở `v2/sql/all_in_one.sql`, chạy (F5). Tạo CSDL `MarketLabV2_Demo` và nạp dữ liệu mô phỏng. Chạy lại an toàn (không bao giờ DROP); từ chối tiếp quản một CSDL cùng tên không phải MarketLab 2.0.
* **Dòng lệnh:** `sqlcmd -S localhost -E -C -I -b -f 65001 -i v2\sql\all_in_one.sql` (`-I` bắt buộc cho chỉ mục có điều kiện).
* Nâng cấp từ CSDL V1: `docs/MIGRATION_GUIDE.md`.

## 2. Chạy demo (8–10 phút)
Làm theo `docs/DEMO_GUIDE.md`; các file ở `v2/demo/`: `00_preflight`, rồi năm demo theo thứ tự `01_integrity` → `06_sql_complexity` → `04_transactions` → `02_pit_evaluation` → hai cửa sổ `04b`/`04c`; tuỳ chọn `03_import_ledger`, `05_security`. `MASTER_DEMO.sql` chạy các phần đơn trong một phiên (sinh bởi `scripts/build_master_demo.py`; không gồm phần hai cửa sổ).

## 3. Kiểm tra CSDL
```powershell
uv run --no-project --with pyodbc python v2\tests\run_suite.py                # toàn bộ test
uv run --no-project --with pyodbc python v2\tests\run_suite.py --only t_eval   # một nhóm
uv run --no-project python v2\scripts\build_v2.py --check                       # file sinh ra khớp nguồn
uv run --no-project python v2\scripts\check_v2_publication.py                   # cổng an toàn công bố
```
Test tạo CSDL tạm tên `MarketLabV2_t_<thời gian>_<nhãn>` rồi xoá; **không** chạm CSDL nào khác. Kết quả của lần chạy đầy đủ đã chọn lọc: `evidence/final/SUMMARY.md` và `results.json`. Hướng dẫn chi tiết: `docs/TESTING.md`.

## 4. Đọc báo cáo
1. `report/BAO_CAO_MarketLab_V2.docx|pdf` — báo cáo học thuật tiếng Việt (23 mục); `slides/TRINH_BAY_MarketLab_V2.pptx|pdf` — bài trình bày; `RELEASE_MANIFEST.md` — danh sách tệp kèm SHA-256.
2. Tài liệu kỹ thuật theo thứ tự gợi ý: `docs/BASELINE_AUDIT.md` → `docs/NORMALIZATION_DESIGN.md` (+ `docs/erd/`) → `docs/EVALUATION_DEFINITION.md` → `docs/QUERY_HANDBOOK.md` → `docs/TRANSACTIONS_CONCURRENCY.md` → `docs/SECURITY_GUIDE.md` → `docs/INDEXING_PERFORMANCE.md` → `docs/LIMITATIONS.md`.
3. Cổng chấp nhận G1–G14 và trạng thái trung thực: `docs/GATES.md`.

## 5. Chuẩn bị vấn đáp
* `docs/DEFENSE_HANDBOOK.md` — 64 câu hỏi/trả lời chia ba nhóm cơ bản/trung bình/nâng cao, có bằng chứng kèm theo.
* `docs/QUERY_HANDBOOK.md` — mỗi truy vấn có câu hỏi vấn đáp riêng.
* Đọc kỹ `docs/LIMITATIONS.md` và nói các giới hạn **trước** khi hội đồng hỏi.

> Dữ liệu là mô phỏng; không phải khuyến nghị đầu tư; dữ liệu nghiên cứu thật không có trong repo này.
