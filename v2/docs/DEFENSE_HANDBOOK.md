# DEFENSE_HANDBOOK — sổ tay bảo vệ (56 câu hỏi – trả lời)

Sinh viên: Lương Minh Quân (B24DCKD070) — Học phần Cơ sở dữ liệu, PTIT. Hệ thống: **MarketLab VN30 V2**, SQL Server / T-SQL, dữ liệu **mô phỏng**.

**Cách dùng.** Mỗi câu có: *Trả lời ngắn* (nói được trong 20–30 giây), *Bằng chứng* (test/tệp để chỉ ra khi bị hỏi “có chạy thật không?”) và, nếu cần, *Cạm bẫy*. Mọi con số lấy từ lần chạy thật trên SQL Server 17.0.1165.4. Điều chưa kiểm chứng được nêu rõ trong `LIMITATIONS.md` — **hãy nói điều đó trước khi hội đồng hỏi**.

**Ba câu mở đầu nên thuộc.**
1. *Đề tài là gì?* Một CSDL quan hệ T-SQL lưu giá, danh mục vũ trụ theo thời điểm, các lần chạy mô hình và dự báo xác suất; điểm trọng tâm là *đánh giá đúng thời điểm* (không nhìn trước tương lai) và *toàn vẹn dữ liệu bằng ràng buộc/trigger/giao dịch*.
2. *Em đã cải tiến gì so với V1?* Kiểm toán 22 vấn đề của V1 (9 tái hiện được, 10 xác nhận qua đọc mã, 3 chỉ phân tích mã); sửa 8 truy vấn sai; thêm sổ cái nhập liệu, bất biến dự báo, universe theo thời điểm, hàm đánh giá duy nhất; có test.
3. *Giới hạn lớn nhất?* Chỉ một instance/phiên bản SQL Server; dữ liệu mô phỏng; chưa kiểm thử point-in-time restore, đồng thời cao, deadlock quy mô lớn.

---

## A. Mô hình dữ liệu và chuẩn hoá

**1. Có bao nhiêu bảng, vì sao?** 16 bảng thực thể + 1 bảng staging `stg.DailyPriceImport`; 21 khoá ngoại. V1 có 13 bảng; V2 thêm `ImportBatch`, `ImportReject`, `PriceCorrectionLog` vì mỗi bảng chứa thuộc tính của một *nhóm* dòng hoặc lịch sử nhiều lần (nếu đặt thành cột sẽ lặp dữ liệu hoặc mất lịch sử). *Bằng chứng:* `NORMALIZATION_DESIGN.md` §4, `DOCS-06`.

**2. Hạt dữ liệu (grain) của `DailyPrice` là gì?** Một dòng = giá OHLCV của một mã, trong một phiên, của một dataset. Khoá chính `(DatasetId, StockId, TradeDate)`. Thiếu giá = không có dòng, không phải 0.

**3. Vì sao cần bảng `Dataset`?** Cùng một mã có thể có nhiều bộ giá khác nhau về đơn vị, cơ sở điều chỉnh, quyền sử dụng, mốc quan sát. Trộn chúng là lỗi nguy hiểm (dataset 2 của dữ liệu mẫu có đơn vị ×1000). *Bằng chứng:* Q02, Q12 trong `QUERY_HANDBOOK.md`.

**4. Hệ thống đạt chuẩn mấy?** Em chứng minh **1NF, 2NF, 3NF** cho từng bảng bằng danh sách phụ thuộc hàm. Em **không** tuyên bố BCNF cho toàn lược đồ: `DailyPrice` có `BatchId → DatasetId` với `BatchId` không phải siêu khoá nên **vi phạm BCNF** (nhưng vẫn 3NF). *Cạm bẫy:* nói “đạt BCNF hết” là sai.

**5. Nếu vi phạm BCNF sao vẫn giữ?** Lưu `DatasetId` ở `DailyPrice` cho phép khoá ngoại tổng hợp `(DatasetId, BatchId) → ImportBatch` — CSDL tự bảo đảm giá và lô cùng dataset, không cần trigger và không có cửa sổ race. Đây là phi chuẩn hoá có chủ ý, được ghi tài liệu. *Bằng chứng:* `IMP-17`.

**6. `ImportBatch` có bộ đếm dẫn xuất — có phải dư thừa?** Có, dư thừa *có kiểm soát*: CHECK buộc cân bằng khi lô đóng, trigger niêm phong chặn sửa (51045). Đổi lại, đối soát nhanh (Q26).

**7. Phụ thuộc hàm là gì? Cho ví dụ.** `X → Y`: biết X xác định duy nhất Y. Ví dụ `(RunId, OriginDate) → TargetDate` ở `ForecastOrigin`; vì thế ngày đích không lặp ở mỗi dòng `Prediction`.

