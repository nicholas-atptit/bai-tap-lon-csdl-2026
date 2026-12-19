## Bảo vệ trong 8 phút

1. Phút 0–1. Kiểm tra MSSQLSERVER, chạy .\v2\app\Start-MarketLab.ps1 sau khi chuẩn bị theo [hướng dẫn](../app/README.md). Trong SSMS mở demo/00_preflight.sql. Sau cài api, tổng view / procedure / function là 13 / 6 / 14.
2. Phút 1–2. Mở erd/physical_erd.pdf, giải thích 16 bảng dbo và bảng staging. Chỉ khóa ghép của DailyPrice. Chạy SELECT COUNT_BIG(*) FROM dbo.DailyPrice so với Tổng quan. Đối chiếu SELECT TradeDate,ClosePrice,Volume FROM dbo.DailyPrice WHERE DatasetId=1 AND StockId=1 ORDER BY TradeDate với DEMO01.
3. Phút 2–4. Chạy 01_integrity.sql và 04_transactions.sql trước khi nhập. Cho xem lỗi 547, 51040 và XACT_STATE. Trong Quản lý dữ liệu chọn sandbox 3, ABORT, nhập hai file UTF-8 riêng bên dưới. Kiểm tra CLOSED, FAILED và giá không tăng khi lỗi. Gửi lại file đầu để kiểm tra 51052.
4. Phút 4–6. Xem lịch sử, chạy Q17 riêng từ sql/07_business_queries.sql và so sánh số dòng trước và sau rollback. Chạy 02_pit_evaluation.sql, so sánh ELIGIBLE và IMMATURE với Dự báo cùng run và AsOfDate.
5. Phút 6–8. Bật Ctrl+M và chạy đoạn SQL dưới đây. Chỉ operator và logical reads thực tế, so với B3 trong evidence/benchmark/RESULTS.md. Mẫu nhỏ có thể chọn scan. Dừng ứng dụng bằng Ctrl+C.

~~~sql
SET STATISTICS IO ON;
SELECT StockId,ClosePrice FROM dbo.DailyPrice WHERE DatasetId=1 AND TradeDate='20250102';
SET STATISTICS IO OFF;
~~~

~~~csv
Ticker,TradeDate,Open,High,Low,Close,Volume
DEMO03,2025-01-03,10,11,9,10.5,500
~~~

~~~csv
Ticker,TradeDate,Open,High,Low,Close,Volume
DEMO04,2025-01-03,10,11,9,10,100
DEMO05,2025-01-03,10,9,11,10,100
~~~

Nếu UI lỗi, dùng SSMS với demo/MASTER_DEMO.sql rồi 03_import_ledger.sql và Q17. Nếu SQL Server không kết nối được, cả hai đường demo đều bị chặn.

# DEMO_GUIDE — kịch bản trình diễn 8–10 phút trong SSMS

Mọi file ở `v2/demo/`. Mỗi file được `t_demo.py` chạy thật trên CSDL tạm với khẳng định chính xác (`DEMO-00 … DEMO-08`, `DEMO-99`); lời thoại chỉ nói điều test đã kiểm chứng. Kết quả thật đã ghi ở `v2/evidence/final/demo_outputs/` (đã ẩn tên đăng nhập Windows/tên máy).

**Hai cách chạy.** (a) *Một cửa sổ, một lần bấm:* `MASTER_DEMO.sql` (sinh tự động từ các file lẻ; không để lại thay đổi dữ liệu — `DEMO-07`, `DEMO-08`). (b) *Từng demo riêng* theo bảng dưới (khuyến nghị khi trình bày: dừng ở từng bước để giải thích).

## Chuẩn bị (trước giờ trình bày)
1. Mở `v2/sql/all_in_one.sql` trong SSMS và chạy **một lần** (tạo `MarketLabV2_Demo` và nạp dữ liệu mô phỏng; không dùng lệnh riêng của SQLCMD nên không cần bật chế độ SQLCMD). Hoặc: `sqlcmd -S localhost -E -C -I -b -f 65001 -i v2\sql\all_in_one.sql`.
2. Chạy `00_preflight.sql`: `MarketLabSchema 2.0`, `COMPLETE`, 17 bảng, 6 view, 5 thủ tục, 6 hàm, 15 trigger bật, 3 dataset `SYNTHETIC_OWN`, 482 dự báo.
3. Cho Demo 5 mở **hai cửa sổ truy vấn** (A và B) trên cùng CSDL.

