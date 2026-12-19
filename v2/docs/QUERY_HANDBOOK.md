# QUERY_HANDBOOK — 30 truy vấn T-SQL của MarketLab V2

Mỗi truy vấn có đủ: mã/mức, câu hỏi nghiệp vụ, bảng, khái niệm, T-SQL, giải thích JOIN, lược đồ kết quả, **kết quả thực tế**, diễn giải, cạm bẫy, câu hỏi vấn đáp.

* Kết quả thực tế lấy từ phép chạy trên SQL Server 17.0.1165.4 (file `v2/evidence/final/query_outputs.json`); mỗi truy vấn được kiểm thử bằng cách so với **phép tính độc lập bằng Python** (`QRY-Qnn` trong `t_queries.py`).
* Mức: **A** cơ bản (5), **B** trung bình (16), **C** nâng cao (9). Q01–Q16 giữ số thứ tự của V1; 8 truy vấn V1 có lỗi (Q04, Q08, Q09, Q10, Q12, Q13, Q15, Q16) đã được sửa — xem `BASELINE_AUDIT.md`; Q17–Q30 là mới.
* Dữ liệu là **mô phỏng**; các con số chỉ để minh hoạ SQL, không phải bằng chứng về thị trường thật, không phải khuyến nghị đầu tư.

| ID | Mức | Tiêu đề |
|---|---|---|
| Q01 | A | Danh mục cổ phiếu và tình trạng metadata |
| Q02 | A | Giá gần nhất của từng cổ phiếu trong từng dataset (INNER JOIN) |
| Q03 | A | Cổ phiếu chưa có phân ngành (LEFT JOIN anti-join) |
| Q04 | B | Đối chiếu phạm vi có giá và có dự báo theo (dataset, mã) (FULL JOIN) |
| Q05 | B | Khối lượng trung bình theo ngành và dataset (GROUP BY, UNKNOWN không bị coi là 0) |
| Q06 | B | Mã có ít nhất N phiên giá trong dataset (GROUP BY + HAVING, tham số) |
| Q07 | B | Phiên có khối lượng vượt 1,20 lần trung bình của chính mã đó (truy vấn con tương quan) |
| Q08 | B | UNION so với UNION ALL trên tập khóa (dataset, mã) quản lý từ giá hoặc dự báo |
| Q09 | B | Hai run cùng dự báo những gì (INTERSECT, chọn run theo mã, không theo MIN/MAX) |
| Q10 | B | Dự báo đáng lẽ phải có nhưng chưa được lưu, theo universe tại ngày gốc (EXCEPT) |
| Q11 | A | Khớp mẫu với LIKE, ký tự đại diện và ESCAPE |
| Q12 | B | Cửa sổ 7 ngày lịch đầu tiên của TỪNG dataset (BETWEEN) |
| Q13 | B | 3 mã tăng giá nguồn mạnh nhất TRONG TỪNG dataset (ROW_NUMBER theo phân vùng) |
| Q14 | A | Hàm vô hướng: hướng lợi suất, NULL và tỷ lệ cực đoan |
| Q15 | B | Bảng điểm mô hình từ view (không dùng đồng hồ hệ thống, có kế toán loại trừ) |
| Q16 | B | Phiên thiếu giá so với universe tại thời điểm (LEFT JOIN trên lịch x membership) |
| Q17 | B | INSERT / UPDATE / DELETE với OUTPUT trong giao dịch rồi ROLLBACK |
| Q18 | B | NOT IN so với NOT EXISTS khi cột con chứa NULL |
| Q19 | B | Bán nối (semi-join) bằng EXISTS so với JOIN làm nhân đôi dòng |
| Q20 | B | Kế toán trạng thái đánh giá theo run tại một AsOfDate (tổng hợp có điều kiện) |
| Q21 | C | Xếp hạng khối lượng theo tháng: RANK, DENSE_RANK, ROW_NUMBER |
| Q22 | C | Biến động một phiên lớn nhất bằng LAG (phiên đầu là NULL, không phải 0) |
| Q23 | C | So sánh cặp hai mô hình CHỈ trên tập quan sát chung (common support) |
| Q24 | C | Universe tại thời điểm so với danh sách cuối kỳ áp ngược (survivorship / look-ahead) |
| Q25 | C | Truy vết nguồn gốc của một dự báo tới lô nhập giá (provenance) |
| Q26 | C | Đối soát sổ cái nhập liệu với dữ liệu (LEFT JOIN, số 0 có nghĩa) |
| Q27 | B | RIGHT JOIN với bảng tạm: lưới lịch x danh sách theo dõi (và cái bẫy bỏ qua membership) |
| Q28 | C | Ba loại thiếu dữ liệu: phân loại từng ô (mã x phiên) của lưới |
| Q29 | C | Độ trưởng thành của dự báo theo thời gian: một run, nhiều AsOfDate (CROSS APPLY) |
| Q30 | C | Hiệu chỉnh xác suất theo nhóm 0,2 và cờ mẫu nhỏ |

## Q01 — Danh mục cổ phiếu và tình trạng metadata

**Mức:** A — cơ bản  ·  **Test:** `QRY-Q01`

**1. Câu hỏi nghiệp vụ.** Danh mục cổ phiếu và mã nào còn thiếu thông tin ngành?

**2. Bảng/đối tượng.** Stock, Market

**3. Khái niệm.** SELECT, JOIN, CASE, COALESCE (NULL = chưa biết)

**4. T-SQL.**

```sql
SELECT s.StockId,s.Ticker,COALESCE(s.CompanyName,N'(chua co)') AS CompanyName,
       CASE WHEN s.IndustryId IS NULL THEN 'UNKNOWN' ELSE 'KNOWN' END AS IndustryStatus,s.IsSynthetic,m.MarketCode
FROM dbo.Stock s JOIN dbo.Market m ON m.MarketId=s.MarketId
ORDER BY s.Ticker;
```

**5. Giải thích JOIN / cấu trúc.** `Stock` nối `Market` theo `MarketId` (khoá ngoại, mỗi mã đúng một thị trường) nên là INNER JOIN và không mất dòng. Tên công ty NULL được hiển thị `(chua co)` thay vì bịa ra giá trị.

**6. Lược đồ kết quả.** 6 cột: `StockId`, `Ticker`, `CompanyName`, `IndustryStatus`, `IsSynthetic`, `MarketCode` — 8 dòng.

**7. Kết quả thực tế.**

| StockId | Ticker | CompanyName | IndustryStatus | IsSynthetic | MarketCode |
|---|---|---|---|---|---|
| 1 | DEMO01 | Công ty mô phỏng 1 | KNOWN | True | DEMO |
| 2 | DEMO02 | Công ty mô phỏng 2 | KNOWN | True | DEMO |
| 3 | DEMO03 | Công ty mô phỏng 3 | KNOWN | True | DEMO |
| 4 | DEMO04 | Công ty mô phỏng 4 | KNOWN | True | DEMO |
| 5 | DEMO05 | Công ty mô phỏng 5 | KNOWN | True | DEMO |
| 6 | DEMO06 | Công ty mô phỏng 6 | KNOWN | True | DEMO |
| 7 | DEMO07 | Công ty mô phỏng 7 | KNOWN | True | DEMO |
| 8 | DEMO08 | Công ty mô phỏng 8 | KNOWN | True | DEMO |

**8. Diễn giải.** 8 mã mô phỏng DEMO01–DEMO08, cả 8 đều `KNOWN` (có ngành) và `IsSynthetic = 1`. Cột `IndustryStatus` cho thấy NULL của `IndustryId` được hiểu là *chưa biết*, không phải 0 hay chuỗi rỗng.

**9. Cạm bẫy.** Dùng `ISNULL(CompanyName,'')` sẽ làm tên 'chưa biết' lẫn với tên rỗng; không dùng cột ngành để suy ra `UNKNOWN` bằng `= 0`.

**10. Câu hỏi vấn đáp.** Vì sao `IndustryId` cho phép NULL?

**11. Gợi ý trả lời.** Vì ngành có thể chưa được xác minh; NULL biểu diễn đúng 'chưa biết'. Ép một ngành giả sẽ làm sai thống kê theo ngành (Q05 hiển thị nhóm riêng).

---

## Q02 — Giá gần nhất của từng cổ phiếu trong từng dataset (INNER JOIN)

**Mức:** A — cơ bản  ·  **Test:** `QRY-Q02`

**1. Câu hỏi nghiệp vụ.** Giá đóng cửa gần nhất của từng mã, trong từng dataset, kèm đơn vị?

**2. Bảng/đối tượng.** vw_LatestStockPrice (Dailyprice), Stock, Dataset

**3. Khái niệm.** INNER JOIN nhiều bảng, view

**4. T-SQL.**

```sql
SELECT d.DatasetCode,s.Ticker,p.TradeDate,p.ClosePrice,p.PriceUnit,p.PriceBasis
FROM dbo.vw_LatestStockPrice p
INNER JOIN dbo.Stock s ON s.StockId=p.StockId
INNER JOIN dbo.Dataset d ON d.DatasetId=p.DatasetId
ORDER BY d.DatasetCode,s.Ticker;
```

**5. Giải thích JOIN / cấu trúc.** View đã chọn phiên mới nhất theo `(DatasetId, StockId)`. Hai INNER JOIN đưa vào mã và mã dataset; vì khoá ngoại bắt buộc nên không mất dòng.

**6. Lược đồ kết quả.** 6 cột: `DatasetCode`, `Ticker`, `TradeDate`, `ClosePrice`, `PriceUnit`, `PriceBasis` — 16 dòng.

**7. Kết quả thực tế.**

| DatasetCode | Ticker | TradeDate | ClosePrice | PriceUnit | PriceBasis |
|---|---|---|---|---|---|
| SYNTHETIC_DEMO_V1 | DEMO01 | 2025-02-19 | 25.728800 | Đơn vị mô phỏng | SOURCE_CLOSE |
| SYNTHETIC_DEMO_V1 | DEMO02 | 2025-02-19 | 26.582900 | Đơn vị mô phỏng | SOURCE_CLOSE |
| SYNTHETIC_DEMO_V1 | DEMO03 | 2025-02-19 | 27.875700 | Đơn vị mô phỏng | SOURCE_CLOSE |
| SYNTHETIC_DEMO_V1 | DEMO04 | 2025-02-19 | 30.257300 | Đơn vị mô phỏng | SOURCE_CLOSE |
| SYNTHETIC_DEMO_V1 | DEMO05 | 2025-02-19 | 33.376900 | Đơn vị mô phỏng | SOURCE_CLOSE |
| SYNTHETIC_DEMO_V1 | DEMO06 | 2025-02-19 | 36.205100 | Đơn vị mô phỏng | SOURCE_CLOSE |
| SYNTHETIC_DEMO_V1 | DEMO07 | 2025-02-19 | 37.980500 | Đơn vị mô phỏng | SOURCE_CLOSE |
| SYNTHETIC_DEMO_V1 | DEMO08 | 2025-02-19 | 38.909600 | Đơn vị mô phỏng | SOURCE_CLOSE |
| SYNTHETIC_DEMO_V2_ALT | DEMO01 | 2025-02-19 | 25728.800000 | Nghìn đơn vị mô phỏng (x1000) | SOURCE_CLOSE |
| SYNTHETIC_DEMO_V2_ALT | DEMO02 | 2025-02-19 | 26582.900000 | Nghìn đơn vị mô phỏng (x1000) | SOURCE_CLOSE |
| SYNTHETIC_DEMO_V2_ALT | DEMO03 | 2025-02-19 | 27875.700000 | Nghìn đơn vị mô phỏng (x1000) | SOURCE_CLOSE |
| SYNTHETIC_DEMO_V2_ALT | DEMO04 | 2025-02-19 | 30257.300000 | Nghìn đơn vị mô phỏng (x1000) | SOURCE_CLOSE |
| … còn 4 dòng nữa (đầy đủ ở `v2/evidence/final/query_outputs.json`) | | | | | |

**8. Diễn giải.** 16 dòng = 8 mã × 2 dataset có giá; dataset 3 (sandbox) không có giá nên **không xuất hiện** — điều đúng. Đơn vị `Đơn vị mô phỏng` và `SOURCE_CLOSE` đi kèm để không so sánh nhầm đơn vị giữa dataset.

**9. Cạm bẫy.** Chỉ nối theo `StockId` mà quên `DatasetId` sẽ nhân dòng hoặc trộn giá hai dataset.

**10. Câu hỏi vấn đáp.** Tại sao dataset 3 không có dòng nào?

**11. Gợi ý trả lời.** INNER JOIN chỉ giữ dòng có đủ bên; dataset 3 chưa có giá. Muốn thấy nó với giá NULL phải dùng LEFT JOIN từ `Dataset` (như Q26).

---

## Q03 — Cổ phiếu chưa có phân ngành (LEFT JOIN anti-join)

**Mức:** A — cơ bản  ·  **Test:** `QRY-Q03`

**1. Câu hỏi nghiệp vụ.** Có cổ phiếu nào chưa có phân ngành không?

**2. Bảng/đối tượng.** Stock, Industry

**3. Khái niệm.** LEFT JOIN anti-join (`WHERE bên phải IS NULL`)

**4. T-SQL.**

```sql
SELECT s.Ticker,i.IndustryName
FROM dbo.Stock s LEFT JOIN dbo.Industry i ON i.IndustryId=s.IndustryId
WHERE i.IndustryId IS NULL
ORDER BY s.Ticker;
```

**5. Giải thích JOIN / cấu trúc.** LEFT JOIN giữ mọi `Stock`; dòng nào không khớp `Industry` có `i.IndustryId IS NULL`. Điều kiện lọc đặt ở WHERE (sau JOIN) nên đúng ý anti-join.

**6. Lược đồ kết quả.** 2 cột: `Ticker`, `IndustryName` — 0 dòng.