**8. 2NF vi phạm khi nào?** Khi thuộc tính không khoá phụ thuộc một *phần* khoá ghép. Nếu để `IndustryName` ở `Stock` thì không vi phạm 2NF (khoá đơn) nhưng vi phạm 3NF (`IndustryId → IndustryName`); vì vậy tách `Industry`.

**9. Vì sao `Stock.IndustryId` cho phép NULL?** Ngành có thể chưa được xác minh; NULL = “chưa biết”. Q03 và Q05 xử lý đúng NULL (nhóm riêng, không coi là 0).

**10. Thiếu giá khác 0 giá như thế nào?** Giá 0 vi phạm `CK_DailyPrice_Positive`; thiếu giá là *không có dòng*. Q16/Q28 phân biệt 3 loại thiếu: chưa quan sát, không kỳ vọng (không thuộc vũ trụ), thiếu thật.

**11. `IndexMembership` lưu khoảng thời gian — vì sao?** Thành viên chỉ số thay đổi theo thời gian; lưu `[ValidFrom, ValidTo]` cho phép hỏi “tại ngày D mã nào thuộc chỉ số” (hàm `fn_IndexMembersAsOf`) và tránh thiên lệch sống sót (Q24).

**12. Có khoá ngoại tổng hợp nào đáng nói?** `Dataset(UniverseIndexId, MarketId) → StockIndex(IndexId, MarketId)` buộc vũ trụ cùng thị trường với dataset; `DailyPrice(DatasetId, BatchId)`; `DailyPrice(DatasetId, TradeDate) → TradingDay`.

**13. ERD được kiểm chứng thế nào?** Sinh từ metadata `sys.*` của chính CSDL (`erd/metadata.json`), kiểm tra bằng `DOCS-04`: cùng bảng, cột, khoá ngoại. Có 3 dạng: khái niệm, logic (Mermaid), vật lý (PNG/SVG/PDF).

## B. Ràng buộc, trigger, mã lỗi

**14. Ràng buộc nào do khai báo, cái nào phải trigger?** Khai báo (PK/FK/UNIQUE/CHECK) cho mọi thứ biểu diễn được trên một dòng hoặc khoá; trigger cho quy tắc liên bảng: không chồng lấn thành viên (51004), dự báo thuộc vũ trụ (51041), bất biến dự báo (51040)… *Bằng chứng:* `NORMALIZATION_DESIGN.md` §5.

**15. Trigger của em có xử lý nhiều dòng không?** Có. Mọi trigger set-based, đọc toàn bộ `inserted`/`deleted`, không giả định một dòng. Test: một `UPDATE` 17 dòng bị từ chối cả lệnh (`INT-21`).

**16. V1 thiếu quy tắc toàn vẹn nào?** Đã tái hiện trên một CSDL V1 cách ly: `UPDATE` một dự báo đã lưu được chấp nhận (B-16) và đổi `DatasetCode` của dataset đang dùng được chấp nhận (B-17); trigger dự báo cũng không kiểm tra tư cách thành viên tại ngày gốc (B-15, xác nhận qua đọc mã). V2 thêm các luật đó (`INT-32`, `INT-36b`, `INT-24`). Xem `BASELINE_AUDIT.md`.

**17. Vì sao tự đặt mã lỗi 51xxx?** Để ứng dụng/test phân biệt đúng nguyên nhân (một mã cho một quy tắc), thay vì so khớp văn bản. Danh mục ở `ERROR_CODES.md`; `DOCS-05` kiểm tra mọi mã dùng trong SQL đều có tài liệu.

**18. Dự báo đã lưu có bất biến không?** Có: trigger chặn UPDATE/DELETE (51040). Đính chính một dự báo = thêm run mới, không sửa. Demo 1.

**19. Dataset đã có run có bị đổi tên được không?** Không (51007): ngữ nghĩa dataset đóng băng khi đã dùng. Mã `DatasetCode` cũng bất biến (`INT-36b`).

**20. Sao phải có `ObservedThrough`?** Là ngày cuối nguồn đã quan sát; dự báo có ngày đích sau mốc này không bao giờ được chấm (trạng thái `BEYOND_OBSERVED`), tránh tạo “nhãn” từ dữ liệu chưa tồn tại.

## C. Đánh giá, point-in-time

**21. Định nghĩa đánh giá nằm ở đâu?** Duy nhất ở `fn_PredictionEvaluation(@AsOfDate)`. Mọi view/thủ tục/truy vấn gọi hàm này; không có logic đánh giá thứ hai có thể lệch. *Bằng chứng:* `EVALUATION_DEFINITION.md`.