> `all_in_one.sql` chạy lại an toàn nhưng **không** đặt lại dữ liệu (không bao giờ DROP). Demo 1, 2, 4, 5 và `MASTER_DEMO.sql` không để lại thay đổi; `03_import_ledger.sql` ghi các lô nhập vào dataset 3 (sandbox) và chạy lại được. Muốn trạng thái sạch tuyệt đối: tự `DROP DATABASE [MarketLabV2_Demo]` (chỉ khi chắc đó là CSDL demo do script tạo) rồi chạy lại `all_in_one.sql`. Script từ chối tiếp quản CSDL cùng tên không mang dấu ấn MarketLab 2.0.

## Trình tự (≈ 9 phút)

| # | Demo | File | Thời lượng |
|---|---|---|---|
| 0 | Kiểm tra trước | `00_preflight.sql` | 0:30 |
| 1 | Thiết kế và toàn vẹn | `01_integrity.sql` | 1:30 |
| 2 | Truy vấn SQL phức tạp | `06_sql_complexity.sql` | 2:00 |
| 3 | Thủ tục và giao dịch | `04_transactions.sql` | 1:30 |
| 4 | Đúng đắn thời gian (point-in-time) | `02_pit_evaluation.sql` | 2:00 |
| 5 | Đồng thời: hai phiên thật | `04b_session_A.sql` + `04c_session_B.sql` | 2:00 |
| (+) | Nhập liệu có sổ cái | `03_import_ledger.sql` | tuỳ chọn |
| (+) | Phân quyền | `05_security.sql` | tuỳ chọn |

---

### Demo 1 — Thiết kế và toàn vẹn (`01_integrity.sql`)
* **Câu hỏi nghiệp vụ:** Dữ liệu có thể bị làm bẩn bằng cách nào, và CSDL ngăn ra sao?
* **SQL:** tám lệnh sai, mỗi lệnh bọc `TRY…CATCH` và in mã lỗi: OHLCV sai (51010), ngày ngoài lịch (51011), mã ngoài universe (51041), sửa dự báo (51040), thành viên chồng lấn (51004), thu hẹp thành viên làm mồ côi dự báo (51043), trùng khoá (2627), CHECK quyền dữ liệu (547).
* **Giải thích:** 51xxx = quy tắc do trigger/thủ tục thi hành (`ERROR_CODES.md`); 2627/547 = ràng buộc khai báo. *Khai báo khi biểu diễn được; trigger chỉ cho quy tắc liên bảng.*
* **Kết quả mong đợi = thực tế (đã kiểm chứng):** tám lỗi đúng thứ tự `51010, 51011, 51041, 51040, 51004, 51043, 2627, 547`; sau đó vẫn 482 dự báo, 0 giá ở sandbox.
* **Nói gì:** “Em thử tám cách sai; mỗi cách bị chặn bằng đúng một mã. Cuối cùng em đếm lại: không có gì thay đổi.”
* **Giảng viên có thể hỏi:** Vì sao dùng trigger cho 51041 mà không dùng FK? Trigger có xử lý nhiều dòng không? (`DEFENSE_HANDBOOK.md` câu 8, 26, 27.)
* **Nếu lỗi:** dòng `UNEXPECTED` nghĩa là CSDL không ở trạng thái gốc — chạy `00_preflight.sql`; nếu số dự báo ≠ 482, tạo lại CSDL demo.

