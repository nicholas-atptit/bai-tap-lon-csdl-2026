# DEMO_GUIDE — kịch bản trình diễn 8–10 phút trong SSMS

Mọi file nằm ở `v2/demo/`. Mỗi file được `t_demo.py` chạy thật trên CSDL tạm với các khẳng định chính xác (`DEMO-00 … DEMO-05`, `DEMO-99`); lời thoại dưới đây chỉ nói những gì test đã kiểm chứng. Kết quả mẫu đã ghi ở `v2/evidence/final/demo_outputs/` (đã ẩn tên đăng nhập Windows/tên máy).

## Chuẩn bị (trước giờ trình bày)
1. Mở SSMS, kết nối instance cục bộ. Mở `v2/sql/all_in_one.sql` và chạy **một lần** (tạo CSDL `MarketLabV2_Demo` và nạp dữ liệu mô phỏng; file không dùng lệnh riêng của SQLCMD nên không cần bật chế độ SQLCMD). Với `sqlcmd` dùng `-I`: `sqlcmd -S localhost -E -C -I -b -f 65001 -i v2\sql\all_in_one.sql`.
2. Chạy `v2/demo/00_preflight.sql`: thấy `MarketLabSchema 2.0`, `MarketLabDeployState COMPLETE`, 17 bảng, 6 view, 5 thủ tục, 6 hàm, 15 trigger đang bật, 3 dataset `SYNTHETIC_OWN`, 482 dự báo.
3. Với Demo 4 mở **hai cửa sổ truy vấn** (A và B) trên cùng CSDL.

> `all_in_one.sql` chạy lại an toàn nhưng **không** đặt lại dữ liệu (không bao giờ DROP). Các demo 1, 2, 4, 5 không để lại thay đổi; demo 3 để lại các lô nhập và chạy lại được (lần hai báo “đã có”). Muốn trạng thái sạch tuyệt đối, hãy tự xoá CSDL demo (`DROP DATABASE [MarketLabV2_Demo]`, chỉ khi chắc đó là CSDL demo do script tạo) rồi chạy lại `all_in_one.sql`. Script từ chối tiếp quản CSDL cùng tên không mang dấu ấn MarketLab 2.0.

## Trình tự (tổng ~9 phút)

| # | File | Thời lượng | Thông điệp | Điều khán giả thấy (đã kiểm chứng) |
|---|---|---|---|---|
| 0 | `00_preflight.sql` | 0:30 | Hệ đã sẵn sàng, có đối tượng đúng số lượng | 17/6/5/6/15 đối tượng; 3 dataset mô phỏng |
| 1 | `01_integrity.sql` | 2:00 | Tám cách làm bẩn dữ liệu đều bị chặn, **đúng mã lỗi** | 51010, 51011, 51041, 51040, 51004, 51043, 2627, 547 theo thứ tự; sau đó vẫn 482 dự báo, 0 giá ở sandbox |
| 2 | `02_pit_evaluation.sql` | 2:00 | Universe tại thời điểm + đánh giá có AsOfDate tường minh | 03/01: 7/7/1; 20/01: 6/7/2 (danh sách cuối kỳ cho đáp án sai); trưởng thành 16/113 → 128/1; ngày 01/01 → chỉ số **NULL**, không phải 0; so sánh trên tập chung 106 vs 100; AsOf rỗng → 51018 |
| 3 | `03_import_ledger.sql` | 1:30 | Nhập liệu có sổ cái, có từ chối chi tiết, không nuốt lỗi | ABORT → 51053 + lô FAILED với 4 dòng bị từ chối; SKIP: nhận 2, từ chối 4 (4 lý do); cùng SHA → 51052; chạy lại: 0 nhận / 2 đã có |
| 4 | `04_transactions.sql` rồi `04b_session_A.sql` + `04c_session_B.sql` | 2:00 | Giao dịch: lỗi thủ tục → savepoint; lỗi trigger → giao dịch hỏng (−1); hai cửa sổ: B **chờ** A | `51012; XACT_STATE=1`, `51041; XACT_STATE=-1`, `51041; XACT_STATE=1`; B chờ ≥3 s rồi 51012; giá lưu = 30,5 của A |
| 5 | `05_security.sql` | 1:00 | Ba vai trò, quyền tối thiểu | Operator: 229/229/OK/1088; analyst đọc view (4 dòng) nhưng 229; examiner thấy 482 dự báo nhưng không ghi được |

## Lời thoại ngắn theo bước

**Demo 1 — toàn vẹn.** “Em thử tám thao tác sai: sửa dự báo, đổi tên dataset, dự báo cho mã chưa thuộc universe… Mỗi lần CSDL từ chối bằng *đúng một* mã lỗi tự đặt (51xxx, `ERROR_CODES.md`) hoặc lỗi ràng buộc chuẩn 2627/547. Cuối cùng đếm lại: vẫn 482 dự báo — không thay đổi gì.”

**Demo 2 — PIT.** “Cùng một con số 7 che hai tập mã khác nhau: danh sách cuối kỳ áp ngược bỏ sót mã đã rời và đưa mã chưa vào. Hàm `fn_IndexMembersAsOf` lấy thành viên đúng ngày. Đánh giá chỉ tính khi mục tiêu đã quan sát tới `AsOfDate`; chưa trưởng thành thì NULL — không bịa 0.”

**Demo 3 — nhập liệu.** “Sáu dòng nhập, hai dòng tốt. Chế độ ABORT từ chối cả lô nhưng **vẫn ghi lại lô FAILED** (ghi bền ngoài giao dịch). Chế độ SKIP nhận 2 và ghi 4 lý do từ chối. Cùng tệp (SHA-256) thì không nhập lại.”

**Demo 4 — giao dịch.** “Lỗi trong thủ tục: trạng thái 1, có thể quay về savepoint. Lỗi trigger: trạng thái −1, chỉ ROLLBACK được. Thủ tục V2 kiểm tra trước các luật của trigger để giữ trạng thái 1. Hai cửa sổ: A giữ khoá; B chờ; sau khi A COMMIT, B gặp trùng khoá → 51012, không mất cập nhật.” *Cách chạy:* trong cửa sổ A chạy `04b_session_A.sql` đến dòng `--@@PAUSE@@` (dừng ở đó), chuyển sang B chạy `04c_session_B.sql` (đứng chờ), quay lại A chạy phần còn lại để COMMIT.

**Demo 5 — an ninh.** “`EXECUTE AS USER` thử từng vai trò. Không dùng đăng nhập thật; không có mật khẩu trong repo.”

## Nếu có sự cố
* Lỗi 1088/229 ở bước nào **được kỳ vọng** ở Demo 5. Dòng `UNEXPECTED` xuất hiện = có bước nào đó không như kịch bản → dừng, chạy lại `all_in_one.sql`.
* Deadlock **không** có trong demo trực tiếp (không ổn định theo thời gian); minh chứng ở `CONC-*` và `TRANSACTIONS_CONCURRENCY.md`.
* Không có kết nối SQL Server: dùng `v2/evidence/final/demo_outputs/*.txt` làm màn hình thay thế và nói rõ đó là kết quả đã ghi.

## Điều **không** nói trong buổi trình diễn
Không nói “hệ thống dự đoán thị trường”, không nói kết quả mô phỏng có giá trị đầu tư, không nói đã kiểm thử trên nhiều phiên bản SQL Server (xem `LIMITATIONS.md`).
