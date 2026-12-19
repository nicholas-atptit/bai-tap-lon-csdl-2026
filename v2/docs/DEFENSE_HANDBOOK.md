# DEFENSE_HANDBOOK — sổ tay bảo vệ (64 câu hỏi – trả lời)

Sinh viên: Lương Minh Quân (B24DCKD070) — Cơ sở dữ liệu, PTIT. Hệ thống: **MarketLab VN30 V2** (SQL Server / T-SQL), dữ liệu **mô phỏng**.

**Cách dùng.** Mỗi câu có **Ngắn** (nói được trong 20–30 giây). Câu quan trọng có thêm **Sâu** (giải thích kỹ thuật), **SQL** (ví dụ chạy được trên CSDL demo) và **Tệp** (nơi xem mã/bằng chứng). Mọi con số đến từ lần chạy thật trên SQL Server 17.0.1165.4. Điều chưa kiểm chứng nằm ở `LIMITATIONS.md` — **hãy nói ra trước khi hội đồng hỏi**.

**Ba câu mở đầu nên thuộc.**
1. *Đề tài là gì?* Một CSDL quan hệ T-SQL lưu giá, vũ trụ chỉ số theo thời điểm, các lần chạy mô hình và dự báo xác suất; trọng tâm là *đánh giá đúng thời điểm* và *toàn vẹn bằng ràng buộc, trigger, giao dịch*.
2. *Cải tiến so với V1?* Kiểm toán 22 vấn đề V1 (9 tái hiện được, 10 xác nhận qua đọc mã, 3 chỉ phân tích mã); sửa 8 truy vấn sai; thêm sổ cái nhập liệu, chặn UPDATE dự báo đã lưu, universe theo thời điểm, một định nghĩa đánh giá duy nhất, bộ test có oracle độc lập.
3. *Giới hạn lớn nhất?* Một instance/phiên bản SQL Server; dữ liệu mô phỏng; chưa kiểm thử point-in-time restore, tải đồng thời cao.

---

# PHẦN 1 — CƠ BẢN (22 câu)

**1. Vì sao chọn SQL Server?**
*Ngắn:* Môn học dùng T-SQL và V1 đã ở SQL Server; V2 dùng các tính năng của nó: chỉ mục duy nhất có điều kiện, `THROW`, hàm cửa sổ, `OUTPUT … INTO`, DMV, `EXECUTE AS`, thuộc tính mở rộng.
*Sâu:* Em **không** so sánh hiệu năng với hệ quản trị khác, và chỉ kiểm chứng trên 17.0 Developer; tương thích phiên bản khác là *NOT VERIFIED*. *Tệp:* `sql/`, `LIMITATIONS.md`.

**2. Mục đích của từng bảng?**
*Ngắn:* `Market`, `Industry`, `Stock`: danh mục. `StockIndex`, `IndexMembership`: chỉ số và thành viên theo khoảng thời gian. `Dataset`, `TradingDay`: tập dữ liệu và lịch phiên của nó. `ImportBatch`, `ImportReject`, `PriceCorrectionLog`: sổ cái nhập, dòng bị loại, nhật ký sửa giá. `DailyPrice`: giá. `ForecastModel`, `TargetDefinition`, `ModelRun`, `ForecastOrigin`, `Prediction`: mô hình, định nghĩa nhãn, lần chạy, ngày gốc, dự báo. Thêm `stg.DailyPriceImport` (staging). *Tệp:* `DATA_DICTIONARY.md`.

**3. Hạt dữ liệu (row grain) của `DailyPrice`?**
*Ngắn:* Một dòng = giá OHLCV của **một mã, một phiên, một dataset**. Khoá chính `(DatasetId, StockId, TradeDate)`. Thiếu giá = không có dòng.
*SQL:* `SELECT DatasetId,StockId,TradeDate,COUNT(*) FROM dbo.DailyPrice GROUP BY DatasetId,StockId,TradeDate HAVING COUNT(*)>1;` → 0 dòng. *Tệp:* `NORMALIZATION_DESIGN.md` §1.