**7. Kết quả thực tế.**

*(0 dòng — tập rỗng; ý nghĩa ở mục 8.)*

**8. Diễn giải.** **0 dòng — và đó là kết quả đúng**: cả 8 mã mô phỏng đều có ngành (xem `KNOWN` ở Q01). Truy vấn là một *phép kiểm tra chất lượng*; tập rỗng nghĩa là không có vấn đề, không phải lỗi truy vấn. Để chứng minh truy vấn hoạt động, gán `IndustryId = NULL` cho một mã trong giao dịch thử thì mã đó sẽ hiện ra.

**9. Cạm bẫy.** Đặt điều kiện `i.IndustryName IS NULL` vào ON thay vì WHERE sẽ trả về mọi dòng.

**10. Câu hỏi vấn đáp.** Một kết quả rỗng nghĩa là gì ở đây?

**11. Gợi ý trả lời.** Không có mã nào thiếu ngành. Tôi giải thích tập rỗng thay vì coi là lỗi; với kiểm tra chất lượng, rỗng là trạng thái tốt.

---

## Q04 — Đối chiếu phạm vi có giá và có dự báo theo (dataset, mã) (FULL JOIN)

**Mức:** B — trung bình  ·  **Test:** `QRY-Q04`

**1. Câu hỏi nghiệp vụ.** Với từng cặp (dataset, mã): có giá không, có dự báo không?

**2. Bảng/đối tượng.** DailyPrice, Prediction, ModelRun

**3. Khái niệm.** FULL JOIN, CTE, DISTINCT, khoá ghép

**4. T-SQL.**

```sql
WITH P AS(SELECT DISTINCT DatasetId,StockId FROM dbo.DailyPrice),
     F AS(SELECT DISTINCT r.DatasetId,p.StockId FROM dbo.Prediction p JOIN dbo.ModelRun r ON r.RunId=p.RunId)
SELECT COALESCE(P.DatasetId,F.DatasetId) AS DatasetId,COALESCE(P.StockId,F.StockId) AS StockId,
       CASE WHEN P.StockId IS NULL THEN 0 ELSE 1 END AS HasPrice,
       CASE WHEN F.StockId IS NULL THEN 0 ELSE 1 END AS HasForecast
FROM P FULL JOIN F ON F.DatasetId=P.DatasetId AND F.StockId=P.StockId
ORDER BY DatasetId,StockId;
```

**5. Giải thích JOIN / cấu trúc.** Hai tập khoá `(DatasetId, StockId)`: `P` từ giá, `F` từ dự báo (dự báo không có `DatasetId` nên đi qua `ModelRun`). FULL JOIN theo **cả hai cột** giữ phần chỉ có ở một phía. V1 nối chỉ theo `StockId` nên trộn các dataset (lỗi B-01).

**6. Lược đồ kết quả.** 4 cột: `DatasetId`, `StockId`, `HasPrice`, `HasForecast` — 16 dòng.

**7. Kết quả thực tế.**

| DatasetId | StockId | HasPrice | HasForecast |
|---|---|---|---|
| 1 | 1 | 1 | 1 |
| 1 | 2 | 1 | 1 |
| 1 | 3 | 1 | 1 |
| 1 | 4 | 1 | 1 |
| 1 | 5 | 1 | 1 |
| 1 | 6 | 1 | 1 |
| 1 | 7 | 1 | 1 |
| 1 | 8 | 1 | 1 |
| 2 | 1 | 1 | 1 |
| 2 | 2 | 1 | 1 |
| 2 | 3 | 1 | 1 |
| 2 | 4 | 1 | 1 |
| … còn 4 dòng nữa (đầy đủ ở `v2/evidence/final/query_outputs.json`) | | | |

**8. Diễn giải.** 16 dòng, đều `(1,1)`: ở dữ liệu mẫu mọi mã có giá cũng có dự báo trong cả hai dataset 1, 2. FULL JOIN ở đây là *công cụ phát hiện lệch*; kiểm thử đối chứng chèn giá vào dataset 3 làm xuất hiện `(3,1,1,0)` còn bản V1 vẫn im lặng.

**9. Cạm bẫy.** `FULL JOIN` + `WHERE p.x = …` biến thành INNER JOIN; luôn `COALESCE` các cột khoá từ hai phía.

**10. Câu hỏi vấn đáp.** Vì sao phải nối theo cả `DatasetId`?

**11. Gợi ý trả lời.** Cùng một mã có thể có giá ở dataset A nhưng dự báo ở dataset B; nối theo mã đơn lẻ làm hai phía 'khớp' giả (lỗi V1).

---

## Q05 — Khối lượng trung bình theo ngành và dataset (GROUP BY, UNKNOWN không bị coi là 0)

**Mức:** B — trung bình  ·  **Test:** `QRY-Q05`

**1. Câu hỏi nghiệp vụ.** Khối lượng trung bình theo ngành, tách theo dataset?

**2. Bảng/đối tượng.** DailyPrice, Dataset, Stock, Industry

**3. Khái niệm.** GROUP BY nhiều cột, AVG, LEFT JOIN (NULL ≠ 0)

**4. T-SQL.**

```sql
SELECT d.DatasetCode,COALESCE(i.IndustryName,N'(chua co metadata nganh)') AS IndustryName,
       COUNT_BIG(*) AS PriceRows,AVG(CONVERT(decimal(25,2),p.Volume)) AS AverageVolume
FROM dbo.DailyPrice p
JOIN dbo.Dataset d ON d.DatasetId=p.DatasetId
JOIN dbo.Stock s ON s.StockId=p.StockId
LEFT JOIN dbo.Industry i ON i.IndustryId=s.IndustryId
GROUP BY d.DatasetCode,i.IndustryName
ORDER BY d.DatasetCode,IndustryName;
```

**5. Giải thích JOIN / cấu trúc.** `DailyPrice` → `Dataset` (INNER) và `Stock` (INNER) rồi LEFT JOIN `Industry` để mã không có ngành không biến mất; nhóm theo `DatasetCode` và tên ngành.

**6. Lược đồ kết quả.** 4 cột: `DatasetCode`, `IndustryName`, `PriceRows`, `AverageVolume` — 4 dòng.

**7. Kết quả thực tế.**

| DatasetCode | IndustryName | PriceRows | AverageVolume |
|---|---|---|---|
| SYNTHETIC_DEMO_V1 | Ngành mô phỏng 1 | 140 | 15900.000000 |
| SYNTHETIC_DEMO_V1 | Ngành mô phỏng 2 | 140 | 19900.000000 |
| SYNTHETIC_DEMO_V2_ALT | Ngành mô phỏng 1 | 138 | 15886.956521 |
| SYNTHETIC_DEMO_V2_ALT | Ngành mô phỏng 2 | 116 | 19815.517241 |

**8. Diễn giải.** 4 dòng: dataset 1 — 140 dòng giá/ngành, trung bình 15 900 và 19 900; dataset 2 — 138 dòng/trung bình 15 886,96 và 116 dòng/19 815,52 (khác dataset 1 vì dataset 2 có 4 lỗ hổng giá và DEMO08 chỉ có từ 03/02). Trộn hai dataset (như V1) sẽ cho một con số không thuộc dataset nào.

**9. Cạm bẫy.** `AVG` trên `bigint` cắt phần thập phân — nên ép `decimal` trước. Gom theo `IndustryName` mà quên `DatasetCode`.

**10. Câu hỏi vấn đáp.** Mã không có ngành xuất hiện thế nào?

**11. Gợi ý trả lời.** Nhóm `(chua co metadata nganh)` nhờ LEFT JOIN + COALESCE trên nhãn; nó không bị đếm là 0.

---

## Q06 — Mã có ít nhất N phiên giá trong dataset (GROUP BY + HAVING, tham số)

**Mức:** B — trung bình  ·  **Test:** `QRY-Q06`

**1. Câu hỏi nghiệp vụ.** Những mã có ít nhất N phiên giá (N = 34) trong từng dataset?

**2. Bảng/đối tượng.** DailyPrice, Dataset, Stock

**3. Khái niệm.** GROUP BY + HAVING, tham số

**4. T-SQL.**

```sql
DECLARE @MinSessions int=34;
SELECT d.DatasetCode,s.Ticker,COUNT(*) AS ObservedSessions
FROM dbo.DailyPrice p JOIN dbo.Dataset d ON d.DatasetId=p.DatasetId JOIN dbo.Stock s ON s.StockId=p.StockId
GROUP BY d.DatasetCode,s.Ticker
HAVING COUNT(*)>=@MinSessions
ORDER BY d.DatasetCode,s.Ticker;
```

**5. Giải thích JOIN / cấu trúc.** Nhóm theo `(dataset, mã)` rồi lọc **nhóm** bằng HAVING (WHERE không dùng được vì điều kiện trên hàm tổng hợp).

**6. Lược đồ kết quả.** 3 cột: `DatasetCode`, `Ticker`, `ObservedSessions` — 15 dòng.

**7. Kết quả thực tế.**

| DatasetCode | Ticker | ObservedSessions |
|---|---|---|
| SYNTHETIC_DEMO_V1 | DEMO01 | 35 |
| SYNTHETIC_DEMO_V1 | DEMO02 | 35 |
| SYNTHETIC_DEMO_V1 | DEMO03 | 35 |
| SYNTHETIC_DEMO_V1 | DEMO04 | 35 |
| SYNTHETIC_DEMO_V1 | DEMO05 | 35 |
| SYNTHETIC_DEMO_V1 | DEMO06 | 35 |
| SYNTHETIC_DEMO_V1 | DEMO07 | 35 |
| SYNTHETIC_DEMO_V1 | DEMO08 | 35 |
| SYNTHETIC_DEMO_V2_ALT | DEMO01 | 35 |
| SYNTHETIC_DEMO_V2_ALT | DEMO02 | 34 |
| SYNTHETIC_DEMO_V2_ALT | DEMO03 | 35 |
| SYNTHETIC_DEMO_V2_ALT | DEMO04 | 34 |
| … còn 3 dòng nữa (đầy đủ ở `v2/evidence/final/query_outputs.json`) | | |

**8. Diễn giải.** 15 dòng: toàn bộ 8 mã của dataset 1 (35 phiên) và 7 mã của dataset 2; ba mã DEMO02, DEMO04, DEMO06 ở dataset 2 chỉ có 34 phiên (mỗi mã thiếu 1 phiên, xem Q16) vẫn đạt ngưỡng 34; DEMO08 ở dataset 2 **không xuất hiện** vì chỉ có 12 phiên (vào chỉ số từ 03/02, thiếu thêm ngày 10/02).

**9. Cạm bẫy.** Đặt `COUNT(*) >= 34` trong WHERE là lỗi cú pháp; đổi ngưỡng thành 35 sẽ loại các mã thiếu phiên.

**10. Câu hỏi vấn đáp.** Khác nhau giữa WHERE và HAVING?

**11. Gợi ý trả lời.** WHERE lọc dòng trước khi gom nhóm; HAVING lọc nhóm sau khi tính hàm tổng hợp.

---

## Q07 — Phiên có khối lượng vượt 1,20 lần trung bình của chính mã đó (truy vấn con tương quan)

**Mức:** B — trung bình  ·  **Test:** `QRY-Q07`

**1. Câu hỏi nghiệp vụ.** Phiên nào có khối lượng vượt 1,20 lần trung bình của chính mã đó?

**2. Bảng/đối tượng.** DailyPrice, Dataset, Stock

**3. Khái niệm.** Truy vấn con tương quan, tham số

**4. T-SQL.**

```sql
DECLARE @Factor decimal(5,2)=1.20;
SELECT d.DatasetCode,s.Ticker,p.TradeDate,p.Volume,
       CONVERT(decimal(25,2),(SELECT AVG(CONVERT(decimal(25,2),q.Volume)) FROM dbo.DailyPrice q WHERE q.DatasetId=p.DatasetId AND q.StockId=p.StockId)) AS AverageVolume
FROM dbo.DailyPrice p JOIN dbo.Dataset d ON d.DatasetId=p.DatasetId JOIN dbo.Stock s ON s.StockId=p.StockId
WHERE p.Volume>@Factor*(SELECT AVG(CONVERT(decimal(25,2),q.Volume)) FROM dbo.DailyPrice q WHERE q.DatasetId=p.DatasetId AND q.StockId=p.StockId)
ORDER BY d.DatasetCode,s.Ticker,p.TradeDate;
```

**5. Giải thích JOIN / cấu trúc.** Truy vấn con tính trung bình theo `(DatasetId, StockId)` của dòng ngoài (tương quan); so với `@Factor × AVG`.

**6. Lược đồ kết quả.** 5 cột: `DatasetCode`, `Ticker`, `TradeDate`, `Volume`, `AverageVolume` — 12 dòng.

**7. Kết quả thực tế.**

| DatasetCode | Ticker | TradeDate | Volume | AverageVolume |
|---|---|---|---|---|
| SYNTHETIC_DEMO_V1 | DEMO01 | 2025-02-17 | 17400 | 14400.00 |
| SYNTHETIC_DEMO_V1 | DEMO01 | 2025-02-18 | 17600 | 14400.00 |
| SYNTHETIC_DEMO_V1 | DEMO01 | 2025-02-19 | 17800 | 14400.00 |
| SYNTHETIC_DEMO_V1 | DEMO02 | 2025-02-18 | 18600 | 15400.00 |
| SYNTHETIC_DEMO_V1 | DEMO02 | 2025-02-19 | 18800 | 15400.00 |
| SYNTHETIC_DEMO_V1 | DEMO03 | 2025-02-19 | 19800 | 16400.00 |
| SYNTHETIC_DEMO_V2_ALT | DEMO01 | 2025-02-17 | 17400 | 14400.00 |
| SYNTHETIC_DEMO_V2_ALT | DEMO01 | 2025-02-18 | 17600 | 14400.00 |
| SYNTHETIC_DEMO_V2_ALT | DEMO01 | 2025-02-19 | 17800 | 14400.00 |
| SYNTHETIC_DEMO_V2_ALT | DEMO02 | 2025-02-18 | 18600 | 15417.65 |
| SYNTHETIC_DEMO_V2_ALT | DEMO02 | 2025-02-19 | 18800 | 15417.65 |
| SYNTHETIC_DEMO_V2_ALT | DEMO03 | 2025-02-19 | 19800 | 16400.00 |