### Demo 2 — Truy vấn SQL phức tạp (`06_sql_complexity.sql`)
* **Câu hỏi nghiệp vụ:** Nhóm (dataset, ngành) nào đủ lớn để báo cáo; phiên nào bất thường so với chính mã đó; vì sao kiểm tra “không thuộc tập” phải dùng NOT EXISTS?
* **SQL (4 phần):** (A) JOIN 4 bảng + `GROUP BY` + `HAVING COUNT_BIG(*)>=120`, kèm A2 không `HAVING` để thấy `HAVING` loại gì; (B) truy vấn con tương quan; (C) `UNION` so với `UNION ALL`; (D) `NOT IN` so với `NOT EXISTS` khi cột con có NULL.
* **Giải thích:** `WHERE` lọc *dòng* trước khi gom; `HAVING` lọc *nhóm* sau khi tính tổng hợp. `LEFT JOIN Industry` giữ mã chưa có ngành. `UNION` khử trùng nên 16, `UNION ALL` giữ 32.
* **Kết quả thực tế:** A có 3 dòng (140, 140, 138 dòng giá); A2 có 4 dòng — nhóm 116 dòng bị `HAVING` loại. B: ví dụ `DEMO01 2025-02-17 17400 so với 14400.00`. C: `UNION 16`, `UNION ALL 32`. D: `NOT IN 0`, `NOT EXISTS 1`.
* **Nói gì:** “Cùng một câu hỏi về ngành chưa dùng, `NOT IN` trả 0 vì có một NULL; `NOT EXISTS` trả đúng 1.”
* **Có thể hỏi:** WHERE khác HAVING? UNION khác UNION ALL? EXISTS khác IN? (câu 9–13).
* **Nếu lỗi:** kết quả A khác 3 dòng ⇒ dữ liệu gốc đã bị sửa; demo này chỉ đọc nên chạy lại sau khi tạo lại CSDL.

### Demo 3 — Thủ tục và giao dịch (`04_transactions.sql`)
* **Câu hỏi nghiệp vụ:** Khi một thao tác lỗi giữa chừng, điều gì xảy ra với công việc đã làm?
* **SQL:** trong giao dịch của người gọi: (A) việc 1 hợp lệ rồi thủ tục lỗi → `XACT_STATE=1`, `ROLLBACK` về savepoint, việc 1 còn; (B) `INSERT` thô vi phạm trigger → `XACT_STATE=-1` (hỏng), chỉ còn `ROLLBACK`; (C) thủ tục kiểm tra trước nên lỗi trigger đến dưới dạng khả phục hồi; cuối cùng `ROLLBACK` và đếm lại.
* **Kết quả thực tế:** `51012; XACT_STATE=1`, `51041; XACT_STATE=-1`, `51041; XACT_STATE=1`; `Work1StillThere = 20.500000` trong giao dịch; sau ROLLBACK: 0 dòng còn lại.
* **Nói gì:** “Lỗi trong thủ tục: có thể quay về savepoint. Lỗi từ trigger: giao dịch hỏng, chỉ ROLLBACK. Vì vậy thủ tục V2 kiểm tra trước luật của trigger.”
* **Có thể hỏi:** ACID? Savepoint? TRY/CATCH? Sau ROLLBACK còn gì? (câu 19–22, 46, 47).
* **Nếu lỗi:** giao dịch còn mở? chạy `IF @@TRANCOUNT>0 ROLLBACK;` rồi chạy lại từ đầu file.

### Demo 4 — Đúng đắn thời gian (`02_pit_evaluation.sql`)
* **Câu hỏi nghiệp vụ:** Dự báo chưa trưởng thành, hoặc thiếu giá cuối kỳ, có bị chấm sai không?
* **SQL:** (A) thành viên theo ngày so với danh sách cuối kỳ áp ngược; (B) cùng một run tại ba `AsOfDate`; (C) bảng điểm kèm kế toán loại trừ; (D) `AsOf` 2025-01-01: chỉ số **NULL**, không phải 0; (E) so sánh hai mô hình chỉ trên tập chung; (F) danh sách run có token rỗng bị từ chối (51018).
* **Kết quả thực tế:** ngày 03/01 → 7/7/1 và 20/01 → 6/7/2 (danh sách cuối kỳ cho đáp án sai); độ trưởng thành 16 chấm được/113 chưa trưởng thành tại 10/01, 128/1 tại 31/01; `DEMO_MODEL1_H5 | 129 | 0 | .000000 | NULL | NULL` tại 01/01; run 3 chấm 106, run 4 chấm 100, so trên 100 chung; `error 51018`.
* **Nói gì:** “Không có đồng hồ ẩn: người gọi đưa `AsOfDate`. Không đủ điều kiện thì điểm là NULL — không bịa số 0.”
* **Có thể hỏi:** AsOfDate là gì? Vì sao thiếu giá không là 0? Vì sao so sánh mô hình trên tập chung? Dữ liệu thật hay mô phỏng? (câu 16–18, 34, 35, 38, 39).
* **Nếu lỗi:** file chỉ đọc; nếu số khác, kiểm tra dataset có bị sửa không (`00_preflight.sql`).

