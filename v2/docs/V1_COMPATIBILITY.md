# V1_COMPATIBILITY — V2 so với 44 test và 16 truy vấn của V1

Phương pháp (`v2/tests/t_legacy_v1.py`): chạy **nguyên văn** file test V1 (không sửa; SHA-256 bằng commit `c8f7c39`, `COMPAT-00`) lên một CSDL V2 mới, bằng bộ chạy V1 gốc, rồi đối chiếu từng test. Một test chỉ được xếp “không áp dụng” khi nó **thất bại đúng với mã lỗi dự kiến** do một thay đổi hợp đồng được ghi tài liệu — không có test nào bị im lặng bỏ qua.

## Kết quả (thực)

* 44/44 test V1 được thực thi và báo cáo (`COMPAT-01`).
* **38 PASS không cần sửa**; **6 NOT APPLICABLE** (đã thay bằng test V2 tương ứng); **0 chưa giải thích** (`COMPAT-99`).
* Gói 16 truy vấn V1 (Q01–Q16) vẫn chạy được trên V2 không lỗi (`COMPAT-98`). *Chạy được* không có nghĩa *kết quả đúng*: 8 trong 16 truy vấn V1 có lỗi logic (xem `BASELINE_AUDIT.md`), và V2 cung cấp bản sửa (`QUERY_HANDBOOK.md`).

## 6 test V1 không còn áp dụng — vì sao

| Test V1 | Test V2 thay thế | Lý do (thay đổi hợp đồng có chủ ý) |
|---|---|---|
| FK rejects date outside calendar | `INT-*` (FK lịch), `COMPAT-12` | `DailyPrice.BatchId` là NOT NULL (nguồn gốc): giá thiếu lô bị từ chối sớm hơn (lỗi 515) so với FK lịch (547). Cùng ý nghĩa an toàn, thứ tự kiểm tra khác. |
| Schema thirteen tables | `DEP-02`, `DOCS-06` | V2 có 16 bảng thực thể + 1 staging (thêm `ImportBatch`, `ImportReject`, `PriceCorrectionLog`). Hằng số 13 đã lỗi thời. |
| SP comparison uses common observations | `EVAL-21`, `EVAL-22` | Tập kết quả của `usp_CompareModels` được mở rộng (`RunCode`, `EvaluableOwn`, `CommonObservations`, log-loss); V1 `INSERT … EXEC` vào bảng 6 cột không còn khớp. |
| SP performance returns evaluated rows | `EVAL-27`, `EVAL-28` | `usp_GetModelPerformance` trả thêm coverage và kế toán loại trừ. |
| SP prediction insert then replay | `PROC-*`, `INT-24` | V2 thi hành universe point-in-time: mã mới ngoài universe của dataset không thể dự báo (51041). |
| SP price explicit update | `PROC-04`, `PROC-05` | Sửa giá cần `@Reason` và được ghi `PriceCorrectionLog` (51055). |

## Giới hạn

* Chuỗi nâng cấp 12 bảng → V1 → V2 **chưa kiểm thử** (không có script V1 trong repo; fixture `tests/fixtures/legacy12` chỉ có DDL). Xem `MIGRATION_GUIDE.md` cho đường V1 → V2 đã kiểm thử.
* Tương thích được chứng minh trên dữ liệu mẫu mô phỏng, không trên dữ liệu thật.