**8. Diễn giải.** 12 dòng, đều là những phiên cuối kỳ (17–19/02) — khối lượng mô phỏng cao dần về cuối; ví dụ DEMO01 ngày 17/02: 17 400 so với trung bình 14 400 (×1,208). Ở dataset 2 DEMO02 trung bình 15 417,65 do thiếu một phiên.

**9. Cạm bẫy.** Trung bình tính trên toàn bảng (không tương quan) trả về kết quả khác; so sánh với `AVG` nguyên (kiểu int) làm tròn sai.

**10. Câu hỏi vấn đáp.** Truy vấn tương quan chạy bao nhiêu lần?

**11. Gợi ý trả lời.** Về mặt logic một lần cho mỗi dòng ngoài; optimizer thường chuyển thành join + aggregate.

---

## Q08 — UNION so với UNION ALL trên tập khóa (dataset, mã) quản lý từ giá hoặc dự báo

**Mức:** B — trung bình  ·  **Test:** `QRY-Q08`

**1. Câu hỏi nghiệp vụ.** Tập (dataset, mã) cần quản lý từ giá hoặc từ dự báo — UNION khác UNION ALL thế nào?

**2. Bảng/đối tượng.** DailyPrice, Prediction, ModelRun

**3. Khái niệm.** UNION, UNION ALL, DISTINCT

**4. T-SQL.**

```sql
WITH P AS(SELECT DISTINCT DatasetId,StockId FROM dbo.DailyPrice),
     F AS(SELECT DISTINCT r.DatasetId,p.StockId FROM dbo.Prediction p JOIN dbo.ModelRun r ON r.RunId=p.RunId)
SELECT 'UNION' AS SetOperator,COUNT(*) AS KeyRows FROM (SELECT DatasetId,StockId FROM P UNION SELECT DatasetId,StockId FROM F) u
UNION ALL
SELECT 'UNION ALL',COUNT(*) FROM (SELECT DatasetId,StockId FROM P UNION ALL SELECT DatasetId,StockId FROM F) ua;
```

**5. Giải thích JOIN / cấu trúc.** Không có JOIN giữa hai nguồn; `UNION` gộp và khử trùng, `UNION ALL` giữ mọi dòng.

**6. Lược đồ kết quả.** 2 cột: `SetOperator`, `KeyRows` — 2 dòng.

**7. Kết quả thực tế.**

| SetOperator | KeyRows |
|---|---|
| UNION | 16 |
| UNION ALL | 32 |

**8. Diễn giải.** UNION = 16, UNION ALL = 32: mỗi cặp xuất hiện ở cả hai nguồn nên bị đếm 2 lần khi không khử trùng. Con số 16 mới là số đối tượng cần quản lý.

**9. Cạm bẫy.** `UNION` ngầm sắp xếp/khử trùng nên chậm hơn; dùng `UNION ALL` khi chắc chắn không trùng.

**10. Câu hỏi vấn đáp.** Khi nào dùng UNION ALL?

**11. Gợi ý trả lời.** Khi hai tập không giao nhau hoặc trùng lặp là mong muốn, vì nó không tốn bước khử trùng.

---

## Q09 — Hai run cùng dự báo những gì (INTERSECT, chọn run theo mã, không theo MIN/MAX)

**Mức:** B — trung bình  ·  **Test:** `QRY-Q09`

**1. Câu hỏi nghiệp vụ.** Hai run đã chọn dự báo chung những gì?

**2. Bảng/đối tượng.** Prediction, ModelRun

**3. Khái niệm.** INTERSECT, CTE, chọn bằng RunCode

**4. T-SQL.**

```sql
DECLARE @RunA varchar(70)='DEMO_MODEL1_H5_ALT',@RunB varchar(70)='DEMO_MODEL2_H5_ALT';
WITH A AS(SELECT p.StockId,p.OriginDate FROM dbo.Prediction p JOIN dbo.ModelRun r ON r.RunId=p.RunId WHERE r.RunCode=@RunA),
     B AS(SELECT p.StockId,p.OriginDate FROM dbo.Prediction p JOIN dbo.ModelRun r ON r.RunId=p.RunId WHERE r.RunCode=@RunB)
SELECT (SELECT COUNT(*) FROM A) AS RunA_Rows,(SELECT COUNT(*) FROM B) AS RunB_Rows,
       (SELECT COUNT(*) FROM (SELECT StockId FROM A INTERSECT SELECT StockId FROM B) x) AS CommonStocks,
       (SELECT COUNT(*) FROM (SELECT StockId,OriginDate FROM A INTERSECT SELECT StockId,OriginDate FROM B) y) AS CommonStockOriginKeys;
```

**5. Giải thích JOIN / cấu trúc.** Mỗi CTE lọc một run theo `RunCode` (khoá thay thế, không phụ thuộc giá trị identity). INTERSECT so sánh cả hàng.

**6. Lược đồ kết quả.** 4 cột: `RunA_Rows`, `RunB_Rows`, `CommonStocks`, `CommonStockOriginKeys` — 1 dòng.

**7. Kết quả thực tế.**

| RunA_Rows | RunB_Rows | CommonStocks | CommonStockOriginKeys |
|---|---|---|---|
| 115 | 109 | 8 | 109 |

**8. Diễn giải.** Run A có 115 dòng, run B 109; có 8 mã chung và 109 cặp `(mã, ngày gốc)` chung — tức B là tập con của A (6 dự báo của A không có ở B).

**9. Cạm bẫy.** V1 dùng `MIN/MAX(RunId)` — đổi ý nghĩa khi thêm run (B-04). INTERSECT coi NULL = NULL.

**10. Câu hỏi vấn đáp.** INTERSECT khác INNER JOIN?

**11. Gợi ý trả lời.** INTERSECT so sánh toàn bộ hàng, khử trùng, và coi NULL bằng nhau; INNER JOIN so sánh theo điều kiện, có thể nhân dòng.

---

## Q10 — Dự báo đáng lẽ phải có nhưng chưa được lưu, theo universe tại ngày gốc (EXCEPT)

**Mức:** B — trung bình  ·  **Test:** `QRY-Q10`

**1. Câu hỏi nghiệp vụ.** Dự báo nào đáng lẽ phải có (theo vũ trụ tại ngày gốc) nhưng chưa được lưu?

**2. Bảng/đối tượng.** ModelRun, Dataset, ForecastOrigin, fn_IndexMembersAsOf, Prediction

**3. Khái niệm.** EXCEPT, CROSS APPLY với hàm bảng, point-in-time

**4. T-SQL.**

```sql
WITH Expected AS(
  SELECT r.RunId,m.StockId,fo.OriginDate
  FROM dbo.ModelRun r JOIN dbo.Dataset d ON d.DatasetId=r.DatasetId
  JOIN dbo.ForecastOrigin fo ON fo.RunId=r.RunId
  CROSS APPLY dbo.fn_IndexMembersAsOf(d.UniverseIndexId,fo.OriginDate) m
  WHERE d.UniverseIndexId IS NOT NULL)
SELECT r.RunCode,s.Ticker,x.OriginDate
FROM (SELECT RunId,StockId,OriginDate FROM Expected EXCEPT SELECT RunId,StockId,OriginDate FROM dbo.Prediction) x
JOIN dbo.ModelRun r ON r.RunId=x.RunId JOIN dbo.Stock s ON s.StockId=x.StockId
ORDER BY r.RunCode,x.OriginDate,s.Ticker;
```

**5. Giải thích JOIN / cấu trúc.** `Expected` = với mỗi run và mỗi ngày gốc, CROSS APPLY `fn_IndexMembersAsOf` lấy thành viên đúng ngày đó. `EXCEPT` trừ đi những gì đã lưu.

**6. Lược đồ kết quả.** 3 cột: `RunCode`, `Ticker`, `OriginDate` — 20 dòng.

**7. Kết quả thực tế.**

| RunCode | Ticker | OriginDate |
|---|---|---|
| DEMO_MODEL1_H5 | DEMO02 | 2025-02-17 |
| DEMO_MODEL1_H5 | DEMO03 | 2025-02-17 |
| DEMO_MODEL1_H5 | DEMO04 | 2025-02-17 |
| DEMO_MODEL1_H5 | DEMO05 | 2025-02-17 |
| DEMO_MODEL1_H5 | DEMO06 | 2025-02-17 |
| DEMO_MODEL1_H5 | DEMO07 | 2025-02-17 |
| DEMO_MODEL1_H5 | DEMO08 | 2025-02-17 |
| DEMO_MODEL2_H5 | DEMO02 | 2025-02-17 |
| DEMO_MODEL2_H5 | DEMO03 | 2025-02-17 |
| DEMO_MODEL2_H5 | DEMO04 | 2025-02-17 |
| DEMO_MODEL2_H5 | DEMO05 | 2025-02-17 |
| DEMO_MODEL2_H5 | DEMO06 | 2025-02-17 |
| … còn 8 dòng nữa (đầy đủ ở `v2/evidence/final/query_outputs.json`) | | |

**8. Diễn giải.** 20 dòng. 14 dòng là run 1 và run 2 tại ngày gốc 17/02 (7 mã mỗi run): **khoảng trống có sẵn trong fixture V1** (chỉ mã 1 có dự báo tại ngày đó) mà V1 Q10 không thấy (trả 0 dòng). 6 dòng còn lại là các dự báo bị bỏ chủ ý ở run 4 (DEMO05, DEMO02, DEMO07 ×2, DEMO04 ×2).

**9. Cạm bẫy.** So sánh theo `StockId` toàn cục (V1) không phát hiện thiếu hụt theo ngày.

**10. Câu hỏi vấn đáp.** Vì sao dùng EXCEPT mà không NOT IN?

**11. Gợi ý trả lời.** EXCEPT so khớp theo hàng nhiều cột, an toàn với NULL; NOT IN trả sai khi cột con chứa NULL (Q18).

---

## Q11 — Khớp mẫu với LIKE, ký tự đại diện và ESCAPE

**Mức:** A — cơ bản  ·  **Test:** `QRY-Q11`

**1. Câu hỏi nghiệp vụ.** LIKE hoạt động ra sao với `[ ]`, `_`, `%` và ESCAPE?

**2. Bảng/đối tượng.** Stock

**3. Khái niệm.** LIKE, ký tự đại diện, ESCAPE

**4. T-SQL.**

```sql
SELECT v.Pattern,COUNT(s.StockId) AS Matches
FROM (VALUES('DEMO0[1-3]'),('DEMO0_'),('DEMO0\_'),('%A%')) v(Pattern)
LEFT JOIN dbo.Stock s ON s.Ticker LIKE v.Pattern ESCAPE '\'
GROUP BY v.Pattern
ORDER BY v.Pattern;
```

**5. Giải thích JOIN / cấu trúc.** Bảng giá trị mẫu `v(Pattern)` LEFT JOIN `Stock` theo `Ticker LIKE Pattern ESCAPE '\'` để mẫu không khớp vẫn hiện số 0.

**6. Lược đồ kết quả.** 2 cột: `Pattern`, `Matches` — 4 dòng.

**7. Kết quả thực tế.**

| Pattern | Matches |
|---|---|
| %A% | 0 |
| DEMO0[1-3] | 3 |
| DEMO0\_ | 0 |
| DEMO0_ | 8 |

**8. Diễn giải.** `%A%` = 0 (không mã nào chứa chữ A vì tiền tố DEMO — kết quả 0 hợp lệ); `DEMO0[1-3]` = 3; `DEMO0\_` = 0 (dấu `_` được ESCAPE nên là ký tự thật, không mã nào có); `DEMO0_` = 8 (`_` là một ký tự bất kỳ).

**9. Cạm bẫy.** Quên ESCAPE khiến `_` khớp mọi ký tự; `[` trong mẫu LIKE của SQL Server là tập ký tự.

**10. Câu hỏi vấn đáp.** `%` và `_` khác nhau thế nào?

**11. Gợi ý trả lời.** `%` thay cho 0 hoặc nhiều ký tự, `_` đúng một ký tự.

---

## Q12 — Cửa sổ 7 ngày lịch đầu tiên của TỪNG dataset (BETWEEN)

**Mức:** B — trung bình  ·  **Test:** `QRY-Q12`

**1. Câu hỏi nghiệp vụ.** Giá của 7 ngày lịch đầu tiên trong từng dataset?

**2. Bảng/đối tượng.** DailyPrice, Dataset

**3. Khái niệm.** BETWEEN, CTE, DATEADD, mốc theo từng dataset

**4. T-SQL.**

```sql
WITH D0 AS(SELECT DatasetId,MIN(TradeDate) AS FirstDay FROM dbo.DailyPrice GROUP BY DatasetId)
SELECT d.DatasetCode,D0.FirstDay,DATEADD(day,6,D0.FirstDay) AS LastDay,
       COUNT(DISTINCT p.TradeDate) AS Sessions,COUNT_BIG(*) AS PriceRows,MIN(p.ClosePrice) AS MinClose,MAX(p.ClosePrice) AS MaxClose
FROM D0 JOIN dbo.DailyPrice p ON p.DatasetId=D0.DatasetId AND p.TradeDate BETWEEN D0.FirstDay AND DATEADD(day,6,D0.FirstDay)
JOIN dbo.Dataset d ON d.DatasetId=D0.DatasetId
GROUP BY d.DatasetCode,D0.FirstDay
ORDER BY d.DatasetCode;
```

