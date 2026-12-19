# TESTING — cách chạy và đọc kết quả

## Yêu cầu
SQL Server (đã thử: 17.0.1165.4 Standard Developer, xác thực Windows, quyền sysadmin trên instance cục bộ), `sqlcmd`, ODBC Driver 18, Python qua `uv` (không `pip` vào hệ thống). Mọi test dùng **CSDL tạm có tên duy nhất** `MarketLabV2_t_<thời gian>_<nhãn>`; hàm `drop_db` chỉ xoá CSDL khớp mẫu tên đó **và** mang dấu ấn MarketLab, nên không thể chạm CSDL của người dùng.

## Lệnh
```powershell
# toàn bộ bộ test (vài phút)
uv run --no-project --with pyodbc python v2/tests/run_suite.py
# một vài nhóm
uv run --no-project --with pyodbc python v2/tests/run_suite.py --only t_eval,t_proc
# nhóm workstation (schema app, 16 truy vấn, đồng bộ, khám phá CSDL, nhập hai bước)
uv run --no-project --with pyodbc python v2/tests/run_suite.py --only t_workstation
# giữ lại CSDL tạm để soi
uv run --no-project --with pyodbc python v2/tests/run_suite.py --only t_eval --keep

# kiểm tra sinh tự động và cổng công bố
uv run --no-project python v2/scripts/build_v2.py --check
uv run --no-project python v2/scripts/build_queries.py --check
uv run --no-project python v2/scripts/check_v2_publication.py
```
Mã thoát ≠ 0 nếu có test **FAIL**. Kết quả nằm ở `v2/evidence/runs/<UTC>/` (`results.json`, `summary.txt`, `deploy_main.log`; thư mục `runs/` không được commit); bản đã chọn lọc để nộp ở `v2/evidence/final/`.

## Các nhóm test

| Nhóm (file) | Tiền tố ID | Nội dung |
|---|---|---|
| `t_integrity` | DEP, INT | triển khai, kiểm kê đối tượng, mọi ràng buộc/trigger với **mã lỗi chính xác**, dữ liệu nguyên vẹn sau test |
| `t_eval` | EVAL | định nghĩa đánh giá = oracle Python độc lập tại 5 AsOf; biên (p=0, p=1, p=ngưỡng, thiếu giá); `usp_CompareModels` |
| `t_proc` | PROC | thủ tục ghi: hợp đồng giao dịch (savepoint, trạng thái giao dịch), idempotence, thí nghiệm `XACT_ABORT` |
| `t_import` | IMP | nhập: 9 lý do loại, ABORT/SKIP, SHA, sổ cái bền, từ chối trong giao dịch |
| `t_security` | SEC | vai trò bằng `EXECUTE AS USER … WITHOUT LOGIN` |
| `t_conc` | CONC | hai phiên thật (luồng), chặn chứng minh bằng DMV, race ×8, 5 mức cô lập, deadlock + thử lại |
| `t_migration` | MIG | V1 → V2: không mất dữ liệu, trùng bản cài mới, idempotent, từ chối |
| `t_queries` | QRY | 30 truy vấn = phép tính Python độc lập; đối chứng âm; file SQL chạy trọn vẹn bằng `sqlcmd` |
| `t_demo` | DEMO | các file demo SSMS chạy và in đúng điều người trình bày sẽ nói |
| `t_legacy_v1` | COMPAT | 44 test V1 nguyên văn chạy trên V2: 38 PASS + 6 NOT APPLICABLE có giải thích |
| `t_docs` | DOCS | tài liệu đủ file; mọi ID test được trích dẫn có thật; ERD = lược đồ sống; mã lỗi được ghi tài liệu |

## Trạng thái và quy tắc

`PASS`, `FAIL`, `BLOCKED` (có chặn cụ thể), `NOT RUN` (chưa chạy/không áp dụng cho lần chạy này), `NOT APPLICABLE` (test cũ bị thay thế có giải thích). Mỗi bản ghi có: ID, mô tả, kỳ vọng, thực tế, trạng thái, thời điểm UTC, phiên bản SQL Server, SHA commit, file bằng chứng, lỗi. Không có số đếm nào được viết tay: mọi con số trong tài liệu tổng kết lấy từ `results.json`.

* **Oracle độc lập**: `v2/tests/independent_eval.py` và các hàm `oracles()` trong `t_queries.py` tính lại kết quả bằng Python thuần từ file fixture, không dùng SQL của hệ thống.
* **Đối chứng âm**: kiểm thử có đối chứng chứng minh lỗi V1 thực sự tái hiện (ví dụ `QRY-CTRL1`, `QRY-CTRL2`) và chữ ký so sánh lược đồ phát hiện được cột thêm vào.
* Các lần chạy đua (`CONC-04…08`) lặp 8 lần; test khẳng định bất biến, không khẳng định tỉ lệ.

## Benchmark và sao lưu (ngoài `run_suite.py`)
```powershell
uv run --no-project --with pyodbc python v2/scripts/benchmark.py --scales 10k,100k,1m --reps 5
uv run --no-project --with pyodbc python v2/scripts/backup_restore_demo.py
uv run --no-project --with pyodbc --with matplotlib python v2/scripts/build_erd.py
```