**4. Vì sao `Prediction` dùng khoá chính ghép?**
*Ngắn:* Một dự báo được xác định bởi *lần chạy nào, mã nào, ngày gốc nào*: `(RunId, StockId, OriginDate)`. Không có khoá thay thế nào thêm giá trị.
*Sâu:* Khoá ghép còn cho khoá ngoại ghép `(RunId, OriginDate) → ForecastOrigin`, đảm bảo ngày gốc đã được khai báo cho đúng run đó. *Tệp:* `sql/01_create_tables.sql`.

**5. Vì sao `ForecastOrigin` là bảng riêng?**
*Ngắn:* Ngày gốc và ngày đích là thuộc tính của *(run, ngày gốc)*, chung cho mọi mã. Lưu ở `Prediction` sẽ lặp lại theo từng mã (vi phạm 3NF).

**6. Vì sao `TargetDate` không nằm trong `Prediction`?**
*Ngắn:* Vì `(RunId, OriginDate) → TargetDate`: nó phụ thuộc một phần của khoá `Prediction` (thiếu `StockId`) — lưu ở đó là phụ thuộc bộ phận (vi phạm 2NF) và có thể mâu thuẫn giữa các mã. Nó nằm ở `ForecastOrigin`, và trigger kiểm tra đúng số phiên theo lịch dataset (51002).

**7. Xoá một dòng cha thì sao?**
*Ngắn:* Không khai báo `ON DELETE CASCADE` ở FK nào, nên mặc định `NO ACTION`: xoá cha còn con bị từ chối (lỗi 547). Cố ý: giá và dự báo là bằng chứng, không được biến mất lặng lẽ. Sổ cái `ImportBatch` còn bị trigger chặn xoá (51046).
*SQL:* `BEGIN TRAN; DELETE dbo.Dataset WHERE DatasetId=1; ROLLBACK;` → lỗi 547.

**8. Vì sao dùng khoá ngoại thay vì trigger?**
*Ngắn:* FK là khai báo, được thi hành cho mọi cách ghi, optimizer biết về nó, và không có cửa sổ race; trigger chỉ dùng khi FK/CHECK không biểu diễn được.

**9. INNER JOIN và LEFT JOIN khác nhau thế nào?**
*Ngắn:* INNER chỉ giữ dòng khớp hai phía; LEFT giữ mọi dòng bên trái, thiếu bên phải thì NULL.
*SQL:* Q02 (INNER: dataset 3 biến mất) so với Q26 (LEFT: dataset 3 vẫn hiện với 0). *Tệp:* `QUERY_HANDBOOK.md`.

**10. WHERE và HAVING?**
*Ngắn:* WHERE lọc dòng *trước* khi gom nhóm; HAVING lọc nhóm *sau* khi tính hàm tổng hợp. *SQL:* Demo 2 phần A/A2 (`HAVING COUNT_BIG(*)>=120` loại nhóm 116 dòng). *Tệp:* `demo/06_sql_complexity.sql`.

**11. UNION và UNION ALL?**
*Ngắn:* UNION khử trùng (16 khoá), UNION ALL giữ tất cả (32 dòng). Q08.

**12. EXISTS và IN?**
*Ngắn:* EXISTS chỉ hỏi “có hay không” (bán nối), không nhân dòng, dừng ở dòng khớp đầu; IN so sánh với danh sách giá trị và nhạy với NULL khi phủ định. Q19.

**13. Vì sao đôi khi NOT EXISTS tốt hơn NOT IN?**
*Ngắn:* Nếu truy vấn con chứa NULL, `x NOT IN (1, NULL)` cho UNKNOWN với mọi x ≠ 1 → 0 dòng. NOT EXISTS không bị ảnh hưởng.
*SQL:* Demo 2 phần D (`NOT IN 0` so với `NOT EXISTS 1`); Q18. *Tệp:* `demo/06_sql_complexity.sql`.

**14. Vì sao một số thuộc tính cho phép NULL?**
*Ngắn:* NULL = “chưa biết/không áp dụng”: `Stock.IndustryId`, `Stock.CompanyName`, `Dataset.UniverseIndexId`, `SourceSha256`. Ép giá trị giả làm sai thống kê. Mọi giá `NOT NULL`: thiếu giá = không có dòng.