**5. Giải thích JOIN / cấu trúc.** CTE `D0` lấy ngày đầu **của từng dataset**; join lại `DailyPrice` với điều kiện `BETWEEN FirstDay AND FirstDay+6`. V1 dùng MIN toàn cục (B-06).

**6. Lược đồ kết quả.** 7 cột: `DatasetCode`, `FirstDay`, `LastDay`, `Sessions`, `PriceRows`, `MinClose`, `MaxClose` — 2 dòng.

**7. Kết quả thực tế.**

| DatasetCode | FirstDay | LastDay | Sessions | PriceRows | MinClose | MaxClose |
|---|---|---|---|---|---|---|
| SYNTHETIC_DEMO_V1 | 2025-01-02 | 2025-01-08 | 5 | 40 | 22.053400 | 37.187200 |
| SYNTHETIC_DEMO_V2_ALT | 2025-01-02 | 2025-01-08 | 5 | 35 | 22053.400000 | 35308.900000 |

**8. Diễn giải.** Cả hai dataset có 02–08/01: 5 phiên (cuối tuần không có phiên). Dataset 1 có 40 dòng giá, dataset 2 có 35 dòng (dataset 2 thiếu DEMO08 trước khi mã vào chỉ số). Lưu ý `MinClose/MaxClose`: 22,05–37,19 so với 22 053–35 309 — **dataset 2 dùng đơn vị khác** (`Nghìn đơn vị mô phỏng (x1000)`), nên không được so sánh giá giữa hai dataset.

**9. Cạm bẫy.** `BETWEEN` bao gồm cả hai đầu; ngày cuối bằng ngày đầu + 6, không phải +7.

**10. Câu hỏi vấn đáp.** `BETWEEN` có bao gồm biên không?

**11. Gợi ý trả lời.** Có — cả hai đầu. Với kiểu `datetime` nên dùng `>= AND <` để tránh sót phần thời gian.

---

## Q13 — 3 mã tăng giá nguồn mạnh nhất TRONG TỪNG dataset (ROW_NUMBER theo phân vùng)

**Mức:** B — trung bình  ·  **Test:** `QRY-Q13`

**1. Câu hỏi nghiệp vụ.** 3 mã có lợi suất giá nguồn cao nhất trong từng dataset (đầu → cuối)?

**2. Bảng/đối tượng.** DailyPrice, Stock, Dataset, fn_CalculateReturn

**3. Khái niệm.** ROW_NUMBER() OVER (PARTITION BY …), hàm vô hướng

**4. T-SQL.**

```sql
WITH R AS(SELECT DatasetId,StockId,MIN(TradeDate) AS D0,MAX(TradeDate) AS D1 FROM dbo.DailyPrice GROUP BY DatasetId,StockId),
X AS(
  SELECT R.DatasetId,s.Ticker,R.D0,R.D1,dbo.fn_CalculateReturn(a.ClosePrice,z.ClosePrice) AS SourceCloseReturnPct,
         ROW_NUMBER() OVER(PARTITION BY R.DatasetId ORDER BY dbo.fn_CalculateReturn(a.ClosePrice,z.ClosePrice) DESC,s.Ticker) AS rn
  FROM R JOIN dbo.Stock s ON s.StockId=R.StockId
  JOIN dbo.DailyPrice a ON a.DatasetId=R.DatasetId AND a.StockId=R.StockId AND a.TradeDate=R.D0
  JOIN dbo.DailyPrice z ON z.DatasetId=R.DatasetId AND z.StockId=R.StockId AND z.TradeDate=R.D1)
SELECT d.DatasetCode,X.rn AS RankInDataset,X.Ticker,X.D0 AS FromDate,X.D1 AS ToDate,X.SourceCloseReturnPct
FROM X JOIN dbo.Dataset d ON d.DatasetId=X.DatasetId
WHERE X.rn<=3
ORDER BY d.DatasetCode,X.rn;
```

**5. Giải thích JOIN / cấu trúc.** Hai lần nối `DailyPrice` (giá đầu `a`, giá cuối `z`) theo khoá chính; xếp hạng **trong từng dataset** bằng `PARTITION BY DatasetId`.

**6. Lược đồ kết quả.** 6 cột: `DatasetCode`, `RankInDataset`, `Ticker`, `FromDate`, `ToDate`, `SourceCloseReturnPct` — 6 dòng.

**7. Kết quả thực tế.**

| DatasetCode | RankInDataset | Ticker | FromDate | ToDate | SourceCloseReturnPct |
|---|---|---|---|---|---|
| SYNTHETIC_DEMO_V1 | 1 | DEMO05 | 2025-01-02 | 2025-02-19 | 15.69396831 |
| SYNTHETIC_DEMO_V1 | 2 | DEMO06 | 2025-01-02 | 2025-02-19 | 14.33899579 |
| SYNTHETIC_DEMO_V1 | 3 | DEMO01 | 2025-01-02 | 2025-02-19 | 11.81670419 |
| SYNTHETIC_DEMO_V2_ALT | 1 | DEMO05 | 2025-01-02 | 2025-02-19 | 15.69396831 |
| SYNTHETIC_DEMO_V2_ALT | 2 | DEMO06 | 2025-01-02 | 2025-02-19 | 14.33899579 |
| SYNTHETIC_DEMO_V2_ALT | 3 | DEMO01 | 2025-01-02 | 2025-02-19 | 11.81670419 |

**8. Diễn giải.** Cả hai dataset đều cho DEMO05 (+15,69%), DEMO06 (+14,34%), DEMO01 (+11,82%) — lợi suất tính trên *giá đóng cửa nguồn không điều chỉnh*, chỉ minh hoạ SQL, không phải khuyến nghị.

**9. Cạm bẫy.** `TOP(5)` toàn cục (V1) mất cột dataset và lẫn xếp hạng; hoà điểm cần tiêu chí phụ (`Ticker`) để kết quả xác định.

**10. Câu hỏi vấn đáp.** Vì sao thêm `s.Ticker` vào ORDER BY của hàm cửa sổ?

**11. Gợi ý trả lời.** Để phá hoà, giúp kết quả xác định và tái lập được.

---

## Q14 — Hàm vô hướng: hướng lợi suất, NULL và tỷ lệ cực đoan

**Mức:** A — cơ bản  ·  **Test:** `QRY-Q14`

**1. Câu hỏi nghiệp vụ.** Hàm vô hướng xử lý hướng, NULL và giá trị cực đoan thế nào?

**2. Bảng/đối tượng.** — (hàm)

**3. Khái niệm.** Scalar UDF, NULL, độ chính xác decimal

**4. T-SQL.**

```sql
SELECT dbo.fn_CheckPredictionDirection(1.0,2.0) AS PositiveMatch,
       dbo.fn_CheckPredictionDirection(0,0)     AS FlatMatch,
       dbo.fn_CheckPredictionDirection(0,1)     AS FlatMismatch,
       dbo.fn_CheckPredictionDirection(NULL,1)  AS NullStaysNull,
       dbo.fn_CalculateReturn(0.000001,9999999999999.999999) AS ExtremeRatioPct,
       dbo.fn_CalculateReturn(0,10)             AS ZeroStartIsNull;
```

**5. Giải thích JOIN / cấu trúc.** Không có JOIN; gọi trực tiếp hàm.

**6. Lược đồ kết quả.** 6 cột: `PositiveMatch`, `FlatMatch`, `FlatMismatch`, `NullStaysNull`, `ExtremeRatioPct`, `ZeroStartIsNull` — 1 dòng.

**7. Kết quả thực tế.**

| PositiveMatch | FlatMatch | FlatMismatch | NullStaysNull | ExtremeRatioPct | ZeroStartIsNull |
|---|---|---|---|---|---|
| True | True | False | NULL | 999999999999999999800.00000000 | NULL |

**8. Diễn giải.** `PositiveMatch`=1, `FlatMatch`=1, `FlatMismatch`=0; `NullStaysNull` = NULL (NULL vào, NULL ra); `ExtremeRatioPct` = 999 999 999 999 999 999 800 — V1 báo tràn số 8115 với đầu vào này; `ZeroStartIsNull` = NULL (giá đầu 0 không có lợi suất, không phải 0%).

**9. Cạm bẫy.** Trả 0 cho giá thiếu sẽ biến 'không biết' thành 'không đổi'.

**10. Câu hỏi vấn đáp.** Vì sao kiểu trả về là `decimal(38,8)`?

**11. Gợi ý trả lời.** Để chứa đúng mọi tỉ số giá trong miền `decimal(19,6)`; `decimal(19,8)` của V1 tràn (B-09).

---

## Q15 — Bảng điểm mô hình từ view (không dùng đồng hồ hệ thống, có kế toán loại trừ)

**Mức:** B — trung bình  ·  **Test:** `QRY-Q15`

**1. Câu hỏi nghiệp vụ.** Bảng điểm từng run, có kế toán loại trừ?

**2. Bảng/đối tượng.** vw_ModelPerformance (fn_ModelPerformance), ForecastModel

**3. Khái niệm.** View, JOIN, kế toán loại trừ

**4. T-SQL.**

```sql
SELECT p.RunCode,m.ModelCode,p.DatasetId,p.EvaluationAsOf,p.StoredRows,p.EvaluatedRows,p.ExcludedRows,
       p.ImmatureRows,p.BeyondObservedRows,p.MissingOriginPriceRows,p.MissingTargetPriceRows,
       p.EvaluationCoverage,p.Accuracy,p.BrierScore,p.NaturalLogLoss
FROM dbo.vw_ModelPerformance p JOIN dbo.ForecastModel m ON m.ModelId=p.ModelId
ORDER BY p.RunId;
```

**5. Giải thích JOIN / cấu trúc.** View đã tổng hợp từ `fn_PredictionEvaluation` ở `ObservedThrough` (không đọc đồng hồ); nối `ForecastModel` lấy mã mô hình.

**6. Lược đồ kết quả.** 15 cột: `RunCode`, `ModelCode`, `DatasetId`, `EvaluationAsOf`, `StoredRows`, `EvaluatedRows`, `ExcludedRows`, `ImmatureRows`, `BeyondObservedRows`, `MissingOriginPriceRows`, `MissingTargetPriceRows`, `EvaluationCoverage`, `Accuracy`, `BrierScore`, `NaturalLogLoss` — 4 dòng.

**7. Kết quả thực tế.**

| RunCode | ModelCode | DatasetId | EvaluationAsOf | StoredRows | EvaluatedRows | ExcludedRows | ImmatureRows | BeyondObservedRows | MissingOriginPriceRows | MissingTargetPriceRows | EvaluationCoverage | Accuracy | BrierScore | NaturalLogLoss |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| DEMO_MODEL1_H5 | demo_baseline | 1 | 2025-02-19 | 129 | 128 | 1 | 0 | 1 | 0 | 0 | 0.992248 | 0.5468750000 | 0.25 | 0.6931471805599462 |
| DEMO_MODEL2_H5 | demo_model_b | 1 | 2025-02-19 | 129 | 128 | 1 | 0 | 1 | 0 | 0 | 0.992248 | 0.2187500000 | 0.41143295204780567 | 1.0505250597255709 |
| DEMO_MODEL1_H5_ALT | demo_baseline | 2 | 2025-02-19 | 115 | 106 | 9 | 0 | 7 | 1 | 1 | 0.921739 | 0.5283018867 | 0.2963533837144221 | 1.0763007433060308 |
| DEMO_MODEL2_H5_ALT | demo_model_b | 2 | 2025-02-19 | 109 | 100 | 9 | 0 | 7 | 1 | 1 | 0.917431 | 0.4800000000 | 0.2969821208160267 | 0.8248644813683906 |

**8. Diễn giải.** View này đánh giá với AsOf là ngày xa (9999-12-31) — không có “hôm nay” — nên việc loại dự báo chưa quan sát được do trạng thái `BEYOND_OBSERVED`; cột `EvaluationAsOf` hiển thị `ObservedThrough` của dataset (ngày cắt hiệu lực). Run 1: 129 lưu, 128 chấm được (coverage 0,992), 1 bị loại vì ngày đích vượt `ObservedThrough` (cùng dòng đó ở Q29, với AsOf ≤ 19/02, mang trạng thái `IMMATURE` vì trạng thái này được ưu tiên trước); accuracy 0,5469, Brier 0,25, log-loss 0,6931 (= ln 2, tức xác suất 0,5 cho mọi dòng). Run 3: 115 lưu, 106 chấm được, 7 bị loại vì vượt phạm vi quan sát, 1 thiếu giá gốc, 1 thiếu giá đích.

**9. Cạm bẫy.** Báo điểm mà không nêu coverage làm người đọc tưởng đã chấm hết.

**10. Câu hỏi vấn đáp.** `ExcludedRows` để làm gì?

**11. Gợi ý trả lời.** Cho thấy bao nhiêu dự báo bị loại và vì sao, thay vì im lặng bỏ qua (lỗi INNER JOIN của V1).

---

## Q16 — Phiên thiếu giá so với universe tại thời điểm (LEFT JOIN trên lịch x membership)

**Mức:** B — trung bình  ·  **Test:** `QRY-Q16`

**1. Câu hỏi nghiệp vụ.** Mã nào, phiên nào thiếu giá dù đáng lẽ phải có (theo vũ trụ tại thời điểm)?

**2. Bảng/đối tượng.** Dataset, TradingDay, IndexMembership, Stock, DailyPrice

**3. Khái niệm.** LEFT JOIN + WHERE IS NULL trên lưới lịch × thành viên

**4. T-SQL.**

