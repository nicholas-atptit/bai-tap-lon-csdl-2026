# SUMMARY — kết quả của MỘT lần chạy đầy đủ (sinh tự động từ results.json)

* Engine: 17.0.1165.4 — Standard Developer Edition (64-bit)
* Commit chạy test: `3b9d886943a5+dirty`  ⚠ cây làm việc có thay đổi chưa commit lúc chạy
* Thư mục chạy gốc: `20261218T163752Z` (không commit; bản chọn lọc nằm ở đây)

| Trạng thái | Số test |
|---|---|
| PASS | 284 |
| FAIL | 1 |
| NOT RUN | 1 |
| NOT APPLICABLE | 6 |
| **Tổng** | **292** |

| Nhóm | PASS | FAIL | NOT RUN | NOT APPLICABLE |
|---|---|---|---|---|
| COMPAT | 42 | 0 | 0 | 6 |
| CONC | 19 | 0 | 1 | 0 |
| DEMO | 12 | 0 | 0 | 0 |
| DEP | 11 | 0 | 0 | 0 |
| DOCS | 6 | 1 | 0 | 0 |
| EVAL | 29 | 0 | 0 | 0 |
| IMP | 17 | 0 | 0 | 0 |
| INT | 55 | 0 | 0 | 0 |
| MIG | 15 | 0 | 0 | 0 |
| PROC | 25 | 0 | 0 | 0 |
| QRY | 37 | 0 | 0 | 0 |
| SEC | 16 | 0 | 0 | 0 |

## Mọi test KHÔNG ở trạng thái PASS

| Test | Trạng thái | Lý do/ghi chú |
|---|---|---|
| CONC-20 | NOT RUN | NOT VERIFIED: only two-session experiments on one instance were executed. |
| COMPAT-12 | NOT APPLICABLE | 515: Cannot insert the value NULL into column 'BatchId', table 'MarketLabV2_t_261218233908_v1c.dbo.DailyPrice'; column does not allow nulls. INSERT fails. |
| COMPAT-18 | NOT APPLICABLE | 51900: Table count |
| COMPAT-23 | NOT APPLICABLE | 213: Column name or number of supplied values does not match table definition. |
| COMPAT-25 | NOT APPLICABLE | 213: Column name or number of supplied values does not match table definition. |
| COMPAT-28 | NOT APPLICABLE | 51041: Ma khong thuoc universe cua dataset tai ngay goc (point-in-time). |
| COMPAT-32 | NOT APPLICABLE | 51055: Hieu chinh gia can ly do (@Reason). |
| DOCS-01 | FAIL | ['QUERY_HANDBOOK.md', 'GATES.md'] |

NOT RUN / NOT VERIFIED nghĩa là **chưa được kiểm chứng**, không phải đã đạt. NOT APPLICABLE chỉ dùng cho 6 test V1 bị thay thế có chủ ý (xem `docs/V1_COMPATIBILITY.md`).