**15. Vì sao dùng DECIMAL thay vì FLOAT?**
*Ngắn:* Giá lưu `decimal(19,6)` (chính xác, so sánh bằng/cộng không trôi); FLOAT là xấp xỉ nhị phân. Xác suất là `decimal(19,16)`.
*Sâu:* Chỉ khi cần `LOG` để tính log-loss, hàm đánh giá đổi tạm sang `float` cho phần tính đó. Tỷ lệ cực đoan vẫn chính xác nhờ kiểu trung gian rộng (Q14; V1 tràn số 8115 — B-09). *Tệp:* `sql/04_functions.sql`.

**16. Dữ liệu demo là thật hay mô phỏng?**
*Ngắn:* **Hoàn toàn mô phỏng** (`DEMO01–DEMO08`, `SYNTHETIC_OWN`). Dữ liệu nghiên cứu thật không có trong repo vì quyền phân phối chưa xác lập. Kết quả không có ý nghĩa thị trường và không phải khuyến nghị đầu tư.

**17. `AsOfDate` nghĩa là gì?**
*Ngắn:* Ngày mà ta “đứng” để chấm: chỉ dùng thông tin quan sát được tới ngày đó. Người gọi truyền vào; hệ thống **không đọc đồng hồ**, nên kết quả tái lập được. *SQL:* Q29. *Tệp:* `EVALUATION_DEFINITION.md`.

**18. Vì sao giá thiếu không được coi là 0?**
*Ngắn:* 0 là một giá trị sai (vi phạm `CK_DailyPrice_Positive`) và làm méo lợi suất/trung bình. Thiếu giá → trạng thái `MISSING_ORIGIN_PRICE`/`MISSING_TARGET_PRICE`, điểm NULL. Q28 phân biệt ba loại “thiếu”.

**19. ACID là gì?**
*Ngắn:* Atomicity (tất cả hoặc không), Consistency (ràng buộc luôn đúng), Isolation (giao dịch không giẫm nhau), Durability (đã commit thì bền).
*Sâu:* Ví dụ đề tài: `usp_AddPrediction` ghi cả `ForecastOrigin` lẫn `Prediction` hoặc không gì (`PROC-14`); lô `FAILED` được ghi bền ngoài giao dịch đã rollback. *Tệp:* `TRANSACTIONS_CONCURRENCY.md` §1.

**20. Savepoint là gì?**
*Ngắn:* Điểm đánh dấu trong giao dịch để hoàn tác một phần mà không bỏ cả giao dịch. Khi người gọi đã có giao dịch, thủ tục ghi dùng `SAVE TRANSACTION`.
*SQL:* `demo/04_transactions.sql` phần A (việc 1 còn, lệnh lỗi bị hoàn tác). *Tệp:* `sql/06_stored_procedures.sql`.

**21. Vì sao dùng TRY/CATCH?**
*Ngắn:* Bắt lỗi để dọn dẹp (rollback đúng mức) và trả mã lỗi rõ ràng thay vì để giao dịch lơ lửng. Sau `CATCH` luôn kiểm tra `XACT_STATE()`.

**22. Sau ROLLBACK còn gì?**
*Ngắn:* Mọi thay đổi trong giao dịch bị huỷ; giá trị identity đã cấp **không** được trả lại (có thể có lỗ trong dãy số). *SQL:* Q17 (xoá 129 dự báo rồi ROLLBACK: trở lại 129).

---

# PHẦN 2 — TRUNG BÌNH (22 câu)

**23. Nêu các phụ thuộc hàm chính.**
*Ngắn:* `DatasetId → *`; `(DatasetId,StockId,TradeDate) → OHLCV,BatchId`; `(RunId,OriginDate) → TargetDate`; `(RunId,StockId,OriginDate) → ProbabilityPositive`; `StockId → IndustryId`; `TargetId → HorizonSessions`. Bảng đầy đủ: `NORMALIZATION_DESIGN.md` §2.