```sql
SELECT d.DatasetCode,s.Ticker,t.TradeDate AS MissingSession
FROM dbo.Dataset d
JOIN dbo.TradingDay t ON t.DatasetId=d.DatasetId AND t.TradeDate<=d.ObservedThrough
JOIN dbo.IndexMembership m ON m.IndexId=d.UniverseIndexId AND t.TradeDate BETWEEN m.ValidFrom AND m.ValidTo
JOIN dbo.Stock s ON s.StockId=m.StockId
LEFT JOIN dbo.DailyPrice p ON p.DatasetId=d.DatasetId AND p.StockId=m.StockId AND p.TradeDate=t.TradeDate
WHERE p.StockId IS NULL
ORDER BY d.DatasetCode,s.Ticker,t.TradeDate;
```

**5. Giải thích JOIN / cấu trúc.** Lưới = lịch phiên × thành viên **tại ngày đó** (BETWEEN ValidFrom/ValidTo); LEFT JOIN giá; dòng không khớp = thiếu.

**6. Lược đồ kết quả.** 3 cột: `DatasetCode`, `Ticker`, `MissingSession` — 4 dòng.

**7. Kết quả thực tế.**

| DatasetCode | Ticker | MissingSession |
|---|---|---|
| SYNTHETIC_DEMO_V2_ALT | DEMO02 | 2025-01-22 |
| SYNTHETIC_DEMO_V2_ALT | DEMO04 | 2025-02-05 |
| SYNTHETIC_DEMO_V2_ALT | DEMO06 | 2025-02-12 |
| SYNTHETIC_DEMO_V2_ALT | DEMO08 | 2025-02-10 |

**8. Diễn giải.** 4 dòng, cả 4 ở dataset 2: DEMO02 (22/01), DEMO04 (05/02), DEMO06 (12/02), DEMO08 (10/02) — đều là các lỗ hổng được cài chủ ý. Dataset 1 đầy đủ nên không có dòng. DEMO08 trước 03/02 không bị báo vì chưa là thành viên.

**9. Cạm bẫy.** Dùng danh sách thành viên cuối kỳ cho mọi ngày sẽ báo thiếu giả (xem Q27).

**10. Câu hỏi vấn đáp.** Vì sao điều kiện thành viên nằm trong JOIN?

**11. Gợi ý trả lời.** Vì tư cách thành viên phụ thuộc ngày; đặt ngoài sẽ làm lưới sai.

---

## Q17 — INSERT / UPDATE / DELETE với OUTPUT trong giao dịch rồi ROLLBACK

**Mức:** B — trung bình  ·  **Test:** `QRY-Q17`

**1. Câu hỏi nghiệp vụ.** INSERT/UPDATE/DELETE với OUTPUT trong giao dịch có thể hoàn tác?

**2. Bảng/đối tượng.** ImportBatch, DailyPrice, Prediction

**3. Khái niệm.** OUTPUT … INTO, DML, BEGIN TRAN / ROLLBACK

**4. T-SQL.**

```sql
-- OUTPUT ... INTO is required here: tables that have triggers do not allow a bare OUTPUT clause (error 334).
IF @@TRANCOUNT <> 0 THROW 53017,N'Run Q17 outside an existing transaction.',1;
BEGIN TRY
DECLARE @L1 TABLE(BatchId int,Status varchar(6),SourceKind varchar(24));
DECLARE @L2 TABLE(StockId int,TradeDate date,InsertedClose decimal(19,6));
DECLARE @L3 TABLE(OldClose decimal(19,6),NewClose decimal(19,6));
DECLARE @L4 TABLE(StockId int,TradeDate date,DeletedClose decimal(19,6));
DECLARE @B int;
BEGIN TRANSACTION;
  DECLARE @DemoDate date=(
    SELECT MIN(t.TradeDate) FROM dbo.TradingDay t WHERE t.DatasetId=3
      AND NOT EXISTS(SELECT 1 FROM dbo.DailyPrice p WITH(UPDLOCK,HOLDLOCK)
                     WHERE p.DatasetId=3 AND p.StockId=1 AND p.TradeDate=t.TradeDate));
  IF @DemoDate IS NULL THROW 53017,N'No free sandbox session.',1;
  INSERT dbo.ImportBatch(DatasetId,SourceKind,SourceLabel)
    OUTPUT inserted.BatchId,inserted.Status,inserted.SourceKind INTO @L1
    VALUES(3,'MANUAL_ENTRY',N'Demo DML trong giao dich');
  SET @B=(SELECT BatchId FROM @L1);
  INSERT dbo.DailyPrice(DatasetId,StockId,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume,BatchId)
    OUTPUT inserted.StockId,inserted.TradeDate,inserted.ClosePrice INTO @L2
    VALUES(3,1,@DemoDate,10,11,9,10,100,@B);
  UPDATE dbo.DailyPrice SET ClosePrice=10.5
    OUTPUT deleted.ClosePrice,inserted.ClosePrice INTO @L3
    WHERE DatasetId=3 AND StockId=1 AND TradeDate=@DemoDate;
  DELETE dbo.DailyPrice OUTPUT deleted.StockId,deleted.TradeDate,deleted.ClosePrice INTO @L4
    WHERE DatasetId=3 AND StockId=1 AND TradeDate=@DemoDate;
  SELECT 1 AS Step,'INSERT ImportBatch' AS Statement,CONCAT('BatchId=',BatchId,' Status=',Status) AS OutputClause FROM @L1
  UNION ALL SELECT 2,'INSERT DailyPrice',CONCAT('Stock=',StockId,' Date=',TradeDate,' Close=',InsertedClose) FROM @L2
  UNION ALL SELECT 3,'UPDATE DailyPrice',CONCAT('Close ',OldClose,' -> ',NewClose) FROM @L3
  UNION ALL SELECT 4,'DELETE DailyPrice',CONCAT('Stock=',StockId,' Date=',TradeDate,' Close=',DeletedClose) FROM @L4
  ORDER BY Step;
  DECLARE @Before int=(SELECT COUNT(*) FROM dbo.Prediction WHERE RunId=1);
  DELETE dbo.Prediction WHERE RunId=1;            -- a large, destructive DELETE ... that the transaction can still take back
  DECLARE @During int=(SELECT COUNT(*) FROM dbo.Prediction WHERE RunId=1);
ROLLBACK TRANSACTION;
SELECT @Before AS Run1ForecastsBefore,@During AS Run1ForecastsInsideTransactionAfterDelete,
       (SELECT COUNT(*) FROM dbo.Prediction WHERE RunId=1) AS Run1ForecastsAfterRollback,
       (SELECT COUNT(*) FROM dbo.ImportBatch WHERE DatasetId=3) AS SandboxBatchesAfterRollback,
       (SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3) AS SandboxPricesAfterRollback;
END TRY
BEGIN CATCH
  IF XACT_STATE()<>0 ROLLBACK;
  THROW;
END CATCH;
```

**5. Giải thích JOIN / cấu trúc.** Không JOIN; mỗi lệnh DML dùng `OUTPUT … INTO @bảng` (bảng có trigger không cho `OUTPUT` trần — lỗi 334).

**6. Lược đồ kết quả.** 5 cột: `Run1ForecastsBefore`, `Run1ForecastsInsideTransactionAfterDelete`, `Run1ForecastsAfterRollback`, `SandboxBatchesAfterRollback`, `SandboxPricesAfterRollback` — 1 dòng.

**7. Kết quả thực tế.**

Kết quả lịch sử trước khi sửa Q17, sandbox trống. Sau demo 03, Q17 chọn phiên trống và giữ nguyên dữ liệu đã nhập.
*Tập kết quả 1:*

| Step | Statement | OutputClause |
|---|---|---|
| 1 | INSERT ImportBatch | BatchId=3 Status=OPEN |
| 2 | INSERT DailyPrice | Stock=1 Date=2025-01-02 Close=10.000000 |
| 3 | UPDATE DailyPrice | Close 10.000000 -> 10.500000 |
| 4 | DELETE DailyPrice | Stock=1 Date=2025-01-02 Close=10.500000 |

*Tập kết quả 2:*

| Run1ForecastsBefore | Run1ForecastsInsideTransactionAfterDelete | Run1ForecastsAfterRollback | SandboxBatchesAfterRollback | SandboxPricesAfterRollback |
|---|---|---|---|---|
| 129 | 0 | 129 | 0 | 0 |

**8. Diễn giải.** Bước 1–4 cho thấy giá trị chèn, giá cũ → mới (10 → 10,5) và dòng bị xoá. Sau đó xoá hết 129 dự báo của run 1 ngay trong giao dịch (còn 0), rồi `ROLLBACK`: dự báo trở lại 129, lô và giá của sandbox trở lại số lượng ban đầu (0 trên bản mới, có thể khác 0 sau demo 03).

**9. Cạm bẫy.** BatchId là identity nên khác nhau giữa các lần chạy (kiểm thử khớp theo mẫu); identity đã cấp không được hoàn tác.

**10. Câu hỏi vấn đáp.** `ROLLBACK` có hoàn tác giá trị identity không?

**11. Gợi ý trả lời.** Không; số đã cấp bị bỏ qua, nên có thể có lỗ hổng trong dãy số.

---

## Q18 — NOT IN so với NOT EXISTS khi cột con chứa NULL

**Mức:** B — trung bình  ·  **Test:** `QRY-Q18`

**1. Câu hỏi nghiệp vụ.** NOT IN và NOT EXISTS khác nhau thế nào khi có NULL?

**2. Bảng/đối tượng.** Industry (và bảng biến)

**3. Khái niệm.** NOT IN, NOT EXISTS, logic ba giá trị

**4. T-SQL.**

```sql
DECLARE @Seen TABLE(IndustryId int NULL);
INSERT @Seen VALUES(1),(NULL);
SELECT 'NOT IN' AS Method,COUNT(*) AS UnusedIndustriesReported
FROM dbo.Industry i WHERE i.IndustryId NOT IN(SELECT IndustryId FROM @Seen)
UNION ALL
SELECT 'NOT EXISTS',COUNT(*)
FROM dbo.Industry i WHERE NOT EXISTS(SELECT 1 FROM @Seen s WHERE s.IndustryId=i.IndustryId);
```

**5. Giải thích JOIN / cấu trúc.** Cùng một câu hỏi 'ngành chưa dùng' bằng hai cách; tập con có một giá trị NULL.

**6. Lược đồ kết quả.** 2 cột: `Method`, `UnusedIndustriesReported` — 2 dòng.

**7. Kết quả thực tế.**

| Method | UnusedIndustriesReported |
|---|---|
| NOT IN | 0 |
| NOT EXISTS | 1 |

**8. Diễn giải.** NOT IN báo **0**, NOT EXISTS báo **1**. `x NOT IN (1, NULL)` cho UNKNOWN với mọi `x ≠ 1`, nên không dòng nào qua WHERE. NOT EXISTS chỉ so khớp bằng, NULL không khớp ai, nên cho đáp án đúng.

**9. Cạm bẫy.** Đây là bẫy NULL kinh điển; luôn ưu tiên NOT EXISTS hoặc `WHERE col IS NOT NULL` trong truy vấn con.

**10. Câu hỏi vấn đáp.** Vì sao NOT IN trả 0 dòng?

**11. Gợi ý trả lời.** Vì `NOT (x = 1 OR x = NULL)` = UNKNOWN; WHERE chỉ giữ TRUE.

---

## Q19 — Bán nối (semi-join) bằng EXISTS so với JOIN làm nhân đôi dòng

**Mức:** B — trung bình  ·  **Test:** `QRY-Q19`

**1. Câu hỏi nghiệp vụ.** EXISTS (bán nối) khác JOIN thường thế nào?

**2. Bảng/đối tượng.** Stock, Prediction, ModelRun

**3. Khái niệm.** EXISTS, semi-join, nhân dòng

**4. T-SQL.**

```sql
DECLARE @RunCode varchar(70)='DEMO_MODEL1_H5';
SELECT (SELECT COUNT(*) FROM dbo.Stock s WHERE EXISTS(SELECT 1 FROM dbo.Prediction p JOIN dbo.ModelRun r ON r.RunId=p.RunId WHERE r.RunCode=@RunCode AND p.StockId=s.StockId)) AS StocksWithForecast_EXISTS,
       (SELECT COUNT(*) FROM dbo.Stock s JOIN dbo.Prediction p ON p.StockId=s.StockId JOIN dbo.ModelRun r ON r.RunId=p.RunId WHERE r.RunCode=@RunCode) AS RowsFromPlainJoin,
       (SELECT COUNT(DISTINCT s.StockId) FROM dbo.Stock s JOIN dbo.Prediction p ON p.StockId=s.StockId JOIN dbo.ModelRun r ON r.RunId=p.RunId WHERE r.RunCode=@RunCode) AS DistinctStocksFromJoin;
```

**5. Giải thích JOIN / cấu trúc.** JOIN thường trả một dòng cho mỗi dự báo (nhiều dòng mỗi mã); EXISTS chỉ hỏi 'có hay không' nên mỗi mã tối đa một dòng.

**6. Lược đồ kết quả.** 3 cột: `StocksWithForecast_EXISTS`, `RowsFromPlainJoin`, `DistinctStocksFromJoin` — 1 dòng.

**7. Kết quả thực tế.**

| StocksWithForecast_EXISTS | RowsFromPlainJoin | DistinctStocksFromJoin |
|---|---|---|
| 8 | 129 | 8 |

**8. Diễn giải.** EXISTS: 8 mã; JOIN thường: 129 dòng; `COUNT(DISTINCT)`: 8 — hai cách cho cùng 8 nhưng JOIN phải khử trùng thủ công.

**9. Cạm bẫy.** Quên DISTINCT sau JOIN làm tăng số đếm.

**10. Câu hỏi vấn đáp.** EXISTS có nhanh hơn không?

**11. Gợi ý trả lời.** Thường tương đương nhờ optimizer (semi-join), nhưng ý nghĩa rõ hơn và không nhân dòng.

---

## Q20 — Kế toán trạng thái đánh giá theo run tại một AsOfDate (tổng hợp có điều kiện)

**Mức:** B — trung bình  ·  **Test:** `QRY-Q20`