**22. Có những trạng thái nào?** Bảy: `ASOF_MISSING`, `NOT_OUT_OF_SAMPLE`, `IMMATURE`, `BEYOND_OBSERVED`, `MISSING_ORIGIN_PRICE`, `MISSING_TARGET_PRICE`, `ELIGIBLE`, ưu tiên theo thứ tự đó. Mỗi dự báo đúng một trạng thái; tổng các trạng thái = số dự báo lưu (`EVAL-07`).

**23. “Không dùng đồng hồ hệ thống” nghĩa là gì?** Kết quả không phụ thuộc `GETDATE()`; người gọi truyền `@AsOfDate`. Chạy lại ngày mai cho cùng kết quả (tái lập). Q29 minh hoạ độ trưởng thành thay đổi theo AsOf.

**24. Điểm của dự báo chưa trưởng thành là gì?** NULL, không phải 0: số 0 sẽ làm sai trung bình (`EVAL-09`, `EVAL-10`).

**25. Brier, log-loss tính ra sao, biên?** Brier = (p − y)²; log-loss = −[y·ln p + (1−y)·ln(1−p)] với p kẹp trong [1e-12, 1−1e-12] để không ra vô cực. Nhãn dự đoán: p ≥ ngưỡng ⇒ 1; hoà ⇒ nhãn 0. Kết quả được so với một **phép tính độc lập bằng Python** (`independent_eval.py`).

**26. Vì sao run 1 có log-loss 0,6931?** Vì mọi p = 0,5 ⇒ −ln 0,5 = ln 2 ≈ 0,6931; Brier 0,25. Đây là *dữ liệu mô phỏng* nên không có ý nghĩa dự báo thị trường.

**27. So sánh hai mô hình sao cho công bằng?** Chỉ trên tập quan sát chung (Q23, `usp_CompareModels`): run 3 chấm được 106, run 4 là 100; so trên 100 chung. Chênh Brier 0,0001 quá nhỏ để kết luận.

**28. Universe tại thời điểm là gì, vì sao quan trọng?** Danh sách mã *thật sự* thuộc chỉ số tại ngày gốc. Dùng danh sách cuối kỳ cho quá khứ gây thiên lệch sống sót và nhìn trước. Q24: cùng con số 7 nhưng khác thành phần. Demo 2.

**29. Q10 V1 trả 0 dòng — vì sao V2 trả 20?** V1 so sánh theo `StockId` toàn cục nên không thấy dự báo thiếu theo ngày. V2 dùng universe tại ngày gốc + `EXCEPT`: 14 dòng từ khoảng trống có sẵn trong fixture (ngày 17/02 của run 1, 2) và 6 dòng cài chủ ý ở run 4.

**30. Cơ sở điều chỉnh giá (`AdjustmentBasis`)?** Mặc định `UNKNOWN`; V2 không giả định giá đã điều chỉnh cổ tức/chia tách. Đây là điểm trung thực: nhãn tăng/giảm trên giá chưa điều chỉnh có thể sai ở ngày chia tách.

## D. Truy vấn

**31. Truy vấn nào là JOIN ngoài?** Q03 (LEFT anti-join), Q04 (FULL), Q16 (LEFT trên lưới), Q26 (LEFT giữ dataset rỗng), Q27 (RIGHT). Điều kiện lọc phía bị thiếu phải ở `ON`, hoặc dùng `IS NULL` ở `WHERE` có chủ ý.

**32. UNION khác UNION ALL?** Q08: UNION = 16 (khử trùng), UNION ALL = 32.

**33. NOT IN vs NOT EXISTS?** Q18: cột con có NULL ⇒ `NOT IN` trả 0 dòng (UNKNOWN), `NOT EXISTS` đúng (1).

**34. RANK / DENSE_RANK / ROW_NUMBER?** Q21. Khi hoà: RANK (1,1,3), DENSE_RANK (1,1,2), ROW_NUMBER (1,2,3). Trong dữ liệu mẫu hai hạng đầu không hoà nên ba giá trị trùng; vì thế cần giải thích chứ không chỉ chỉ vào kết quả.

**35. Q03 trả 0 dòng — có phải lỗi?** Không. Cả 8 mã đều có ngành. Tập rỗng của một truy vấn kiểm tra chất lượng nghĩa là “không có vấn đề”; để chứng minh truy vấn hoạt động, gán NULL ngành cho một mã trong giao dịch thử và chạy lại.