**24. Vì sao thiết kế đạt 3NF?**
*Ngắn:* Với từng bảng em liệt kê mọi định thức và kiểm: không thuộc tính không khoá nào phụ thuộc bộ phận vào khoá (2NF) hay bắc cầu qua thuộc tính không khoá (3NF). Phân tích làm **bằng tay**, không có công cụ chứng minh tự động.

**25. Có chỗ nào vi phạm BCNF không?**
*Ngắn:* Có: `DailyPrice` có `BatchId → DatasetId` mà `BatchId` không phải siêu khoá. Vẫn 3NF vì `DatasetId` là thuộc tính khoá. Giữ có chủ ý: khoá ngoại ghép `(DatasetId, BatchId)` buộc giá và lô cùng dataset bằng khai báo. Em **không** tuyên bố BCNF cho toàn lược đồ.

**26. Khi nào trigger thực sự cần thiết?**
*Ngắn:* Khi luật liên quan nhiều dòng hoặc nhiều bảng theo thời gian: khoảng thành viên không chồng lấn (51004), mã phải thuộc universe tại ngày gốc (51041), dự báo không UPDATE được (51040), không thu hẹp thành viên làm mồ côi dự báo (51043).
*Tệp:* `sql/02_constraints_indexes.sql`, `NORMALIZATION_DESIGN.md` §5.

**27. Trigger có xử lý nhiều dòng được không?**
*Ngắn:* Được: mọi trigger set-based, đọc toàn bộ `inserted`/`deleted`, không giả định một dòng. Test: một `UPDATE` 17 dòng bị từ chối cả lệnh (`INT-21`).

**28. Thủ tục ngăn bản ghi trùng thế nào?**
*Ngắn:* Kiểm tra tồn tại với `UPDLOCK, HOLDLOCK` trong cùng giao dịch, rồi mới chèn; cùng giá trị thì “đã có”, khác giá trị thì lỗi 51012 (trừ khi `@AllowUpdate` + `@Reason`). Chặn cuối cùng là khoá chính.
*SQL (trong giao dịch rồi ROLLBACK để không để lại gì):* `BEGIN TRAN; EXEC dbo.usp_InsertDailyPrice 3,2,'20250106',20,21,19,20.5,700; EXEC dbo.usp_InsertDailyPrice 3,2,'20250106',20,21,19,20.5,700; SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3 AND StockId=2 AND TradeDate='20250106'; SELECT RowsReceived,RowsAccepted,RowsAlreadyPresent FROM dbo.ImportBatch WHERE DatasetId=3 AND SourceKind='MANUAL_ENTRY' AND Status='OPEN'; ROLLBACK;` → 1 dòng giá; lô thủ công ghi `2 | 1 | 1` (nhận 2, chấp nhận 1, đã có 1). *Tệp:* `sql/06_stored_procedures.sql`.

**29. Hai người cùng chèn một bản ghi thì sao?**
*Ngắn:* Người thứ hai **bị chặn** bởi khoá phạm vi của người thứ nhất; sau khi người thứ nhất commit, người thứ hai thấy bản ghi: cùng giá trị → “đã có”, khác giá trị → 51012; không mất cập nhật. Chặn được chứng minh qua `sys.dm_exec_requests` (`CONC-01`, `CONC-02`; demo hai cửa sổ).

**30. Vai trò (role) hoạt động thế nào?**
*Ngắn:* Ba vai trò: `ml_data_operator` (nạp qua thủ tục, không chạm bảng), `ml_research_analyst` (đọc view/hàm đánh giá), `ml_examiner_readonly` (chỉ đọc). Quyền gán cho vai trò, người dùng chỉ là thành viên. DENY thắng GRANT. Thử bằng `EXECUTE AS USER … WITHOUT LOGIN`; không có mật khẩu. *Tệp:* `SECURITY_GUIDE.md`, `demo/05_security.sql`.

**31. Chỉ mục clustered và nonclustered khác nhau?**
*Ngắn:* Clustered quyết định thứ tự vật lý của dòng (mỗi bảng một) — ở V2 là khoá chính; nonclustered là cấu trúc riêng trỏ về dòng, có thể `INCLUDE` cột để “phủ” truy vấn.
*SQL:* `IX_DailyPrice_Date (DatasetId,TradeDate,StockId) INCLUDE(ClosePrice,Volume)` phục vụ mặt cắt một ngày. *Tệp:* `INDEXING_PERFORMANCE.md` §2.