**1. Câu hỏi nghiệp vụ.** Trạng thái đánh giá của từng run tại một AsOfDate cố định (31/01/2025)?

**2. Bảng/đối tượng.** fn_PredictionEvaluation, ModelRun

**3. Khái niệm.** Tổng hợp có điều kiện (CASE), tham số ngày

**4. T-SQL.**

```sql
DECLARE @AsOf date='20250131';
SELECT r.RunCode,COUNT(*) AS Stored,
       SUM(CASE WHEN e.EvalStatus='ELIGIBLE' THEN 1 ELSE 0 END) AS Eligible,
       SUM(CASE WHEN e.EvalStatus='IMMATURE' THEN 1 ELSE 0 END) AS Immature,
       SUM(CASE WHEN e.EvalStatus='BEYOND_OBSERVED' THEN 1 ELSE 0 END) AS BeyondObserved,
       SUM(CASE WHEN e.EvalStatus='MISSING_ORIGIN_PRICE' THEN 1 ELSE 0 END) AS MissingOriginPrice,
       SUM(CASE WHEN e.EvalStatus='MISSING_TARGET_PRICE' THEN 1 ELSE 0 END) AS MissingTargetPrice
FROM dbo.fn_PredictionEvaluation(@AsOf) e JOIN dbo.ModelRun r ON r.RunId=e.RunId
GROUP BY r.RunCode
ORDER BY r.RunCode;
```

**5. Giải thích JOIN / cấu trúc.** Một lần quét hàm bảng; `SUM(CASE …)` đếm từng trạng thái thay vì nhiều truy vấn con.

**6. Lược đồ kết quả.** 7 cột: `RunCode`, `Stored`, `Eligible`, `Immature`, `BeyondObserved`, `MissingOriginPrice`, `MissingTargetPrice` — 4 dòng.

**7. Kết quả thực tế.**

| RunCode | Stored | Eligible | Immature | BeyondObserved | MissingOriginPrice | MissingTargetPrice |
|---|---|---|---|---|---|---|
| DEMO_MODEL1_H5 | 129 | 128 | 1 | 0 | 0 | 0 |
| DEMO_MODEL1_H5_ALT | 115 | 106 | 7 | 0 | 1 | 1 |
| DEMO_MODEL2_H5 | 129 | 128 | 1 | 0 | 0 | 0 |
| DEMO_MODEL2_H5_ALT | 109 | 100 | 7 | 0 | 1 | 1 |

**8. Diễn giải.** Run 1 và 2: 128 chấm được + 1 chưa trưởng thành (mục tiêu sau 31/01). Hai run ALT: 7 chưa trưởng thành, 1 thiếu giá gốc, 1 thiếu giá đích; cộng lại bằng số lưu (ví dụ run 3: 106+7+1+1 = 115).

**9. Cạm bẫy.** `SUM` trên CASE không có ELSE cho NULL — ở đây dùng ELSE 0.

**10. Câu hỏi vấn đáp.** Tổng các cột trạng thái phải bằng gì?

**11. Gợi ý trả lời.** Đúng bằng số dự báo lưu; đó là tính chất phân hoạch được kiểm thử (EVAL-07).

---

## Q21 — Xếp hạng khối lượng theo tháng: RANK, DENSE_RANK, ROW_NUMBER

**Mức:** C — nâng cao  ·  **Test:** `QRY-Q21`

**1. Câu hỏi nghiệp vụ.** Xếp hạng khối lượng theo tháng — RANK, DENSE_RANK, ROW_NUMBER khác nhau thế nào?

**2. Bảng/đối tượng.** DailyPrice, Dataset, Stock

**3. Khái niệm.** Hàm xếp hạng, PARTITION BY, CTE

**4. T-SQL.**

```sql
WITH M AS(
  SELECT p.DatasetId,DATEFROMPARTS(YEAR(p.TradeDate),MONTH(p.TradeDate),1) AS MonthStart,p.StockId,SUM(p.Volume) AS TotalVolume
  FROM dbo.DailyPrice p GROUP BY p.DatasetId,DATEFROMPARTS(YEAR(p.TradeDate),MONTH(p.TradeDate),1),p.StockId),
R AS(
  SELECT M.*,RANK() OVER(PARTITION BY DatasetId,MonthStart ORDER BY TotalVolume DESC) AS VolumeRank,
         DENSE_RANK() OVER(PARTITION BY DatasetId,MonthStart ORDER BY TotalVolume DESC) AS VolumeDenseRank,
         ROW_NUMBER() OVER(PARTITION BY DatasetId,MonthStart ORDER BY TotalVolume DESC,StockId) AS RowNo
  FROM M)
SELECT d.DatasetCode,R.MonthStart,s.Ticker,R.TotalVolume,R.VolumeRank,R.VolumeDenseRank,R.RowNo
FROM R JOIN dbo.Dataset d ON d.DatasetId=R.DatasetId JOIN dbo.Stock s ON s.StockId=R.StockId
WHERE R.RowNo<=2
ORDER BY d.DatasetCode,R.MonthStart,R.RowNo;
```

**5. Giải thích JOIN / cấu trúc.** Gom khối lượng theo (dataset, tháng, mã) rồi áp ba hàm xếp hạng trên cùng phân vùng/sắp xếp.

**6. Lược đồ kết quả.** 7 cột: `DatasetCode`, `MonthStart`, `Ticker`, `TotalVolume`, `VolumeRank`, `VolumeDenseRank`, `RowNo` — 8 dòng.

**7. Kết quả thực tế.**

| DatasetCode | MonthStart | Ticker | TotalVolume | VolumeRank | VolumeDenseRank | RowNo |
|---|---|---|---|---|---|---|
| SYNTHETIC_DEMO_V1 | 2025-01-01 | DEMO08 | 442200 | 1 | 1 | 1 |
| SYNTHETIC_DEMO_V1 | 2025-01-01 | DEMO07 | 420200 | 2 | 2 | 2 |
| SYNTHETIC_DEMO_V1 | 2025-02-01 | DEMO08 | 306800 | 1 | 1 | 1 |
| SYNTHETIC_DEMO_V1 | 2025-02-01 | DEMO07 | 293800 | 2 | 2 | 2 |
| SYNTHETIC_DEMO_V2_ALT | 2025-01-01 | DEMO07 | 420200 | 1 | 1 | 1 |
| SYNTHETIC_DEMO_V2_ALT | 2025-01-01 | DEMO06 | 398200 | 2 | 2 | 2 |
| SYNTHETIC_DEMO_V2_ALT | 2025-02-01 | DEMO07 | 293800 | 1 | 1 | 1 |
| SYNTHETIC_DEMO_V2_ALT | 2025-02-01 | DEMO08 | 283400 | 2 | 2 | 2 |

**8. Diễn giải.** 8 dòng (top 2 mỗi dataset-tháng). Ở hai hạng đầu mỗi nhóm không có hoà điểm nên RANK = DENSE_RANK = ROW_NUMBER; sự khác biệt chỉ lộ ra khi hai mã cùng tổng khối lượng (khi đó RANK nhảy cách, DENSE_RANK không). Dataset 1 tháng 1: DEMO08 (442 200) trước DEMO07 (420 200).

**9. Cạm bẫy.** ROW_NUMBER luôn cho số khác nhau, kể cả khi hoà — cần tiêu chí phụ để xác định.

**10. Câu hỏi vấn đáp.** RANK khác DENSE_RANK khi nào?

**11. Gợi ý trả lời.** Khi có hoà: RANK bỏ số (1,1,3), DENSE_RANK liên tục (1,1,2).

---

## Q22 — Biến động một phiên lớn nhất bằng LAG (phiên đầu là NULL, không phải 0)

**Mức:** C — nâng cao  ·  **Test:** `QRY-Q22`

**1. Câu hỏi nghiệp vụ.** Biến động một phiên lớn nhất bằng LAG?

**2. Bảng/đối tượng.** DailyPrice, Dataset, Stock, fn_CalculateReturn

**3. Khái niệm.** LAG, cửa sổ theo (dataset, mã)

**4. T-SQL.**

```sql
WITH L AS(
  SELECT p.DatasetId,p.StockId,p.TradeDate,p.ClosePrice,
         LAG(p.ClosePrice) OVER(PARTITION BY p.DatasetId,p.StockId ORDER BY p.TradeDate) AS PrevClose,
         LAG(p.TradeDate)  OVER(PARTITION BY p.DatasetId,p.StockId ORDER BY p.TradeDate) AS PrevDate
  FROM dbo.DailyPrice p),
X AS(SELECT L.*,dbo.fn_CalculateReturn(PrevClose,ClosePrice) AS ReturnPct FROM L)
SELECT TOP(6) d.DatasetCode,s.Ticker,X.PrevDate,X.TradeDate,DATEDIFF(day,X.PrevDate,X.TradeDate) AS CalendarDaysBetween,X.ReturnPct
FROM X JOIN dbo.Dataset d ON d.DatasetId=X.DatasetId JOIN dbo.Stock s ON s.StockId=X.StockId
WHERE X.ReturnPct IS NOT NULL
ORDER BY ABS(X.ReturnPct) DESC,d.DatasetCode,s.Ticker,X.TradeDate;
```

**5. Giải thích JOIN / cấu trúc.** LAG lấy giá và ngày của phiên liền trước trong cùng (dataset, mã); phiên đầu có `PrevClose = NULL` → lợi suất NULL, bị lọc ra (không phải 0).

**6. Lược đồ kết quả.** 6 cột: `DatasetCode`, `Ticker`, `PrevDate`, `TradeDate`, `CalendarDaysBetween`, `ReturnPct` — 6 dòng.

**7. Kết quả thực tế.**

| DatasetCode | Ticker | PrevDate | TradeDate | CalendarDaysBetween | ReturnPct |
|---|---|---|---|---|---|
| SYNTHETIC_DEMO_V2_ALT | DEMO04 | 2025-02-04 | 2025-02-06 | 2 | 4.82441938 |
| SYNTHETIC_DEMO_V1 | DEMO01 | 2025-01-14 | 2025-01-15 | 1 | 3.55284828 |
| SYNTHETIC_DEMO_V2_ALT | DEMO01 | 2025-01-14 | 2025-01-15 | 1 | 3.55284828 |
| SYNTHETIC_DEMO_V1 | DEMO01 | 2025-01-29 | 2025-01-30 | 1 | 3.37242092 |
| SYNTHETIC_DEMO_V2_ALT | DEMO01 | 2025-01-29 | 2025-01-30 | 1 | 3.37242092 |
| SYNTHETIC_DEMO_V1 | DEMO01 | 2025-02-12 | 2025-02-13 | 1 | 3.28538514 |

**8. Diễn giải.** Biến động lớn nhất là DEMO04 (dataset 2) +4,82% từ 04/02 sang 06/02 — **hai ngày lịch** vì phiên 05/02 thiếu giá (xem Q16): 'một phiên' trong dữ liệu không phải 'một phiên giao dịch' khi có lỗ hổng. Cột `CalendarDaysBetween` làm lộ điều đó.

**9. Cạm bẫy.** LAG theo dòng, không theo lịch giao dịch: lỗ hổng làm kéo dài khoảng cách.

**10. Câu hỏi vấn đáp.** LAG trả gì ở dòng đầu?

**11. Gợi ý trả lời.** NULL (hoặc giá trị mặc định nếu chỉ định); ta giữ NULL để không bịa lợi suất.

---

## Q23 — So sánh cặp hai mô hình CHỈ trên tập quan sát chung (common support)

**Mức:** C — nâng cao  ·  **Test:** `QRY-Q23`

**1. Câu hỏi nghiệp vụ.** So sánh công bằng hai mô hình chỉ trên các quan sát cả hai cùng chấm được?

**2. Bảng/đối tượng.** fn_EligiblePredictions, ModelRun

**3. Khái niệm.** Common support: GROUP BY … HAVING COUNT(*)=2, nối lại

**4. T-SQL.**

```sql
DECLARE @RunA varchar(70)='DEMO_MODEL1_H5_ALT',@RunB varchar(70)='DEMO_MODEL2_H5_ALT',@AsOf date='20250219';
WITH E AS(
  SELECT r.RunCode,e.StockId,e.OriginDate,e.TargetDate,e.BrierContribution AS Brier,e.LogLossContribution AS LogLoss,
         CASE WHEN e.PredictedLabel=e.ActualLabel THEN 1.0 ELSE 0.0 END AS Hit
  FROM dbo.fn_EligiblePredictions(@AsOf) e JOIN dbo.ModelRun r ON r.RunId=e.RunId
  WHERE r.RunCode IN(@RunA,@RunB)),
C AS(SELECT StockId,OriginDate,TargetDate FROM E GROUP BY StockId,OriginDate,TargetDate HAVING COUNT(*)=2)
SELECT E.RunCode,(SELECT COUNT(*) FROM E E2 WHERE E2.RunCode=E.RunCode) AS EvaluableOwn,COUNT(*) AS CommonObservations,
       AVG(E.Hit) AS Accuracy,AVG(E.Brier) AS BrierScore,AVG(E.LogLoss) AS NaturalLogLoss
FROM E JOIN C ON C.StockId=E.StockId AND C.OriginDate=E.OriginDate AND C.TargetDate=E.TargetDate
GROUP BY E.RunCode
ORDER BY E.RunCode;
```

**5. Giải thích JOIN / cấu trúc.** `C` = các khoá `(mã, gốc, đích)` xuất hiện đúng 2 lần (cả hai run đều ELIGIBLE); nối lại `E` để chỉ tính điểm trên tập chung.

**6. Lược đồ kết quả.** 6 cột: `RunCode`, `EvaluableOwn`, `CommonObservations`, `Accuracy`, `BrierScore`, `NaturalLogLoss` — 2 dòng.

**7. Kết quả thực tế.**