**36. Q11: vì sao `%A%` ra 0 và `DEMO0\_` ra 0?** Mã đều dạng `DEMO0n`, không có chữ A; `\_` là dấu gạch dưới *thật* (ESCAPE) mà không mã nào có. `DEMO0_` ra 8 vì `_` là một ký tự bất kỳ.

**37. Q22 vì sao biến động lớn nhất nằm giữa hai ngày cách nhau 2 ngày lịch?** Vì phiên 05/02 của DEMO04 thiếu giá (Q16). `LAG` lấy dòng trước, không phải phiên trước. Cột `CalendarDaysBetween` để lộ điều này.

**38. Hàm cửa sổ có chạy trên dòng NULL không?** `LAG` dòng đầu trả NULL; em giữ NULL thay vì 0 để không bịa lợi suất.

**39. `CROSS APPLY` dùng khi nào?** Khi vế phải là hàm bảng phụ thuộc từng dòng bên trái: Q10 (`fn_IndexMembersAsOf` theo ngày gốc), Q29 (`fn_PredictionEvaluation` theo AsOf).

**40. Truy vấn tương quan vs JOIN?** Q07: so sánh khối lượng với trung bình của chính mã đó trong chính dataset đó. Có thể viết bằng window `AVG() OVER`, nhưng truy vấn con tương quan thể hiện ý nghĩa trực tiếp; optimizer thường biến đổi thành cùng kế hoạch.

## E. Thủ tục, giao dịch, đồng thời

**41. ACID — nói bằng ví dụ của đề tài.** Atomicity: `usp_AddPrediction` hoặc ghi cả `ForecastOrigin` lẫn `Prediction` hoặc không gì (`PROC-14`). Consistency: ràng buộc + trigger. Isolation: khoá phạm vi `UPDLOCK, HOLDLOCK`. Durability: sổ cái `FAILED` ghi ngoài giao dịch đã rollback. Bảng đầy đủ ở `TRANSACTIONS_CONCURRENCY.md` §1.

**42. Vì sao thủ tục dùng `XACT_ABORT OFF`?** Em *đo*: với `XACT_ABORT ON` mọi lỗi làm giao dịch hỏng (state −1) nên savepoint không bao giờ dùng được (`PROC-19`); với OFF, lỗi trong thủ tục để state 1 và rollback về savepoint chạy (`PROC-12`). V1 có nhánh savepoint là mã chết (B-10).

**43. Lỗi từ trigger khác lỗi từ thủ tục thế nào?** `THROW` trong trigger khiến giao dịch trong `TRY…CATCH` của người gọi thành −1 (chỉ còn ROLLBACK), còn nếu người gọi không có `TRY…CATCH` thì engine rollback toàn bộ giao dịch (`PROC-18`, `PROC-18b`). Vì vậy thủ tục kiểm tra trước các luật của trigger để lỗi đến dưới dạng khả phục hồi (`PROC-17`).

**44. Savepoint dùng để làm gì?** Khi người gọi đã có giao dịch, thủ tục đặt `SAVE TRANSACTION`; lỗi ⇒ chỉ hoàn tác phần của thủ tục, giao dịch người gọi tiếp tục. Demo 4.

**45. Vì sao `usp_ImportDailyPrices` không chạy trong giao dịch của người gọi?** Vì sổ cái `FAILED` phải bền; nếu nằm trong giao dịch ngoài thì bị rollback theo. Thủ tục từ chối với 51050.

**46. Race condition nào em tìm thấy?** “Kiểm tra rồi chèn” trên cùng khoá, nhập cùng tệp hai lần, tạo lô thủ công đồng thời, thêm khoảng thành viên chồng lấn, thu hẹp thành viên làm mồ côi dự báo. Mỗi cái có cơ chế chặn và test (`CONC-01`, `CONC-02`, `CONC-03`, `CONC-04`, `CONC-08`, `CONC-09`, `CONC-10`).

**47. Chứng minh “B bị A chặn” thế nào?** Truy vấn `sys.dm_exec_requests.blocking_session_id` từ phiên thứ ba — không chỉ dựa vào thời gian chờ.

**48. Deadlock đã tái hiện chưa?** Có, `CONC-18`: hai phiên cập nhật ngược thứ tự; engine giết một nạn nhân (1205), rollback; phiên kia chạy tiếp; nạn nhân thử lại thành công. Không đưa vào demo trực tiếp vì thời điểm không ổn định.

**49. Năm mức cô lập — hiện tượng nào tái hiện?** READ UNCOMMITTED: dirty read (`CONC-12`); READ COMMITTED: non-repeatable (`CONC-13`) và phantom (`CONC-16`); REPEATABLE READ chặn non-repeatable (`CONC-14`); SERIALIZABLE chặn phantom (`CONC-17`); SNAPSHOT: người đọc không bị chặn (`CONC-15`).

