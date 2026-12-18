## Ứng viên tích hợp V2.1 · chưa phát hành

Lõi V2 giữ 17 bảng, 21 FK, 31 CHECK, 15 trigger và 3 role. Số view / thủ tục / hàm lần lượt là 4 / 4 / 3 ở V1, 6 / 5 / 6 ở lõi V2 và 13 / 6 / 14 sau khi cài schema api. Hai user WITHOUT LOGIN thuộc các role hiện có. Có 11 màn hình, nhập CSV qua staging và kiểm tra Q17 sau demo 03.

Xem [cách chạy](app/README.md) và [quyết định phát hành](FINAL_RELEASE_AUDIT.md). Các số liệu và cổng kiểm thử bên dưới thuộc bản lõi trước tích hợp.

# CHANGELOG

## 2.0.0 — nhánh `improvement/marketlab-v2-database-hardening` (cơ sở: `main` @ `c8f7c39`)

Giữ nguyên V1 (các file V1 byte-identical với `c8f7c39`, kiểm bởi `COMPAT-00` và cổng công bố). Mọi thay đổi nằm trong `v2/`.

### Thêm
* Lược đồ 2.0: 17 bảng (3 bảng mới `ImportBatch`, `ImportReject`, `PriceCorrectionLog` + 1 staging), 21 FK, 31 CHECK, 15 trigger, 6 view, 5 thủ tục, 6 hàm, 3 vai trò.
* `fn_PredictionEvaluation(@AsOfDate)` — định nghĩa đánh giá duy nhất; `fn_EligiblePredictions`, `fn_IndexMembersAsOf`.
* Dấu ấn phiên bản (`MarketLabSchema`, `MarketLabDeployState`), triển khai chạy lại an toàn, migration V1→V2 (idempotent, có thể tiếp tục, từ chối CSDL không đúng V1).
* Quy tắc: dự báo đã lưu không UPDATE được (51040), dự báo thuộc vũ trụ tại ngày gốc (51041, 51043), dataset bất biến sau khi dùng (51007), sổ cái niêm phong (51045).
* Nhập liệu có sổ cái và từ chối chi tiết; hiệu chỉnh giá có lý do và nhật ký.
* 14 truy vấn mới (Q17–Q30); 8 truy vấn V1 được sửa (Q04, Q08, Q09, Q10, Q12, Q13, Q15, Q16).
* Bộ kiểm thử mới theo nhóm (`t_integrity`, `t_eval`, `t_proc`, `t_import`, `t_security`, `t_conc`, `t_migration`, `t_queries`, `t_demo`, `t_legacy_v1`, `t_docs`), kết quả máy-đọc-được.
* Tài liệu: kiểm toán nền, ma trận tích hợp nghiên cứu, chuẩn hoá, mã lỗi, giao dịch/đồng thời, bảo mật, chỉ mục/hiệu năng, sao lưu/khôi phục, sổ tay truy vấn, hướng dẫn demo, sổ tay vấn đáp, từ điển dữ liệu, ERD (khái niệm/logic/vật lý), báo cáo, bài trình bày.

### Sửa (so với V1; xem `docs/BASELINE_AUDIT.md`)
* 22 vấn đề được ghi nhận: 9 đã tái hiện, 10 xác nhận qua đọc mã, 3 chỉ phân tích mã (không gọi là “đã xác nhận”).
* `fn_CalculateReturn` tràn số (lỗi 8115) → kiểu trung gian rộng hơn.
* Nhánh savepoint vô hiệu dưới `XACT_ABORT ON` (mã chết) → `XACT_ABORT OFF` có chủ ý, đo bằng thí nghiệm.
* `usp_CompareModels` chấp nhận `'+1,2'` và báo sai mã cho `'1,,2'` → phân tích token nghiêm ngặt.

### Thay đổi hợp đồng có chủ ý (6 test V1 không còn áp dụng — `docs/V1_COMPATIBILITY.md`)
* `DailyPrice.BatchId NOT NULL`; số bảng; tập kết quả mở rộng của hai thủ tục; universe tại thời điểm; hiệu chỉnh giá cần lý do.

### Chưa được kiểm chứng (xem `docs/LIMITATIONS.md`)
* Nhiều instance/phiên bản SQL Server; point-in-time restore; leo thang khoá và thông lượng đồng thời cao; nâng cấp từ lược đồ 12 bảng.