| RunCode | EvaluableOwn | CommonObservations | Accuracy | BrierScore | NaturalLogLoss |
|---|---|---|---|---|---|
| DEMO_MODEL1_H5_ALT | 106 | 100 | 0.530000 | 0.2970805325234579 | 1.09411460622131 |
| DEMO_MODEL2_H5_ALT | 100 | 100 | 0.480000 | 0.2969821208160267 | 0.8248644813683906 |

**8. Diễn giải.** Run 3 chấm được 106 nhưng run 4 chỉ 100; tập chung = 100. Trên tập chung: accuracy 0,53 so với 0,48; Brier 0,29708 so với 0,29698; log-loss 1,0941 so với 0,8249. Chênh Brier ≈ 0,0001 là rất nhỏ — dữ liệu mô phỏng, không có kiểm định, không kết luận mô hình nào tốt hơn.

**9. Cạm bẫy.** So sánh trên tập riêng (106 vs 100) ngầm cho run có nhiều quan sát hơn một tập khác.

**10. Câu hỏi vấn đáp.** Vì sao phải dùng tập chung?

**11. Gợi ý trả lời.** Để hai mô hình bị đánh giá trên đúng cùng các tình huống; nếu không chênh lệch có thể chỉ do tập mẫu khác nhau.

---

## Q24 — Universe tại thời điểm so với danh sách cuối kỳ áp ngược (survivorship / look-ahead)

**Mức:** C — nâng cao  ·  **Test:** `QRY-Q24`

**1. Câu hỏi nghiệp vụ.** Universe tại thời điểm khác danh sách cuối kỳ áp ngược thế nào?

**2. Bảng/đối tượng.** fn_IndexMembersAsOf, IndexMembership

**3. Khái niệm.** Point-in-time, survivorship/look-ahead, truy vấn con đếm

**4. T-SQL.**

```sql
WITH Dates AS(SELECT CONVERT(date,v.d) AS AsOfDate FROM(VALUES('20250103'),('20250120'),('20250205'),('20250219')) v(d)),
     Terminal AS(SELECT StockId FROM dbo.fn_IndexMembersAsOf(2,'20250219'))
SELECT dt.AsOfDate,
  (SELECT COUNT(*) FROM dbo.fn_IndexMembersAsOf(2,dt.AsOfDate)) AS PointInTimeMembers,
  (SELECT COUNT(*) FROM Terminal) AS TerminalRosterMembers,
  (SELECT COUNT(*) FROM Terminal t WHERE NOT EXISTS(SELECT 1 FROM dbo.fn_IndexMembersAsOf(2,dt.AsOfDate) m WHERE m.StockId=t.StockId)) AS NotYetMembers_InTerminalRoster,
  (SELECT COUNT(*) FROM dbo.fn_IndexMembersAsOf(2,dt.AsOfDate) m WHERE NOT EXISTS(SELECT 1 FROM Terminal t WHERE t.StockId=m.StockId)) AS RealMembers_MissingFromTerminalRoster
FROM Dates dt
ORDER BY dt.AsOfDate;
```

**5. Giải thích JOIN / cấu trúc.** Với mỗi ngày: số thành viên thật (hàm AsOf) so với danh sách ngày cuối áp ngược; hai cột còn lại đếm sai lệch hai chiều bằng NOT EXISTS.

**6. Lược đồ kết quả.** 5 cột: `AsOfDate`, `PointInTimeMembers`, `TerminalRosterMembers`, `NotYetMembers_InTerminalRoster`, `RealMembers_MissingFromTerminalRoster` — 4 dòng.

**7. Kết quả thực tế.**

| AsOfDate | PointInTimeMembers | TerminalRosterMembers | NotYetMembers_InTerminalRoster | RealMembers_MissingFromTerminalRoster |
|---|---|---|---|---|
| 2025-01-03 | 7 | 7 | 1 | 1 |
| 2025-01-20 | 6 | 7 | 2 | 1 |
| 2025-02-05 | 7 | 7 | 0 | 0 |
| 2025-02-19 | 7 | 7 | 0 | 0 |

**8. Diễn giải.** 03/01: thật 7, danh sách cuối 7, nhưng 1 mã (DEMO08) chưa là thành viên và 1 mã thật (DEMO07, sau này rời đi) bị bỏ sót; 20/01: 6 thật so với 7 (DEMO05 đang tạm rời và DEMO08 chưa vào ⇒ 2 mã ‘chưa là thành viên’ trong danh sách cuối; DEMO07 vẫn là thành viên nhưng vắng ở danh sách cuối ⇒ 1); 05/02 và 19/02: khớp (0/0). Cùng một con số 7 che giấu thành phần khác nhau — nên đếm không đủ, phải so từng mã.

**9. Cạm bẫy.** Dùng danh sách hiện tại cho dữ liệu quá khứ tạo thiên lệch sống sót và nhìn trước tương lai.

**10. Câu hỏi vấn đáp.** Thiên lệch sống sót là gì?

**11. Gợi ý trả lời.** Chỉ xét những mã còn tồn tại/thuộc chỉ số ở cuối kỳ, bỏ các mã đã rời — làm kết quả quá khứ đẹp giả.

---

## Q25 — Truy vết nguồn gốc của một dự báo tới lô nhập giá (provenance)

**Mức:** C — nâng cao  ·  **Test:** `QRY-Q25`

**1. Câu hỏi nghiệp vụ.** Truy vết một dự báo tới các lô nhập đã cung cấp giá gốc/đích?

**2. Bảng/đối tượng.** Prediction, ModelRun, Dataset, Stock, ForecastOrigin, DailyPrice, ImportBatch

**3. Khái niệm.** Chuỗi INNER JOIN nhiều bảng, provenance

**4. T-SQL.**

```sql
DECLARE @RunCode varchar(70)='DEMO_MODEL1_H5',@Ticker varchar(40)='DEMO01',@Origin date='20250102';
SELECT r.RunCode,ds.DatasetCode,s.Ticker,p.OriginDate,fo.TargetDate,p.ProbabilityPositive,
       a.ClosePrice AS OriginClose,ba.BatchId AS OriginBatch,ba.SourceKind AS OriginSourceKind,LEFT(ba.SourceSha256,16) AS OriginSourceSha256Prefix,
       z.ClosePrice AS TargetClose,bz.BatchId AS TargetBatch,ds.RightsStatus
FROM dbo.Prediction p
JOIN dbo.ModelRun r ON r.RunId=p.RunId
JOIN dbo.Dataset ds ON ds.DatasetId=r.DatasetId
JOIN dbo.Stock s ON s.StockId=p.StockId
JOIN dbo.ForecastOrigin fo ON fo.RunId=p.RunId AND fo.OriginDate=p.OriginDate
JOIN dbo.DailyPrice a ON a.DatasetId=r.DatasetId AND a.StockId=p.StockId AND a.TradeDate=p.OriginDate
JOIN dbo.ImportBatch ba ON ba.DatasetId=a.DatasetId AND ba.BatchId=a.BatchId
JOIN dbo.DailyPrice z ON z.DatasetId=r.DatasetId AND z.StockId=p.StockId AND z.TradeDate=fo.TargetDate
JOIN dbo.ImportBatch bz ON bz.DatasetId=z.DatasetId AND bz.BatchId=z.BatchId
WHERE r.RunCode=@RunCode AND s.Ticker=@Ticker AND p.OriginDate=@Origin;
```

**5. Giải thích JOIN / cấu trúc.** Dự báo → run → dataset/mã/ngày đích; giá gốc `a` và giá đích `z` đều nối thêm `ImportBatch` bằng khoá ghép `(DatasetId, BatchId)` (bảo đảm lô thuộc cùng dataset).

**6. Lược đồ kết quả.** 13 cột: `RunCode`, `DatasetCode`, `Ticker`, `OriginDate`, `TargetDate`, `ProbabilityPositive`, `OriginClose`, `OriginBatch`, `OriginSourceKind`, `OriginSourceSha256Prefix`, `TargetClose`, `TargetBatch`, `RightsStatus` — 1 dòng.

**7. Kết quả thực tế.**

| RunCode | DatasetCode | Ticker | OriginDate | TargetDate | ProbabilityPositive | OriginClose | OriginBatch | OriginSourceKind | OriginSourceSha256Prefix | TargetClose | TargetBatch | RightsStatus |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| DEMO_MODEL1_H5 | SYNTHETIC_DEMO_V1 | DEMO01 | 2025-01-02 | 2025-01-09 | 0.5000000000000000 | 23.009800 | 1 | SYNTHETIC_GENERATOR | cdb41360f35bfad5 | 21.541800 | 1 | SYNTHETIC_OWN |

**8. Diễn giải.** 1 dòng: dự báo 0,5 của DEMO01 ngày gốc 02/01 (đích 09/01); giá gốc 23,0098 và giá đích 21,5418 đều từ lô 1 (`SYNTHETIC_GENERATOR`, SHA-256 bắt đầu `cdb41360f35bfad5`), quyền `SYNTHETIC_OWN`. Mọi con số truy được đến nguồn.

**9. Cạm bẫy.** INNER JOIN làm biến mất dự báo không có lô — nhưng khoá NOT NULL của `BatchId` khiến tình huống đó không thể xảy ra.

**10. Câu hỏi vấn đáp.** Vì sao `BatchId` NOT NULL?

**11. Gợi ý trả lời.** Để mọi giá có nguồn gốc; dữ liệu cũ được gắn lô `LEGACY_MIGRATION` khi nâng cấp.

---

## Q26 — Đối soát sổ cái nhập liệu với dữ liệu (LEFT JOIN, số 0 có nghĩa)

**Mức:** C — nâng cao  ·  **Test:** `QRY-Q26`

**1. Câu hỏi nghiệp vụ.** Sổ cái nhập có khớp dữ liệu không?

**2. Bảng/đối tượng.** Dataset, ImportBatch, DailyPrice, ImportReject

**3. Khái niệm.** LEFT JOIN giữ dataset rỗng, COALESCE, truy vấn con đếm

**4. T-SQL.**

```sql
SELECT d.DatasetCode,
       COUNT(DISTINCT b.BatchId) AS Batches,
       (SELECT COUNT_BIG(*) FROM dbo.DailyPrice p WHERE p.DatasetId=d.DatasetId) AS PriceRows,
       (SELECT COUNT_BIG(*) FROM dbo.DailyPrice p JOIN dbo.ImportBatch ib ON ib.DatasetId=p.DatasetId AND ib.BatchId=p.BatchId WHERE p.DatasetId=d.DatasetId) AS PriceRowsWithBatch,
       COALESCE(SUM(b.RowsAccepted),0) AS LedgerRowsAccepted,
       COALESCE(SUM(b.RowsRejected),0) AS LedgerRowsRejected,
       (SELECT COUNT(*) FROM dbo.ImportReject x JOIN dbo.ImportBatch ib ON ib.BatchId=x.BatchId WHERE ib.DatasetId=d.DatasetId) AS RejectDetailRows
FROM dbo.Dataset d LEFT JOIN dbo.ImportBatch b ON b.DatasetId=d.DatasetId
GROUP BY d.DatasetId,d.DatasetCode
ORDER BY d.DatasetCode;
```

**5. Giải thích JOIN / cấu trúc.** LEFT JOIN từ `Dataset` để dataset không có lô vẫn hiện; số `0` có nghĩa 'chưa nhập gì' chứ không phải thiếu dữ liệu.

**6. Lược đồ kết quả.** 7 cột: `DatasetCode`, `Batches`, `PriceRows`, `PriceRowsWithBatch`, `LedgerRowsAccepted`, `LedgerRowsRejected`, `RejectDetailRows` — 3 dòng.

**7. Kết quả thực tế.**

| DatasetCode | Batches | PriceRows | PriceRowsWithBatch | LedgerRowsAccepted | LedgerRowsRejected | RejectDetailRows |
|---|---|---|---|---|---|---|
| SYNTHETIC_DEMO_V1 | 1 | 280 | 280 | 280 | 0 | 0 |
| SYNTHETIC_DEMO_V2_ALT | 1 | 254 | 254 | 254 | 0 | 0 |
| SYNTHETIC_IMPORT_SANDBOX | 0 | 0 | 0 | 0 | 0 | 0 |

**8. Diễn giải.** Dataset 1: 1 lô, 280 giá, sổ cái chấp nhận 280, 0 bị từ chối. Dataset 2: 1 lô, 254 giá. Sandbox: 0 lô, 0 giá — dòng vẫn xuất hiện nhờ LEFT JOIN. Hiệu giữa `PriceRows` và `LedgerRowsAccepted` bằng 0 = sổ cái khớp dữ liệu.

**9. Cạm bẫy.** Dùng INNER JOIN làm mất dataset chưa có lô.

**10. Câu hỏi vấn đáp.** Sổ cái bảo đảm điều gì?

**11. Gợi ý trả lời.** Số dòng khai báo bằng số dòng thực trong `DailyPrice`; kiểm tra bằng CHECK khi đóng lô và bằng view `vw_ImportBatchSummary`.

---

## Q27 — RIGHT JOIN với bảng tạm: lưới lịch x danh sách theo dõi (và cái bẫy bỏ qua membership)

**Mức:** B — trung bình  ·  **Test:** `QRY-Q27`

**1. Câu hỏi nghiệp vụ.** Lưới lịch × danh sách theo dõi: ô nào không có giá (RIGHT JOIN)?

**2. Bảng/đối tượng.** TradingDay, bảng tạm #Watch, DailyPrice, Stock

**3. Khái niệm.** RIGHT JOIN, bảng tạm, CROSS JOIN

**4. T-SQL.**