### Demo 5 — Đồng thời: hai cửa sổ thật (`04b_session_A.sql`, `04c_session_B.sql`)
* **Câu hỏi nghiệp vụ:** Hai nhân viên cùng nhập một giá cùng lúc thì sao?
* **Cách chạy:** Cửa sổ A: chạy STEP 1 của `04b` (mở giao dịch, nạp giá, **chưa kết thúc**; ghi lại SPID). Cửa sổ B: chạy `04c` — nó **đứng chờ**. (Tuỳ chọn, cửa sổ thứ ba: chạy truy vấn `sys.dm_exec_requests` trong chú thích đầu `04c` để thấy `blocking_session_id` = SPID của A.) Quay lại A, chạy STEP 2 (`ROLLBACK`). B tiếp tục, in `B waited for A, then wrote its own row`, hiện `BsOwnClose = 31.500000`, rồi tự `ROLLBACK`.
* **Kết quả đã kiểm chứng (test tự động dùng hai phiên thật + một phiên giám sát):** `DMV` cho thấy B bị chặn; B chờ ≥ 3 s; sau khi A kết thúc B hoàn tất; số giá và số lô ở sandbox **không đổi** so với trước demo (không để lại gì) — `DEMO-04b`.
* **Vì sao kết thúc bằng ROLLBACK:** sổ cái nhập chỉ thêm, không xoá (51046); nếu A `COMMIT`, một lô `MANUAL_ENTRY` đang mở và một dòng giá sẽ ở lại sandbox vĩnh viễn. Kết cục `COMMIT` (B nhận lỗi `51012`, giá của A còn nguyên — không mất cập nhật) đã được chứng minh riêng bằng `CONC-02` và có thể nêu bằng lời.
* **Nói gì:** “Phiên A giữ khoá trên lô thủ công đang mở và khoá phạm vi của khoá giá; B bị chặn thật (em thấy trong DMV), không bị mất dữ liệu. Khi A kết thúc, B mới đi tiếp.”
* **Có thể hỏi:** Deadlock là gì? Các mức cô lập? Vì sao deadlock không nằm trong demo trực tiếp (thời điểm không ổn định; đã chứng minh ở `CONC-18`)? (Mục E của `DEFENSE_HANDBOOK.md`.)
* **Nếu lỗi:** B không chờ ⇒ A đã kết thúc sớm: chạy lại STEP 1 rồi mới chạy B. B báo hết hạn khoá (1222) ⇒ A để quá 60 s: chạy lại. Có giao dịch mở sót ở một cửa sổ ⇒ chạy `IF @@TRANCOUNT>0 ROLLBACK;` ở cửa sổ đó.

### Tuỳ chọn
* **`03_import_ledger.sql`:** chế độ ABORT từ chối cả lô (51053) và vẫn ghi lô `FAILED` với 4 dòng bị loại; chế độ SKIP nhận 2, loại 4 (`BAD_NUMBER`, `UNKNOWN_TICKER`, `NOT_TRADING_DAY`, `OHLC_INVALID`); cùng SHA-256 → 51052; chạy lại: 0 nhận / 2 đã có.
* **`05_security.sql`:** operator `229/229/OK/1088`; analyst đọc được view (4 dòng) nhưng `229/229`; examiner thấy 482 dự báo nhưng không ghi được.