**32. Hạn chế của chỉ mục?**
*Ngắn:* Tốn chỗ, làm chậm `INSERT/UPDATE/DELETE`, cần bảo trì thống kê; chỉ mục thừa vô ích. Em **không** đưa ra kết luận về chi phí ghi (số đo của em nhiễu), và `IX_ModelRun_Model` **không** được benchmark chứng minh (bảng chỉ 2 dòng).

**33. Hiệu năng được đo thật thế nào?**
*Ngắn:* Cơ sở benchmark 10k/100k/1M dòng giá, `SET STATISTICS IO, TIME`, trung vị 5 lần, cache ấm, một máy, có/không có chỉ mục. Ở 1M dòng: mặt cắt một ngày 11 reads so với 5 828 khi thiếu `IX_DailyPrice_Date`. Không đo I/O vật lý lạnh.
*Tệp:* `evidence/benchmark/RESULTS.md`, `scripts/benchmark.py`.

**34. Chống rò rỉ dữ liệu (data leakage) bằng cách nào?**
*Ngắn:* (1) Chỉ chấm khi mục tiêu đã quan sát (`IMMATURE`, `BEYOND_OBSERVED` không được chấm); (2) dự báo có ngày gốc trong mẫu huấn luyện/kiểm định (`OriginDate <= ValidationEnd`) bị trigger chặn khi lưu, và trạng thái `NOT_OUT_OF_SAMPLE` loại chúng khỏi điểm như một lớp phòng thủ thứ hai; (3) universe theo thời điểm thay vì danh sách cuối kỳ; (4) không dùng đồng hồ hệ thống; (5) dự báo không UPDATE được sau khi lưu (51040); sửa phải qua DELETE + INSERT có thẩm quyền — DELETE bị chặn bằng phân quyền chứ không bằng trigger. *Tệp:* `EVALUATION_DEFINITION.md`.

**35. Vì sao so sánh mô hình phải dùng chung quan sát?**
*Ngắn:* Nếu mỗi mô hình được chấm trên tập khác nhau, chênh lệch có thể chỉ do tập mẫu. Q23: run 3 chấm 106, run 4 chấm 100; so trên 100 chung.

**36. Mục đích của `ImportBatch`?**
*Ngắn:* Ghi *ai nạp gì, từ nguồn nào (SHA-256), kết quả bao nhiêu dòng nhận/loại*; mọi giá trỏ tới một lô (`BatchId NOT NULL`) nên truy được nguồn gốc (Q25). Lô đóng là bất biến (51045) và không xoá (51046).

**37. Vì sao tự đặt mã lỗi 51xxx?**
*Ngắn:* Để ứng dụng/test phân biệt nguyên nhân bằng số, không so khớp văn bản. Có tài liệu (`ERROR_CODES.md`) và test `DOCS-05` kiểm mọi mã dùng trong SQL đều được ghi.

**38. Định nghĩa đánh giá nằm ở đâu và có những trạng thái nào?**
*Ngắn:* Duy nhất ở `fn_PredictionEvaluation(@AsOfDate)`; bảy trạng thái theo thứ tự ưu tiên `ASOF_MISSING`, `NOT_OUT_OF_SAMPLE`, `IMMATURE`, `BEYOND_OBSERVED`, `MISSING_ORIGIN_PRICE`, `MISSING_TARGET_PRICE`, `ELIGIBLE`; tổng bằng số dự báo lưu (`EVAL-07`).
*SQL:* Q20, Q29.

**39. Universe theo thời điểm là gì?**
*Ngắn:* Danh sách mã *thật sự* thuộc chỉ số tại ngày gốc, lấy bằng `fn_IndexMembersAsOf(index, date)`. Q24: cùng con số 7 nhưng khác thành phần so với danh sách cuối kỳ áp ngược.

