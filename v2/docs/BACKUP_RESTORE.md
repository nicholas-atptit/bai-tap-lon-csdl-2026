# BACKUP_RESTORE — sao lưu và khôi phục vào CSDL cô lập

Script: `v2/scripts/backup_restore_demo.py`. Kết quả máy-đọc-được: `v2/evidence/backup_restore/result.json`. Chỉ dùng **CSDL tạm của chính script** (`MarketLabV2_t_<ts>_bkp` và bản khôi phục `…_bkpr`); không đọc, sao lưu hay ghi đè CSDL nào khác trên instance.

## Các bước đã chạy (SQL Server 17.0.1165.4, 1 instance)

1. Triển khai CSDL tạm; lấy **dấu vân tay** từng bảng (số dòng + `CHECKSUM_AGG(CHECKSUM(*))`) cho 16 bảng thực thể.
2. `BACKUP DATABASE … WITH CHECKSUM, INIT, COPY_ONLY, FORMAT` vào thư mục sao lưu mặc định của instance → thành công.
3. `RESTORE VERIFYONLY … WITH CHECKSUM` → thành công.
4. Giả lập hỏng dữ liệu ở CSDL nguồn: xoá toàn bộ dự báo của run 1 (482 → 353 dòng `Prediction`).
5. `RESTORE DATABASE <tên MỚI> … WITH CHECKSUM, RECOVERY, MOVE …` vào CSDL mới (không ghi đè nguồn).
6. So dấu vân tay bản khôi phục với dấu vân tay **trước** khi hỏng: **bằng nhau ở cả 16 bảng** (482 dự báo).
7. Bản khôi phục còn nguyên dấu ấn triển khai (`MarketLabSchema='2.0'`, `MarketLabDeployState='COMPLETE'`), **15 trigger đang bật**, và hàm đánh giá chạy được (462 dòng `ELIGIBLE` tại AsOf 2025-02-19).
8. Xoá cả hai CSDL tạm.

Trạng thái: **PASS** (đúng như `result.json`).

## Không được xác minh / còn lại

* **Khôi phục theo thời điểm (point-in-time, log backup, `STOPAT`)**: NOT VERIFIED — chỉ làm full backup `COPY_ONLY`.
* **Tệp `.bak` còn lại:** script không xoá được tệp sao lưu (`PermissionError` — thư mục sao lưu thuộc tài khoản dịch vụ SQL Server). Tệp tên `MarketLabV2_t_<ts>_bkp.bak`, vài trăm KB, nằm trong thư mục sao lưu mặc định của instance; dọn bằng tay. (Tôi không dùng `xp_delete_file` vì nó xoá theo thư mục/phần mở rộng và có thể chạm tệp `.bak` của người khác.)
* Chưa thử sao lưu có mã hoá, sao lưu sang máy khác, hay phục hồi sang phiên bản engine khác.

## Lệnh mẫu để giám khảo tự thử (CSDL demo của V2)

```sql
BACKUP DATABASE MarketLabV2_Demo TO DISK = N'<đường dẫn có quyền ghi>\MarketLabV2_Demo.bak' WITH CHECKSUM, COPY_ONLY, INIT;
RESTORE VERIFYONLY FROM DISK = N'<…>\MarketLabV2_Demo.bak' WITH CHECKSUM;
RESTORE FILELISTONLY FROM DISK = N'<…>\MarketLabV2_Demo.bak';      -- lấy tên logic để dùng WITH MOVE
-- RESTORE DATABASE MarketLabV2_Demo_Copy FROM DISK = N'<…>' WITH MOVE N'<logic>' TO N'<mdf mới>', MOVE N'<logic_log>' TO N'<ldf mới>', RECOVERY;
```
Luôn khôi phục sang **tên mới**; không bao giờ `WITH REPLACE` lên CSDL đang dùng khi chưa kiểm tra.