## Điều **không** nói
Không nói “hệ thống dự đoán thị trường”; không nói kết quả mô phỏng có giá trị đầu tư; không nói đã kiểm thử trên nhiều phiên bản SQL Server (xem `LIMITATIONS.md`). Nếu mất kết nối SQL Server: mở `evidence/final/demo_outputs/*.txt` và nói rõ đó là kết quả đã ghi.

## Buổi trình diễn 10–15 phút với ứng dụng workstation (tiếng Anh)

Trình bày theo màn hình, mỗi màn hình trả lời một yêu cầu của đề bài. Mọi con số trên màn hình đọc trực tiếp từ SQL Server.

| Phút | Thao tác | Yêu cầu đề bài được chứng minh |
|---|---|---|
| 0–1 | Mở http://127.0.0.1:8000/ — **Command center**. Chỉ ra 8 KPI, card synchronization, worker heartbeat (IDLE), bảng run log. | Ứng dụng hoạt động; ≥30 dòng dữ liệu; kết nối SQL Server thật |
| 1–2 | **Database explorer**: mở `dbo` → 16 bảng; mở một bảng → tab Columns / Constraints / Indexes; bấm Load ở Foreign-key relationships và Programmable objects. | ≥6 bảng nghiệp vụ; PK/FK/UNIQUE/NOT NULL/DEFAULT/CHECK; chỉ mục |
| 2–4 | **Query library**: lọc theo category, mở W01 (LIKE), W05 (GROUP BY + HAVING), W06 (RIGHT JOIN), W11 (FULL OUTER JOIN + UNION), W09 (INTERSECT), W10 (EXCEPT), W08 (TOP PERCENT); đổi tham số và bấm Run; bấm Export CSV/XLSX. | ≥10 truy vấn nghiệp vụ; đủ cấu trúc SQL yêu cầu; xuất dữ liệu |
| 4–5 | **Stored procedures**: mở danh mục, chạy `api.usp_CompareStocks` với dataset 1 và `DEMO01,DEMO02`. **Functions**: đánh giá `dbo.fn_CalculateReturn` với 100 và 110 → 10. | ≥3 thủ tục; ≥2 hàm |
| 5–6 | **Reports & views**: chọn `app.vw_Dashboard` → Preview và Definition. | ≥3 view báo cáo |
| 6–8 | **Integrity & transactions**: bấm Run all → 8 dòng; chỉ mã lỗi engine trả về (2627, 547, 515) và COMMIT để lại 1 dòng trong `app.TransactionDemoLog`, ROLLBACK không để lại. **Index performance**: chạy INDEXED rồi SCAN, so logical reads. | Ràng buộc; BEGIN TRAN/COMMIT/ROLLBACK; chỉ mục và STATISTICS IO |
| 8–10 | **Synchronization**: giải thích nguồn VNDIRECT, worker heartbeat, run log (21,316 dòng đã lấy, 2 dòng bị từ chối). Bấm Synchronize now nếu mạng sẵn sàng: 0 dòng mới. | Dữ liệu thị trường thật; đồng bộ tự động |
| 10–12 | **Market data**: lưới 30 mã VN30 sắp theo số phiên, mở ACB xem lịch sử + biểu đồ; **Import & export**: Validate một tệp CSV (xem trước chưa ghi), rồi Commit hoặc Discard. | Ứng dụng quản trị dữ liệu hoàn chỉnh; nhập giao dịch hai bước |
| 12–13 | **UI → SQL map**: mỗi màn hình gọi view/thủ tục nào. **Database explorer** mở `app.QueryLibrary` để thấy câu SQL được lưu trong bảng. | Không có số liệu nào bịa: mọi số đến từ đối tượng SQL nêu tên được |

Câu hỏi dự phòng: «Làm sao biết con số trên màn hình đúng?» → mở SQL provenance dưới mỗi màn hình, rồi chạy truy vấn `COUNT_BIG(*)` tương ứng trong SSMS; test `WS-*` so sánh từng endpoint với phép tính SQL độc lập. «Dữ liệu thật có được phép dùng?» → `RightsStatus = PUBLIC_ENDPOINT_RIGHTS_UNVERIFIED`, nhà cung cấp giữ quyền, mô hình bị chặn trên dataset này.
