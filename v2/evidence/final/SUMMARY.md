# SUMMARY — kết quả của MỘT lần chạy đầy đủ (sinh tự động từ results.json)

* Engine: 17.0.1165.4 — Standard Developer Edition (64-bit)
* Commit chạy test: `2e6799f24cfa+dirty`  ⚠ cây làm việc có thay đổi chưa commit lúc chạy
* Thư mục chạy gốc: `20261219T035947Z` (không commit; bản chọn lọc nằm ở đây)

| Trạng thái | Số test |
|---|---|
| PASS | 400 |
| NOT RUN | 1 |
| NOT APPLICABLE | 6 |
| **Tổng** | **407** |

| Nhóm | PASS | NOT RUN | NOT APPLICABLE |
|---|---|---|---|
| APP | 43 | 0 | 0 |
| COMPAT | 42 | 0 | 6 |
| CONC | 19 | 1 | 0 |
| DEMO | 13 | 0 | 0 |
| DEP | 11 | 0 | 0 |
| DOCS | 8 | 0 | 0 |
| E2E | 22 | 0 | 0 |
| EVAL | 29 | 0 | 0 |
| IMP | 17 | 0 | 0 |
| INT | 55 | 0 | 0 |
| MIG | 15 | 0 | 0 |
| PROC | 25 | 0 | 0 |
| QRY | 37 | 0 | 0 |
| SEC | 16 | 0 | 0 |
| WS | 48 | 0 | 0 |

## Mọi test KHÔNG ở trạng thái PASS

| Test | Trạng thái | Lý do/ghi chú |
|---|---|---|
| CONC-20 | NOT RUN | NOT VERIFIED: only two-session experiments on one instance were executed. |
| COMPAT-12 | NOT APPLICABLE | 515: Cannot insert the value NULL into column 'BatchId', table 'MarketLabV2_t_261219110032_v1c.dbo.DailyPrice'; column does not allow nulls. INSERT fails. |
| COMPAT-18 | NOT APPLICABLE | 51900: Table count |
| COMPAT-23 | NOT APPLICABLE | 213: Column name or number of supplied values does not match table definition. |
| COMPAT-25 | NOT APPLICABLE | 213: Column name or number of supplied values does not match table definition. |
| COMPAT-28 | NOT APPLICABLE | 51041: Ma khong thuoc universe cua dataset tai ngay goc (point-in-time). |
| COMPAT-32 | NOT APPLICABLE | 51055: Hieu chinh gia can ly do (@Reason). |

NOT RUN / NOT VERIFIED nghĩa là **chưa được kiểm chứng**, không phải đã đạt. NOT APPLICABLE chỉ dùng cho 6 test V1 bị thay thế có chủ ý (xem `docs/V1_COMPATIBILITY.md`).