```sql
CREATE TABLE #Watch(StockId int NOT NULL PRIMARY KEY);
INSERT #Watch VALUES(2),(4),(6),(8);
SELECT s.Ticker,g.TradeDate AS SessionWithoutPrice
FROM dbo.DailyPrice p
RIGHT JOIN (SELECT td.TradeDate,w.StockId FROM dbo.TradingDay td CROSS JOIN #Watch w
            WHERE td.DatasetId=2 AND td.TradeDate BETWEEN '20250120' AND '20250214') g
       ON p.DatasetId=2 AND p.StockId=g.StockId AND p.TradeDate=g.TradeDate
JOIN dbo.Stock s ON s.StockId=g.StockId
WHERE p.StockId IS NULL
ORDER BY s.Ticker,g.TradeDate;
DROP TABLE #Watch;
```

**5. Giải thích JOIN / cấu trúc.** Lưới `g` (lịch × `#Watch`) ở bên phải; RIGHT JOIN giữ mọi ô lưới, ô không có giá có `p.StockId IS NULL`.

**6. Lược đồ kết quả.** 2 cột: `Ticker`, `SessionWithoutPrice` — 14 dòng.

**7. Kết quả thực tế.**

| Ticker | SessionWithoutPrice |
|---|---|
| DEMO02 | 2025-01-22 |
| DEMO04 | 2025-02-05 |
| DEMO06 | 2025-02-12 |
| DEMO08 | 2025-01-20 |
| DEMO08 | 2025-01-21 |
| DEMO08 | 2025-01-22 |
| DEMO08 | 2025-01-23 |
| DEMO08 | 2025-01-24 |
| DEMO08 | 2025-01-27 |
| DEMO08 | 2025-01-28 |
| DEMO08 | 2025-01-29 |
| DEMO08 | 2025-01-30 |
| … còn 2 dòng nữa (đầy đủ ở `v2/evidence/final/query_outputs.json`) | |

**8. Diễn giải.** 14 dòng, nhiều hơn 4 dòng của Q16: ngoài 3 lỗ hổng thật (DEMO02, DEMO04, DEMO06) còn có DEMO08 ×11 phiên (20/01–31/01 và 10/02) — nhưng DEMO08 **chưa phải thành viên đến 03/02** nên 10 ô trong số đó thiếu là *bình thường*; chỉ 10/02 là lỗ hổng thật (Q16). Lưới ngây thơ bỏ qua tư cách thành viên nên báo thiếu giả.

**9. Cạm bẫy.** Lưới không lọc thành viên → thiếu giả; điều kiện `p.DatasetId = 2` phải nằm trong ON, không phải WHERE.

**10. Câu hỏi vấn đáp.** Vì sao RIGHT JOIN ở đây?

**11. Gợi ý trả lời.** Vì lưới là bên 'phải' cần giữ nguyên; tương đương LEFT JOIN với hai bảng đổi chỗ.

---

## Q28 — Ba loại thiếu dữ liệu: phân loại từng ô (mã x phiên) của lưới

**Mức:** C — nâng cao  ·  **Test:** `QRY-Q28`

**1. Câu hỏi nghiệp vụ.** Phân loại từng ô (mã × phiên) theo ý nghĩa của 'thiếu'?

**2. Bảng/đối tượng.** Dataset, TradingDay, Stock, IndexMembership, DailyPrice

**3. Khái niệm.** CASE nhiều nhánh, CROSS JOIN, EXISTS, GROUP BY

**4. T-SQL.**

```sql
WITH G AS(
  SELECT d.DatasetId,d.ObservedThrough,s.StockId,t.TradeDate,
         CASE WHEN d.UniverseIndexId IS NULL THEN 1
              WHEN EXISTS(SELECT 1 FROM dbo.IndexMembership m WHERE m.IndexId=d.UniverseIndexId AND m.StockId=s.StockId AND t.TradeDate BETWEEN m.ValidFrom AND m.ValidTo) THEN 1
              ELSE 0 END AS IsMember
  FROM dbo.Dataset d JOIN dbo.TradingDay t ON t.DatasetId=d.DatasetId CROSS JOIN dbo.Stock s
  WHERE EXISTS(SELECT 1 FROM dbo.DailyPrice x WHERE x.DatasetId=d.DatasetId)),
C AS(
  SELECT G.DatasetId,
         CASE WHEN G.TradeDate>G.ObservedThrough THEN 'NOT_YET_OBSERVED'
              WHEN p.StockId IS NOT NULL AND G.IsMember=1 THEN 'OBSERVED_IN_UNIVERSE'
              WHEN p.StockId IS NOT NULL AND G.IsMember=0 THEN 'OBSERVED_OUTSIDE_UNIVERSE'
              WHEN G.IsMember=1 THEN 'MISSING_IN_UNIVERSE'
              ELSE 'NOT_EXPECTED_NOT_MEMBER' END AS CellClass
  FROM G LEFT JOIN dbo.DailyPrice p ON p.DatasetId=G.DatasetId AND p.StockId=G.StockId AND p.TradeDate=G.TradeDate)
SELECT d.DatasetCode,C.CellClass,COUNT(*) AS Cells
FROM C JOIN dbo.Dataset d ON d.DatasetId=C.DatasetId
GROUP BY d.DatasetCode,C.CellClass
ORDER BY d.DatasetCode,C.CellClass;
```

**5. Giải thích JOIN / cấu trúc.** Lưới đầy đủ dataset × phiên × mã; LEFT JOIN giá; CASE phân thành 5 lớp.

**6. Lược đồ kết quả.** 3 cột: `DatasetCode`, `CellClass`, `Cells` — 7 dòng.

**7. Kết quả thực tế.**

| DatasetCode | CellClass | Cells |
|---|---|---|
| SYNTHETIC_DEMO_V1 | NOT_YET_OBSERVED | 56 |
| SYNTHETIC_DEMO_V1 | OBSERVED_IN_UNIVERSE | 280 |
| SYNTHETIC_DEMO_V2_ALT | MISSING_IN_UNIVERSE | 4 |
| SYNTHETIC_DEMO_V2_ALT | NOT_EXPECTED_NOT_MEMBER | 22 |
| SYNTHETIC_DEMO_V2_ALT | NOT_YET_OBSERVED | 56 |
| SYNTHETIC_DEMO_V2_ALT | OBSERVED_IN_UNIVERSE | 231 |
| SYNTHETIC_DEMO_V2_ALT | OBSERVED_OUTSIDE_UNIVERSE | 23 |

**8. Diễn giải.** Dataset 1: 280 ô quan sát trong vũ trụ + 56 ô chưa quan sát (sau `ObservedThrough`). Dataset 2: 231 quan sát trong vũ trụ, 23 quan sát ngoài vũ trụ, 4 thiếu trong vũ trụ (lỗ hổng thật), 22 không kỳ vọng (không thành viên) và 56 chưa quan sát. Chỉ lớp `MISSING_IN_UNIVERSE` mới là thiếu dữ liệu thật — thiếu không đồng nghĩa với 0.

**9. Cạm bẫy.** Gộp mọi ô trống thành 'thiếu' hoặc điền 0 làm sai kết luận.

**10. Câu hỏi vấn đáp.** Ba loại thiếu là gì?

**11. Gợi ý trả lời.** Chưa quan sát (sau ObservedThrough), không kỳ vọng (không thuộc vũ trụ), và thiếu thật (thuộc vũ trụ nhưng không có giá).

---

## Q29 — Độ trưởng thành của dự báo theo thời gian: một run, nhiều AsOfDate (CROSS APPLY)

**Mức:** C — nâng cao  ·  **Test:** `QRY-Q29`

**1. Câu hỏi nghiệp vụ.** Dự báo trưởng thành dần theo thời gian ra sao?

**2. Bảng/đối tượng.** fn_PredictionEvaluation, ModelRun

**3. Khái niệm.** CROSS APPLY với hàm bảng, bảng giá trị ngày

**4. T-SQL.**

```sql
SELECT a.AsOf,
       SUM(CASE WHEN e.EvalStatus='ELIGIBLE' THEN 1 ELSE 0 END) AS Eligible,
       SUM(CASE WHEN e.EvalStatus='IMMATURE' THEN 1 ELSE 0 END) AS Immature,
       SUM(CASE WHEN e.EvalStatus='BEYOND_OBSERVED' THEN 1 ELSE 0 END) AS BeyondObserved,
       COUNT(*) AS Stored
FROM(SELECT CONVERT(date,v.d) AS AsOf FROM(VALUES('20250110'),('20250115'),('20250131'),('20250210'),('20250219')) v(d)) a
CROSS APPLY dbo.fn_PredictionEvaluation(a.AsOf) e
WHERE e.RunId=(SELECT RunId FROM dbo.ModelRun WHERE RunCode='DEMO_MODEL1_H5')
GROUP BY a.AsOf
ORDER BY a.AsOf;
```

**5. Giải thích JOIN / cấu trúc.** Mỗi AsOf trong danh sách CROSS APPLY gọi hàm một lần (hàm bảng nhận tham số theo từng dòng).

**6. Lược đồ kết quả.** 5 cột: `AsOf`, `Eligible`, `Immature`, `BeyondObserved`, `Stored` — 5 dòng.

**7. Kết quả thực tế.**

| AsOf | Eligible | Immature | BeyondObserved | Stored |
|---|---|---|---|---|
| 2025-01-10 | 16 | 113 | 0 | 129 |
| 2025-01-15 | 40 | 89 | 0 | 129 |
| 2025-01-31 | 128 | 1 | 0 | 129 |
| 2025-02-10 | 128 | 1 | 0 | 129 |
| 2025-02-19 | 128 | 1 | 0 | 129 |

**8. Diễn giải.** Run 1: 10/01 chỉ 16 chấm được (113 chưa trưởng thành); 15/01: 40; từ 31/01 đến 19/02: 128 chấm được + 1 `IMMATURE` (dự báo có ngày đích sau 19/02; nó cũng vượt `ObservedThrough`, nhưng thứ tự ưu tiên gán `IMMATURE` trước `BEYOND_OBSERVED`). Cùng một dữ liệu nhưng điểm số phụ thuộc AsOf — vì thế AsOf phải tường minh.

**9. Cạm bẫy.** Dùng `GETDATE()` làm AsOf làm kết quả đổi theo ngày chạy.

**10. Câu hỏi vấn đáp.** CROSS APPLY khác CROSS JOIN?

**11. Gợi ý trả lời.** CROSS APPLY cho phép vế phải phụ thuộc từng dòng vế trái (hàm bảng có tham số).

---

## Q30 — Hiệu chỉnh xác suất theo nhóm 0,2 và cờ mẫu nhỏ

**Mức:** C — nâng cao  ·  **Test:** `QRY-Q30`

**1. Câu hỏi nghiệp vụ.** Xác suất dự báo có hiệu chỉnh tốt không (nhóm 0,2) và nhóm nào quá nhỏ?

**2. Bảng/đối tượng.** fn_EligiblePredictions, ModelRun

**3. Khái niệm.** Phân nhóm bằng FLOOR, AVG, cờ cỡ mẫu

**4. T-SQL.**

```sql
DECLARE @RunCode varchar(70)='DEMO_MODEL1_H5_ALT',@AsOf date='20250219',@MinN int=20;
WITH B AS(
  SELECT CASE WHEN e.ProbabilityPositive>=1 THEN 4 ELSE CONVERT(int,FLOOR(e.ProbabilityPositive*5)) END AS Bucket,
         CONVERT(float,e.ProbabilityPositive) AS P,CONVERT(float,e.ActualLabel) AS Y
  FROM dbo.fn_EligiblePredictions(@AsOf) e JOIN dbo.ModelRun r ON r.RunId=e.RunId WHERE r.RunCode=@RunCode)
SELECT Bucket,Bucket*0.2 AS LowerBound,(Bucket+1)*0.2 AS UpperBound,COUNT(*) AS N,AVG(P) AS MeanPredicted,AVG(Y) AS ObservedUpRate,
       CASE WHEN COUNT(*)<@MinN THEN 'LOW_N' ELSE 'OK' END AS SampleFlag
FROM B GROUP BY Bucket ORDER BY Bucket;
```

**5. Giải thích JOIN / cấu trúc.** Không JOIN ngoài việc nối run; nhóm theo `FLOOR(p×5)` (p = 1 vào nhóm cuối).

**6. Lược đồ kết quả.** 7 cột: `Bucket`, `LowerBound`, `UpperBound`, `N`, `MeanPredicted`, `ObservedUpRate`, `SampleFlag` — 5 dòng.

**7. Kết quả thực tế.**

| Bucket | LowerBound | UpperBound | N | MeanPredicted | ObservedUpRate | SampleFlag |
|---|---|---|---|---|---|---|
| 0 | 0.0 | 0.2 | 19 | 0.12954033263157894 | 0.5263157894736842 | LOW_N |
| 1 | 0.2 | 0.4 | 22 | 0.292588685 | 0.36363636363636365 | OK |
| 2 | 0.4 | 0.6 | 25 | 0.49360401079999994 | 0.6 | OK |
| 3 | 0.6 | 0.8 | 17 | 0.6855573005882354 | 0.8235294117647058 | LOW_N |
| 4 | 0.8 | 1.0 | 23 | 0.8708570473913043 | 0.4782608695652174 | OK |

**8. Diễn giải.** 5 nhóm với N = 19, 22, 25, 17, 23; nhóm 0 và 3 (N < 20) mang cờ `LOW_N`. Ví dụ nhóm 0,8–1,0: dự báo trung bình 0,87 nhưng tỷ lệ tăng quan sát 0,48 — trên dữ liệu **mô phỏng** nên không có ý nghĩa thị trường; ví dụ chỉ để minh hoạ cách đọc và cách gắn cờ mẫu nhỏ.

**9. Cạm bẫy.** Đọc kết luận từ nhóm có vài chục quan sát và không có khoảng tin cậy.

**10. Câu hỏi vấn đáp.** Vì sao gắn cờ LOW_N?

**11. Gợi ý trả lời.** Tỷ lệ trên mẫu nhỏ dao động mạnh; cờ nhắc không diễn giải quá mức.

---
