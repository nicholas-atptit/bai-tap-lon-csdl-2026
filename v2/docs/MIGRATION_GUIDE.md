# MIGRATION_GUIDE — nâng cấp CSDL V1 (schema 1.0) lên V2 (schema 2.0)

File: `v2/migrations/V1_to_V2.sql` (sinh tự động từ nguồn trong `v2/migrations/` và các file `v2/sql/`, kiểm tra bằng `build_v2.py --check`). Trong file, tên CSDL là chỗ giữ chỗ `CHANGE_ME_V1_DATABASE` xuất hiện ở **nhiều** dòng `USE [...]`; phải thay **tất cả** bằng tên CSDL V1 cần nâng cấp (V1 mặc định `MarketLabVN30_Demo`). Nên thay trên một **bản sao** của file, không sửa file gốc.

## Trước khi chạy

1. **Sao lưu** CSDL V1 (xem `BACKUP_RESTORE.md`). Migration chạy trên chính CSDL V1, tại chỗ.
2. Tạo bản sao file với tên CSDL đúng và chạy bằng `sqlcmd` với `-I` (QUOTED_IDENTIFIER ON; cần cho chỉ mục có điều kiện) và `-b`:
   ```powershell
   $db = 'TenCSDL_V1_cua_ban'
   (Get-Content v2\migrations\V1_to_V2.sql -Raw -Encoding utf8).Replace('CHANGE_ME_V1_DATABASE',$db) |
       Set-Content "$env:TEMP\V1_to_V2_run.sql" -Encoding utf8
   sqlcmd -S localhost -E -C -I -b -f 65001 -i "$env:TEMP\V1_to_V2_run.sql"
   ```
3. Không mở giao dịch nào trước khi chạy.

## Điều kiện tiên quyết (script tự kiểm tra và **từ chối** nếu sai)

| Điều kiện | Thông báo/hành vi | Test |
|---|---|---|
| Dấu ấn `MarketLabSchema = '1.0'` | CSDL không phải V1 → từ chối, không đụng tới | `MIG-12` |
| Đúng 13 bảng V1 | từ chối | `MIG-12` |
| Không giao dịch mở | từ chối | — |
| Không trigger nghiệp vụ nào bị tắt (dữ liệu có thể đã vi phạm luật) | từ chối; vẫn là 1.0 với 13 bảng | `MIG-13` |
| Đủ **53 tên ràng buộc** V1 (danh sách ghim được đối chiếu với bản V1 mới triển khai) | từ chối, nêu tên ràng buộc thiếu | `MIG-14`, `MIG-01b` |
| Đã là 2.0/COMPLETE | không làm gì, in “khong co gi can lam” | `MIG-10` |

## Việc migration làm

1. Thêm cột/bảng V2 (`ImportBatch`, `ImportReject`, `PriceCorrectionLog`; `Dataset.AdjustmentBasis/RightsStatus/UniverseIndexId`; `DailyPrice.BatchId`).
2. Với mỗi dataset đã có giá: tạo **một lô `LEGACY_MIGRATION`**, gắn mọi giá cũ vào lô đó (tổng nhận = chấp nhận = số dòng giá).
3. Giá trị mặc định thận trọng: `AdjustmentBasis = 'UNKNOWN'`, `UniverseIndexId = NULL` (**không bịa universe**), `RightsStatus = 'SYNTHETIC_OWN'` cho dataset mô phỏng và `'WITHHELD_RIGHTS_UNESTABLISHED'` cho mọi dataset khác.
4. Cài lại hàm, view, thủ tục, trigger, vai trò V2.
5. **Cuối cùng** mới đổi dấu ấn thành `2.0` — nếu quá trình bị ngắt giữa chừng, dấu ấn vẫn là 1.0 và có thể chạy lại (`MIG-11`).

## Đã được kiểm chứng (SQL Server 17.0)

* Không mất dữ liệu: SHA-256 của mọi dòng của 13 bảng V1 trước/sau giống hệt (`MIG-04`).
* Lược đồ đã migrate **trùng** bản cài mới (cột, khoá, FK, CHECK, mặc định, chỉ mục, trigger, mã băm định nghĩa routine, vai trò, quyền): so sánh rỗng (`MIG-07`).
* Kết quả đánh giá V1 tái hiện nguyên vẹn (run 1: 128 dòng, Brier 0,25 — `MIG-08`); trigger V2 hoạt động ngay (`MIG-09`).
* Idempotent (`MIG-10`) và có thể tiếp tục sau khi bị ngắt (`MIG-11`).

## Không có trong phạm vi / chưa kiểm thử

* Không có downgrade V2 → V1 (hãy khôi phục từ bản sao lưu).
* Chuỗi 12 bảng → V1 → V2 chưa kiểm thử.
* Dữ liệu V1 thật (nếu có): chưa thử; việc gắn nhãn quyền dữ liệu thật là quyết định của chủ dữ liệu — migration không tự đặt `AUTHORIZED_PRIVATE_USE`.
