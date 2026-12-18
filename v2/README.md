## Ứng viên tích hợp V2.1 · chưa phát hành

Lõi V2 giữ 17 bảng, 21 FK, 31 CHECK, 15 trigger và 3 role. Số view / thủ tục / hàm lần lượt là 4 / 4 / 3 ở V1, 6 / 5 / 6 ở lõi V2 và 13 / 6 / 14 sau khi cài schema api. Hai user WITHOUT LOGIN thuộc các role hiện có. Có 11 màn hình, nhập CSV qua staging và kiểm tra Q17 sau demo 03.

Xem [cách chạy](app/README.md) và [quyết định phát hành](FINAL_RELEASE_AUDIT.md). Các số liệu và cổng kiểm thử bên dưới thuộc bản lõi trước tích hợp.

# MarketLab VN30 V2 — cơ sở dữ liệu quan hệ cho dữ liệu thị trường và đánh giá dự báo

Bài tập lớn **Cơ sở dữ liệu** (PTIT) — Lương Minh Quân, B24DCKD070. SQL Server / T-SQL. Nhánh: `improvement/marketlab-v2-database-hardening`. Bản V1 nằm nguyên vẹn ở thư mục gốc của repo (không sửa); toàn bộ V2 nằm trong thư mục `v2/`.

> **Dữ liệu công khai là dữ liệu MÔ PHỎNG** (8 mã `DEMO01–DEMO08`). Dữ liệu nghiên cứu thật bị giữ lại vì quyền phân phối chưa được xác lập (xem `LICENSE.md` ở gốc). Không có nội dung nào là khuyến nghị đầu tư.

**Bắt đầu ở đây:** [`START_HERE.md`](START_HERE.md).

## V2 làm gì

* Lưu giá ngày, vũ trụ chỉ số **theo thời điểm**, các lần chạy mô hình, dự báo xác suất tăng giá.
* **Một** định nghĩa đánh giá duy nhất (`fn_PredictionEvaluation(@AsOfDate)`): không dùng đồng hồ hệ thống, bảy trạng thái, điểm NULL (không phải 0) cho dự báo chưa đủ điều kiện.
* Toàn vẹn bằng PK/FK/CHECK/UNIQUE + 15 trigger set-based, mã lỗi riêng 51xxx (`docs/ERROR_CODES.md`).
* Nhập liệu có sổ cái (`ImportBatch`, `ImportReject`), nguồn gốc (SHA-256), nhật ký hiệu chỉnh giá.
* 30 truy vấn nghiệp vụ A/B/C có kết quả thực tế và phép tính độc lập (`docs/QUERY_HANDBOOK.md`).
* Giao dịch, savepoint, đồng thời (hai phiên thật, 5 mức cô lập, deadlock), phân quyền 3 vai trò, sao lưu/khôi phục.

## So sánh V1 → V2 (đo từ `sys.*` trên CSDL mới triển khai: `evidence/final/object_inventory.json`)

| Đối tượng | V1 | V2 |
|---|---|---|
| Bảng | 13 | 17 (16 thực thể + 1 staging) |
| Khoá ngoại | 16 | 21 |
| CHECK | 15 | 31 |
| Trigger | 10 | 15 |
| View / Thủ tục / Hàm | 4 / 4 / 3 | 6 / 5 / 6 |
| Chỉ mục phụ (ngoài PK/UQ) | 4 | 7 |
| Vai trò CSDL tự tạo | 0 | 3 |
| Truy vấn nghiệp vụ | 16 | 30 |

Kết quả kiểm thử, lỗi V1 đã tái hiện, cổng chấp nhận: xem `evidence/final/SUMMARY.md`, `docs/BASELINE_AUDIT.md`, `docs/GATES.md`. **Không có con số nào trong README này được nhập tay ngoài bảng trên, vốn lấy từ lần đo.**

## Bản đồ thư mục

| Đường dẫn | Nội dung |
|---|---|
| `sql/` | Nguồn T-SQL theo lớp (`00`…`08`) và `all_in_one.sql` (sinh tự động, `scripts/build_v2.py --check`) |
| `migrations/` | `V1_to_V2.sql` (có điều kiện tiên quyết, idempotent, có thể tiếp tục) |
| `data/sample/` | Dữ liệu mô phỏng (CSV + `tables.json`) |
| `queries/`, `scripts/build_queries.py` | Ngân hàng 30 truy vấn → `sql/07*.sql` |
| `demo/` | Kịch bản SSMS (5 demo) |
| `tests/` | Bộ kiểm thử (`run_suite.py`) |
| `scripts/` | Sinh/kiểm tra: build, ERD, benchmark, sao lưu, cổng công bố, bằng chứng |
| `docs/` | Tài liệu thiết kế, vận hành, vấn đáp; `docs/erd/` ERD (khái niệm, logic, vật lý) |
| `evidence/` | Bằng chứng đã chọn lọc (`final/`), benchmark, sao lưu/khôi phục |
| `report/`, `slides/` | Báo cáo học thuật (DOCX/PDF), bài trình bày (PPTX/PDF) |

## Kiểm tra nhanh

```powershell
sqlcmd -S localhost -E -C -I -b -f 65001 -i v2\sql\all_in_one.sql          # tạo CSDL demo MarketLabV2_Demo
sqlcmd -S localhost -E -C -I -b -f 65001 -d MarketLabV2_Demo -i v2\demo\00_preflight.sql
uv run --no-project --with pyodbc python v2\tests\run_suite.py              # toàn bộ test (CSDL tạm, tự dọn)
```

Giới hạn và những gì **chưa** được kiểm chứng: [`docs/LIMITATIONS.md`](docs/LIMITATIONS.md). Lịch sử thay đổi: [`CHANGELOG.md`](CHANGELOG.md).

## Ghi công và giấy phép
Giữ nguyên ghi công Lương Minh Quân và DATCOM Lab cùng thông báo VNstock trong `LICENSE.md` của repo gốc. Mười kho nghiên cứu được đọc ở mức **khái niệm**; không sao chép mã hay dữ liệu (`docs/RESEARCH_INTEGRATION_MATRIX.md`).