**40. View dùng để làm gì?**
*Ngắn:* Gói truy vấn dùng lại, che bảng gốc: `vw_LatestStockPrice`, `vw_StudyUniverse`, `vw_ModelPerformance`, `vw_DatasetCoverage`, `vw_ImportBatchSummary`, `vw_VN30SnapshotJune2026`. Vai trò đọc được view nhưng không đọc bảng gốc (Demo 5).

**41. Hàm vô hướng và hàm bảng inline khác gì?**
*Ngắn:* Vô hướng trả một giá trị (`fn_CalculateReturn`); hàm bảng inline trả tập dòng và được optimizer mở rộng vào truy vấn (`fn_PredictionEvaluation`, `fn_IndexMembersAsOf`) — hiệu quả hơn nhiều khi dùng với `CROSS APPLY`.

**42. Dự báo đã lưu có thể sửa không?**
*Ngắn:* Không (51040): đính chính = thêm run mới. V1 cho sửa (B-16, đã tái hiện).

**43. Chỉ mục duy nhất có điều kiện (filtered unique index) dùng làm gì?**
*Ngắn:* `UX_ImportBatch_Source (DatasetId, SourceSha256) WHERE Status<>'FAILED'` chặn nhập cùng tệp hai lần (51052); `UX_ImportBatch_OpenManual` bảo đảm mỗi dataset chỉ một lô thủ công đang mở — “get-or-create” an toàn mà không cần khoá ứng dụng. Cần `SET QUOTED_IDENTIFIER ON` (`sqlcmd -I`).

**44. Cài đặt có chạy lại an toàn không?**
*Ngắn:* Có: `all_in_one.sql` không bao giờ DROP, từ chối tiếp quản CSDL không phải MarketLab 2.0, có dấu ấn `IN_PROGRESS`/`COMPLETE`. Test cài mới và cài lặp (`DEP-*`).

**45. Nâng cấp từ V1 thế nào?**
*Ngắn:* `migrations/V1_to_V2.sql` kiểm điều kiện tiên quyết (đủ 13 bảng, đủ 53 ràng buộc, không trigger tắt), không mất dữ liệu (băm SHA-256 từng dòng bằng nhau — `MIG-04`), idempotent (`MIG-10`), có thể tiếp tục (`MIG-11`), từ chối CSDL lạ (`MIG-12`). Chuỗi 12 bảng → V1 → V2 **chưa** thử.

---

# PHẦN 3 — NÂNG CAO (20 câu)

**46. Vì sao thủ tục dùng `XACT_ABORT OFF`?**
*Ngắn:* Em *đo*: với `ON` mọi lỗi làm giao dịch hỏng (−1) và savepoint không bao giờ chạy (`PROC-19`); với `OFF`, lỗi trong thủ tục để `XACT_STATE=1` và rollback về savepoint dùng được (`PROC-12`). Nhánh savepoint của V1 là mã chết (B-10).

**47. Lỗi từ trigger khác lỗi từ thủ tục thế nào?**
*Ngắn:* `THROW` trong trigger khiến giao dịch trong `TRY…CATCH` của người gọi thành −1 (chỉ ROLLBACK); nếu người gọi không có `TRY…CATCH`, engine rollback toàn bộ giao dịch (`PROC-18`, `PROC-18b`). Nên thủ tục kiểm tra trước luật của trigger để lỗi đến dưới dạng khả phục hồi (`PROC-17`). Em từng giả định khác; phép đo sửa lại.

**48. Em đã tìm thấy những race condition nào?**
*Ngắn:* “Kiểm tra rồi chèn” cùng khoá; nhập cùng tệp hai lần; hai lô thủ công đồng thời; hai khoảng thành viên chồng lấn; thu hẹp thành viên làm mồ côi dự báo đang chèn. Mỗi cái có cơ chế chặn và test (`CONC-01`, `CONC-03`, `CONC-04`, `CONC-08`, `CONC-09`, `CONC-10`); các “cuộc đua” lặp 8 lần, khẳng định bất biến chứ không phải tỉ lệ.