**50. Có lỗi nào trong bộ test của chính em không?** Có một: `CONC-16` từng fail một lần vì kết nối lấy từ pool ODBC còn giữ mức cô lập SNAPSHOT của test trước (lỗi 3952 cho người ghi). Em sửa bằng cách mỗi phiên test đặt rõ `READ COMMITTED` khi mở, rồi chạy lại: 19 PASS. Đây là lỗi của *bộ test*, không phải của CSDL.

**51. Cái gì chưa được xác minh về đồng thời?** `CONC-20`: NOT VERIFIED — nhiều instance, Availability Group, leo thang khoá dưới tải, thông lượng ghi cao.

## F. Nhập liệu, sao lưu, di chuyển

**52. Nhập liệu V2 xử lý dòng xấu thế nào?** Qua bảng staging toàn chuỗi; chín lý do loại (ví dụ `BAD_NUMBER`, `UNKNOWN_TICKER`, `NOT_TRADING_DAY`, `OHLC_INVALID`); chế độ `ABORT` từ chối cả lô (51053) và vẫn ghi lô `FAILED` + chi tiết; chế độ `SKIP` nhận dòng tốt, ghi dòng xấu vào `ImportReject`. Cùng SHA-256 ⇒ 51052. Demo 3.

**53. Sao lưu/khôi phục đã làm gì?** Full backup `COPY_ONLY` có `CHECKSUM`, `RESTORE VERIFYONLY`, mô phỏng hỏng (xoá 129 dự báo của run 1: 482 → 353), khôi phục vào một CSDL *mới*, so dấu vân tay 16 bảng giống nhau, 15 trigger bật. **Point-in-time restore NOT VERIFIED.** Tệp `.bak` còn trong thư mục sao lưu mặc định của instance (không có quyền xoá) — cần dọn tay.

**54. Migration V1 → V2 an toàn thế nào?** Script từ chối CSDL không phải V1, thiếu ràng buộc, trigger bị tắt; không mất dữ liệu (băm SHA-256 từng dòng bằng nhau); idempotent; có thể tiếp tục nếu bị ngắt; kết quả trùng bản cài mới (`MIG-04`, `MIG-07`, `MIG-10`, `MIG-11`, `MIG-12`, `MIG-13`, `MIG-14`). Chuỗi 12 bảng → V1 → V2 **chưa** thử.

**55. 44 test V1 còn chạy không?** Chạy nguyên văn: 38 PASS, 6 NOT APPLICABLE với lý do hợp đồng thay đổi và mã lỗi dự kiến, 0 chưa giải thích (`COMPAT-99`). Không test nào bị sửa hay xoá âm thầm.

## G. Bảo mật, hiệu năng, trung thực

**56. Phân quyền và hiệu năng — điều em dám nói và không dám nói?**
* *Bảo mật:* ba vai trò (`ml_data_operator`, `ml_research_analyst`, `ml_examiner_readonly`), GRANT/DENY, thử bằng `EXECUTE AS USER … WITHOUT LOGIN`; DENY thắng GRANT; không có mật khẩu/đăng nhập thật trong repo. Không làm TDE, RLS, Audit.
* *Hiệu năng:* ở 1 triệu dòng giá, truy vấn theo ngày dùng 11 logical reads với chỉ mục so với 5 828 khi không có; truy vấn B4 65 so với 9 596. Cache **ấm**, trung vị 5 lần, một máy; không đo I/O vật lý lạnh; chi phí ghi của chỉ mục không kết luận được; `IX_ModelRun_Model` **không** được benchmark chứng minh (bảng `ModelRun` chỉ 2 dòng).
* *Trung thực dữ liệu:* mọi dữ liệu công khai là mô phỏng; dữ liệu nghiên cứu thật bị giữ lại vì quyền chưa xác lập; không phải khuyến nghị đầu tư.

---

## Phụ lục — những câu bẫy thường gặp
* “Hệ thống của em dự đoán giá chứng khoán?” → *Không.* Đây là CSDL lưu và đánh giá dự báo; xác suất trong dữ liệu mẫu là giả lập.
* “Tất cả kiểm thử đều đạt?” → Nói đúng: xem `GATES.md` và `evidence/final/SUMMARY.md` — có 1 test NOT RUN (CONC-20, NOT VERIFIED) và 6 NOT APPLICABLE có giải thích.
* “Em dùng AI hỗ trợ?” → Nói thật, nêu được từng quyết định thiết kế và chạy lại được test; mọi kết quả trong tài liệu truy ngược về lần chạy thật.