**49. Năm mức cô lập — hiện tượng nào tái hiện được?**
*Ngắn:* READ UNCOMMITTED: dirty read (`CONC-12`); READ COMMITTED: non-repeatable (`CONC-13`) và phantom (`CONC-16`); REPEATABLE READ chặn non-repeatable (`CONC-14`); SERIALIZABLE chặn phantom (`CONC-17`); SNAPSHOT: người đọc không bị chặn (`CONC-15`). Bảng đầy đủ: `TRANSACTIONS_CONCURRENCY.md` §5.

**50. Deadlock đã tái hiện chưa, xử lý ra sao?**
*Ngắn:* Có (`CONC-18`): hai phiên cập nhật ngược thứ tự; engine chọn một nạn nhân (lỗi 1205) và rollback; phiên kia chạy tiếp; **thử lại** của nạn nhân thành công. Khuyến nghị: thứ tự truy cập nhất quán và thử lại tối đa vài lần. Không đưa vào demo trực tiếp vì thời điểm không ổn định.

**51. Chặn (blocking) được chứng minh thế nào?**
*Ngắn:* Một phiên thứ ba đọc `sys.dm_exec_requests.blocking_session_id` trong lúc phiên B treo — không chỉ dựa vào thời gian chờ (`DEMO-04b`, `CONC-*`).

**52. Sao lưu/khôi phục đã làm gì và chưa làm gì?**
*Ngắn:* Full backup `COPY_ONLY` có `CHECKSUM`, `RESTORE VERIFYONLY`, mô phỏng hỏng (xoá 129 dự báo: 482 → 353), khôi phục vào CSDL **mới**, dấu vân tay 16 bảng giống nhau, 15 trigger bật. **Point-in-time restore: NOT VERIFIED.** Tệp `.bak` còn trong thư mục sao lưu mặc định của instance (không có quyền xoá) — cần dọn tay. *Tệp:* `BACKUP_RESTORE.md`.

**53. Hàm cửa sổ — RANK, DENSE_RANK, ROW_NUMBER?**
*Ngắn:* Khi hoà: RANK (1,1,3), DENSE_RANK (1,1,2), ROW_NUMBER (1,2,3). Trong dữ liệu mẫu hai hạng đầu không hoà nên ba cột trùng — Q21; vì vậy em giải thích thay vì chỉ chỉ vào kết quả. `LAG` ở dòng đầu trả NULL (Q22).

**54. `CROSS APPLY` khác `CROSS JOIN` thế nào?**
*Ngắn:* Vế phải của APPLY có thể phụ thuộc từng dòng vế trái (hàm bảng có tham số): Q10 (`fn_IndexMembersAsOf` theo ngày gốc), Q29 (`fn_PredictionEvaluation` theo AsOf).

**55. Sargability — chỉ mục có được dùng không?**
*Ngắn:* Điều kiện nên so sánh cột “trần” với hằng (`TradeDate BETWEEN …`), không bọc cột trong hàm (`YEAR(TradeDate)=2025`). Q21 phải gom theo tháng nên quét cả bảng giá; truy vấn mặt cắt một ngày (B3 trong benchmark) dùng chỉ mục `IX_DailyPrice_Date` nên chỉ 11 logical reads ở 1 triệu dòng.

**56. `ImportBatch` có bộ đếm dẫn xuất — có phải dư thừa?**
*Ngắn:* Có, dư thừa *có kiểm soát*: `CK_ImportBatch_Counts` buộc cân bằng khi lô đóng; trigger niêm phong chặn sửa (51045). Đổi lại đối soát nhanh (Q26).

**57. V1 sai ở đâu, bằng chứng nào?**
*Ngắn:* 22 vấn đề; ví dụ đã tái hiện trên CSDL V1 cách ly: sửa dự báo được chấp nhận (B-16), đổi tên dataset được chấp nhận (B-17), `fn_CalculateReturn` tràn số 8115 (B-09), `usp_CompareModels` chấp nhận `'+1,2'` (B-12), Q04/Q10 trả kết quả sai (B-01/B-21). Ba mục chỉ phân tích mã (B-18, B-19, B-20) được ghi rõ là chưa tái hiện.

**58. Cái gì chưa được kiểm chứng?**
*Ngắn:* Phiên bản SQL Server khác; point-in-time restore; leo thang khoá và thông lượng ghi cao (`CONC-20`); lược đồ 12 bảng → V1 → V2; chi phí ghi của chỉ mục; I/O lạnh. Xem `LIMITATIONS.md`.

**59. Kiểm thử của em khác “chạy thử thấy đúng” ở điểm nào?**
*Ngắn:* (1) Oracle độc lập bằng Python tính lại điểm số và 30 truy vấn từ file dữ liệu; (2) mã lỗi chính xác, không chỉ “có lỗi”; (3) đối chứng âm (bản V1 sai thật sự sai); (4) CSDL tạm tên duy nhất, không chạm CSDL của người dùng; (5) kết quả máy-đọc-được kèm SHA commit, phiên bản engine, thời điểm.

**60. Bộ test của em có lỗi nào không?**
*Ngắn:* Có một: `CONC-16` từng fail một lần vì kết nối lấy từ pool ODBC còn mức cô lập SNAPSHOT của test trước (lỗi 3952 cho người ghi). Em sửa bằng cách mỗi phiên test đặt rõ `READ COMMITTED` khi mở rồi chạy lại: 19 PASS. Đó là lỗi của *bộ test*, không phải của CSDL. Một lỗi thiết kế demo cũng được sửa: demo hai cửa sổ ban đầu COMMIT một dòng vào sandbox và không chạy lại được; giờ kết thúc bằng ROLLBACK và có test kiểm không để lại dấu vết.

**61. Tích hợp nghiên cứu vào CSDL thế nào, có chép gì không?**
*Ngắn:* Chỉ lấy **khái niệm**, mỗi khái niệm gắn một ý tưởng CSDL: point-in-time → khoảng hiệu lực + trigger; “thiếu ≠ 0” → NULL ba giá trị, anti-join; kiểm soát bằng chứng → AsOfDate và trạng thái trưởng thành; manifest/SHA → sổ cái nhập. Không chép mã/dữ liệu/văn bản; các repo không có giấy phép mở. *Tệp:* `RESEARCH_INTEGRATION_MATRIX.md`.

**62. Ranh giới dữ liệu và giấy phép?**
*Ngắn:* Repo công khai chỉ có dữ liệu mô phỏng; dữ liệu thật bị giữ lại (quyền phân phối chưa xác lập — BLOCKED); giữ ghi công Lương Minh Quân, DATCOM Lab và thông báo VNstock. Cổng `check_v2_publication.py` kiểm: V1 byte-identical, không bí mật, không dữ liệu ngoài, kích thước, đồng bộ file sinh.

**63. Nếu hội đồng hỏi “em có dùng AI không”?**
*Ngắn:* Nói thật. Việc quan trọng là em giải thích được từng quyết định, chạy lại được test, và mọi kết quả trong tài liệu truy ngược về lần chạy thật (`evidence/final/`); khi một giả định sai (ví dụ hành vi trigger/giao dịch) em đã đo và sửa tài liệu.

**64. Nếu có thêm thời gian, em sẽ làm gì?**
*Ngắn:* Kiểm thử trên nhiều phiên bản SQL Server; point-in-time restore với log backup; đo I/O lạnh và chi phí ghi của chỉ mục; thử tải đồng thời cao; thêm kiểm toán (SQL Server Audit) và Row-Level Security; kiểm định thống kê cho so sánh mô hình (hiện chỉ gắn cờ cỡ mẫu).

---

## Phụ lục — những câu bẫy thường gặp
* “Hệ thống dự đoán giá chứng khoán?” → *Không.* Đây là CSDL lưu và đánh giá dự báo; xác suất trong dữ liệu mẫu là giả lập.
* “Mọi kiểm thử đều đạt?” → Nói đúng theo `evidence/final/SUMMARY.md` và `docs/GATES.md`: có test **NOT RUN** (`CONC-20`, NOT VERIFIED) và 6 test V1 **NOT APPLICABLE** có giải thích.
* “BCNF?” → Chỉ khẳng định 3NF; `DailyPrice` là ngoại lệ BCNF có chủ ý.
