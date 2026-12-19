---
title: "MarketLab VN30 V2 — Cơ sở dữ liệu quan hệ cho dữ liệu thị trường và đánh giá dự báo theo thời điểm"
subtitle: "Báo cáo bài tập lớn môn Cơ sở dữ liệu — Học viện Công nghệ Bưu chính Viễn thông (PTIT)"
author: "Lương Minh Quân — B24DCKD070"
date: "19/12/2026"
lang: vi-VN
toc-title: "Mục lục"
---

> **Lưu ý trung thực.** Toàn bộ dữ liệu trong báo cáo là dữ liệu **mô phỏng** (8 mã `DEMO01–DEMO08`). Báo cáo không đưa ra khuyến nghị đầu tư. Mọi con số về kiểm thử, hiệu năng, kết quả truy vấn được đọc từ tệp bằng chứng của lần chạy thật trên SQL Server 17.0.1165.4 (`2e6799f24cfa+dirty`); điều chưa kiểm chứng được nêu ở Mục 23.

# 1. Đặt vấn đề

Bài toán cơ sở dữ liệu của đề tài là: **làm thế nào để một CSDL quan hệ lưu giá thị trường, thành viên chỉ số theo thời gian, các lần chạy mô hình và dự báo xác suất, sao cho việc đánh giá dự báo luôn đúng thời điểm, tái lập được, và dữ liệu không thể bị làm bẩn bằng thao tác sai?**

Đóng góp về quản trị CSDL của bản V2 (so với bản V1 đã nộp, được giữ nguyên trong repo):

1. **Kiểm toán bản V1** và sửa các lỗi đã tái hiện: 22 vấn đề, trong đó 9 được tái hiện trên một CSDL V1 cách ly, 10 xác nhận qua đọc mã, 3 chỉ phân tích mã (không được gọi là "đã xác nhận").
2. **Toàn vẹn dữ liệu nhiều tầng:** khoá, khoá ngoại ghép, 31 ràng buộc CHECK, 15 trigger set-based, mã lỗi riêng 51xxx; dự báo đã lưu không UPDATE được, universe theo thời điểm, sổ cái nhập liệu.
3. **Một định nghĩa đánh giá duy nhất** (`fn_PredictionEvaluation(@AsOfDate)`), không dùng đồng hồ hệ thống, điểm NULL (không phải 0) cho dự báo chưa đủ điều kiện.
4. **Lập trình CSDL có hợp đồng giao dịch** đã được đo trên engine (savepoint, trạng thái giao dịch hỏng, race condition, deadlock).
5. **Kiểm thử có bằng chứng:** 407 bản ghi kiểm thử máy-đọc-được, oracle độc lập bằng Python, không có con số nhập tay.

# 2. Động cơ và bối cảnh nghiên cứu

Hệ thống phục vụ một nhóm nghiên cứu dự báo chiều biến động giá cổ phiếu (rổ VN30). Phần nghiên cứu tài chính **không** phải đối tượng chấm của môn học; nó chỉ cung cấp *khái niệm* có ý nghĩa với thiết kế CSDL (ma trận đầy đủ ở `docs/RESEARCH_INTEGRATION_MATRIX.md`; mười kho nghiên cứu được đọc ở mức khái niệm, không sao chép mã hay dữ liệu, và đều không có giấy phép mở):

| Khái niệm nghiên cứu | Ý tưởng CSDL tương ứng | Cài đặt |
|---|---|---|
| Thành viên chỉ số tại *thời điểm* (không áp danh sách cuối kỳ ngược về quá khứ) | Dữ liệu theo khoảng hiệu lực, trigger liên bảng | `IndexMembership`, `fn_IndexMembersAsOf`, trigger 51041/51043 |
| "Thiếu dữ liệu không phải là 0" | NULL ba giá trị, anti-join, `NOT EXISTS` | trạng thái đánh giá, Q18, Q28 |
| Chỉ chấm khi nhãn đã trưởng thành và đã quan sát | Truy vấn tái lập (tham số ngày tường minh) | `@AsOfDate`, `ObservedThrough` |
| Manifest nguồn có SHA-256; cơ sở điều chỉnh giá chưa biết thì ghi "UNKNOWN" | Sổ cái nhập liệu, truy vết nguồn gốc | `ImportBatch`, `AdjustmentBasis` |

**Ranh giới dữ liệu và giấy phép.** Repo công khai chỉ chứa dữ liệu mô phỏng. Dữ liệu nghiên cứu thật bị giữ lại vì quyền phân phối chưa được xác lập; ghi công Lương Minh Quân, DATCOM Lab và thông báo VNstock trong `LICENSE.md` được giữ nguyên.

# 3. Yêu cầu nghiệp vụ

* **BR1.** Lưu giá ngày (OHLCV) của nhiều tập dữ liệu (dataset) có đơn vị, cơ sở điều chỉnh và quyền sử dụng khác nhau, không trộn lẫn.
* **BR2.** Biết tại ngày D, mã nào thuộc chỉ số (universe theo thời điểm).
* **BR3.** Lưu các lần chạy mô hình và dự báo xác suất tăng giá; dự báo đã lưu không đổi.
* **BR4.** Chấm điểm (accuracy, Brier, log-loss) tại một `AsOfDate` đã chọn, nêu rõ dự báo nào bị loại và vì sao.
* **BR5.** So sánh mô hình công bằng, chỉ trên các quan sát chung.
* **BR6.** Nhập dữ liệu có truy vết nguồn, từ chối dòng xấu có lý do, không nuốt lỗi.
* **BR7.** Phân quyền: người nạp, người phân tích, giám khảo chỉ đọc.

# 4. Yêu cầu chức năng và phi chức năng

**Chức năng.** Nhập giá và dự báo qua thủ tục; nhập hàng loạt qua staging; truy vấn 30 câu hỏi nghiệp vụ (A/B/C); bảng điểm mô hình theo `AsOfDate`; so sánh mô hình; sổ cái nhập; nhật ký hiệu chỉnh giá.

**Phi chức năng.**

| Yêu cầu | Cách đáp ứng | Bằng chứng |
|---|---|---|
| Đúng đắn | ràng buộc khai báo + trigger; oracle độc lập | nhóm test INT (55/55 PASS), EVAL (29/29) |
| Tái lập | không đọc đồng hồ hệ thống; cài đặt chạy lại an toàn; sinh tự động có `--check` | DEP, `build_v2.py --check` |
| Đồng thời | khoá phạm vi `UPDLOCK, HOLDLOCK`, chỉ mục duy nhất có điều kiện | CONC (19/20 PASS, 1 NOT RUN) |
| Hiệu năng | chỉ mục có đo `STATISTICS IO` | Mục 19 |
| Bảo mật | 3 vai trò, thử bằng `EXECUTE AS` | SEC (16/16) |
| Khả chuyển | migration V1→V2 không mất dữ liệu | MIG (15/15) |

# 5. Thiết kế cơ sở dữ liệu

Kiến trúc theo lớp (`v2/sql/`): `00` tạo CSDL và dấu ấn phiên bản → `01` bảng → `02` ràng buộc, chỉ mục, trigger → `03` dữ liệu mô phỏng → `04` hàm → `05` view → `06` thủ tục → `07` bảo mật → `08` hoàn tất. Tệp `all_in_one.sql` được **sinh tự động** từ các tệp trên (`build_v2.py --check`) để tránh sai lệch.

**So sánh V1 → V2** (đo trực tiếp từ `sys.*` trên CSDL mới triển khai):

| Đối tượng | V1 | V2 |
|---|---|---|
| tables (user) | 13 | 17 |
| columns | 73 | 122 |
| foreign keys | 16 | 21 |
| check constraints | 15 | 31 |
| default constraints | 4 | 15 |
| triggers | 10 | 15 |
| views | 4 | 6 |
| stored procedures | 4 | 5 |
| functions | 3 | 6 |
| indexes (non-PK/UQ, user tables) | 4 | 7 |
| database roles (custom) | 0 | 3 |

Ba bảng mới có lý do chuẩn hoá riêng (không thêm bảng thừa): `ImportBatch` (thuộc tính của *nhóm* dòng giá), `ImportReject` (nhiều dòng bị loại mỗi lô — tránh nhóm lặp), `PriceCorrectionLog` (nhiều lần sửa mỗi giá, chỉ thêm). Bảng thứ 17 là `stg.DailyPriceImport` (staging toàn chuỗi để dòng xấu bị từ chối thay vì làm hỏng lần nạp).

# 6. Sơ đồ ERD

ERD được dựng ở ba mức, đều **sinh từ metadata của chính SQL Server** (không vẽ tay), và được kiểm tra bằng test `DOCS-04` (cùng bảng, cùng cột, cùng khoá ngoại với CSDL đang chạy). Nguồn có thể sửa: `docs/erd/logical.mmd` (Mermaid), `conceptual.mmd`; bản xuất PNG/SVG/PDF.

![ERD khái niệm — các thực thể và quan hệ chính](../docs/erd/conceptual_erd.png){ width=95% }

![ERD vật lý — 17 bảng, 21 khoá ngoại, sinh từ sys.* của SQL Server](../docs/erd/physical_erd.png){ width=16.5cm }

*ERD vật lý in ở đây chỉ đủ để thấy cấu trúc liên kết; chi tiết cột – khoá – kiểu đọc ở bản vector `docs/erd/physical_erd.pdf` / `.svg` và ở từ điển dữ liệu `docs/DATA_DICTIONARY.md`.*

# 7. Lược đồ quan hệ

| Bảng | Khoá chính | Số cột | Khoá ngoại (cột → bảng cha) |
|----------------|----------------------|----|------------------------------|
| dbo.DailyPrice | DatasetId, StockId, TradeDate | 10 | DatasetId,BatchId→ImportBatch; StockId→Stock; DatasetId,TradeDate→TradingDay |
| dbo.Dataset | DatasetId | 12 | MarketId→Market; UniverseIndexId,MarketId→StockIndex |
| dbo.ForecastModel | ModelId | 4 | — |
| dbo.ForecastOrigin | RunId, OriginDate | 3 | RunId→ModelRun |
| dbo.ImportBatch | BatchId | 14 | DatasetId→Dataset |
| dbo.ImportReject | BatchId, RowNumber | 5 | BatchId→ImportBatch |
| dbo.IndexMembership | IndexId, StockId, ValidFrom | 5 | IndexId→StockIndex; StockId→Stock |
| dbo.Industry | IndustryId | 4 | — |
| dbo.Market | MarketId | 4 | — |
| dbo.ModelRun | RunId | 13 | DatasetId→Dataset; ModelId→ForecastModel; TargetId→TargetDefinition |
| dbo.Prediction | RunId, StockId, OriginDate | 5 | RunId,OriginDate→ForecastOrigin; RunId→ModelRun; StockId→Stock |
| dbo.PriceCorrectionLog | CorrectionId | 17 | DatasetId,StockId,TradeDate→DailyPrice |
| dbo.Stock | StockId | 6 | IndustryId→Industry; MarketId→Market |
| dbo.StockIndex | IndexId | 4 | MarketId→Market |
| dbo.TargetDefinition | TargetId | 5 | — |
| dbo.TradingDay | DatasetId, TradeDate | 2 | DatasetId→Dataset |
| stg.DailyPriceImport | StageKey, RowNumber | 9 | — |

Từ điển dữ liệu đầy đủ (kiểu, NULL, khoá, CHECK, trigger của từng bảng): `docs/DATA_DICTIONARY.md` (sinh tự động từ metadata).

# 8. Phụ thuộc hàm

Hạt dữ liệu (row grain) và các phụ thuộc hàm chính (đầy đủ ở `docs/NORMALIZATION_DESIGN.md`):

| Bảng | Hạt dữ liệu | Phụ thuộc hàm chính |
|---|---|---|
| `DailyPrice` | giá của một mã, một phiên, một dataset | `(DatasetId,StockId,TradeDate) → OHLCV, BatchId`; `BatchId → DatasetId` |
| `ForecastOrigin` | một ngày gốc của một run | `(RunId,OriginDate) → TargetDate` |
| `Prediction` | một xác suất của một mã tại một gốc của một run | `(RunId,StockId,OriginDate) → ProbabilityPositive` |
| `IndexMembership` | một mã trong một chỉ số trong một khoảng | `(IndexId,StockId,ValidFrom) → ValidTo` |
| `Stock` | một mã trong một thị trường | `StockId → IndustryId`; `(MarketId,Ticker) → StockId` |
| `ImportBatch` | một lần nhập | `BatchId → *` |

# 9. Chuẩn hoá

Phân tích làm **bằng tay** từ danh sách phụ thuộc hàm (không có công cụ chứng minh tự động):

* **1NF, 2NF, 3NF** được khẳng định cho từng bảng.
* **Một ngoại lệ BCNF có chủ ý:** ở `DailyPrice`, `BatchId → DatasetId` nhưng `BatchId` không phải siêu khoá. Vẫn 3NF vì `DatasetId` là thuộc tính khoá. Giữ `DatasetId` để khoá ngoại ghép `(DatasetId, BatchId) → ImportBatch` buộc, *bằng khai báo*, giá và lô nhập thuộc cùng dataset — không cần trigger và không có cửa sổ race.
* **Một dư thừa có kiểm soát:** các bộ đếm của `ImportBatch` có thể tính từ bảng khác; được bảo vệ bởi `CK_ImportBatch_Counts` và trigger niêm phong (51045).
* Báo cáo **không** khẳng định BCNF cho toàn lược đồ.

`TargetDate` không nằm trong `Prediction` vì `(RunId, OriginDate) → TargetDate` là phụ thuộc bộ phận vào khoá của `Prediction`; nó nằm ở `ForecastOrigin`.

# 10. Từ điển dữ liệu

Từ điển đầy đủ nằm ở `docs/DATA_DICTIONARY.md`, được sinh từ metadata (`build_data_dictionary.py --check`). Một số quy ước đáng chú ý:

* Giá `decimal(19,6)`, khối lượng `bigint`, xác suất `decimal(19,16)` — kiểu chính xác, không `float` để lưu.
* NULL luôn có nghĩa "chưa biết/không áp dụng", không phải 0; mọi giá `NOT NULL` (thiếu giá = không có dòng).
* `Dataset.AdjustmentBasis` mặc định `UNKNOWN`; `Dataset.RightsStatus` buộc dữ liệu thật không bao giờ là `SYNTHETIC_OWN` (CHECK).

# 11. Ràng buộc

Khai báo: 17 khoá chính, 11 ràng buộc duy nhất, 21 khoá ngoại (tất cả `NO ACTION` — không `CASCADE`, vì giá và dự báo là bằng chứng), 31 CHECK, 15 DEFAULT. Ví dụ bảng giá và bảng dự báo (trích từ mã nguồn thật):

```sql
CREATE TABLE dbo.DailyPrice(
 DatasetId int NOT NULL,
 StockId int NOT NULL CONSTRAINT FK_DailyPrice_Stock REFERENCES dbo.Stock(StockId),
 TradeDate date NOT NULL,
 OpenPrice decimal(19,6) NOT NULL,
 HighPrice decimal(19,6) NOT NULL,
 LowPrice decimal(19,6) NOT NULL,
 ClosePrice decimal(19,6) NOT NULL,
 Volume bigint NOT NULL,
 LoadedAt datetime2(0) NOT NULL CONSTRAINT DF_DailyPrice_LoadedAt
    DEFAULT(SYSUTCDATETIME()),
 BatchId int NOT NULL,       -- V2: provenance, same dataset enforced by the composite
    FK below
 CONSTRAINT PK_DailyPrice PRIMARY KEY(DatasetId,StockId,TradeDate),
 CONSTRAINT FK_DailyPrice_TradingDay FOREIGN KEY(DatasetId,TradeDate) REFERENCES
    dbo.TradingDay(DatasetId,TradeDate),
 CONSTRAINT FK_DailyPrice_Batch FOREIGN KEY(DatasetId,BatchId) REFERENCES
    dbo.ImportBatch(DatasetId,BatchId),
 CONSTRAINT CK_DailyPrice_Positive CHECK(OpenPrice>0 AND HighPrice>0 AND LowPrice>0 AND
    ClosePrice>0),
 CONSTRAINT CK_DailyPrice_OHLC CHECK(HighPrice>=OpenPrice AND HighPrice>=ClosePrice AND
    HighPrice>=LowPrice AND LowPrice<=OpenPrice AND LowPrice<=ClosePrice),
 CONSTRAINT CK_DailyPrice_Volume CHECK(Volume>=0)
);
```

```sql
CREATE TABLE dbo.Prediction(
 RunId int NOT NULL CONSTRAINT FK_Prediction_Run REFERENCES dbo.ModelRun(RunId),
 StockId int NOT NULL CONSTRAINT FK_Prediction_Stock REFERENCES dbo.Stock(StockId),
 OriginDate date NOT NULL,
 ProbabilityPositive decimal(19,16) NOT NULL,
 LoadedAt datetime2(0) NOT NULL CONSTRAINT DF_Prediction_LoadedAt
    DEFAULT(SYSUTCDATETIME()),
 CONSTRAINT PK_Prediction PRIMARY KEY(RunId,StockId,OriginDate),
 CONSTRAINT FK_Prediction_ForecastOrigin FOREIGN KEY(RunId,OriginDate) REFERENCES
    dbo.ForecastOrigin(RunId,OriginDate),
 CONSTRAINT CK_Prediction_Probability CHECK(ProbabilityPositive BETWEEN 0 AND 1)
);
```

Mã lỗi riêng 51xxx cho từng quy tắc nghiệp vụ được ghi ở `docs/ERROR_CODES.md`; test `DOCS-05` kiểm mọi mã dùng trong SQL đều có tài liệu.

# 12. Truy vấn SQL

Ngân hàng 30 truy vấn (A cơ bản 5, B trung bình 16, C nâng cao 9) với đầy đủ 11 yếu tố cho từng truy vấn ở `docs/QUERY_HANDBOOK.md`. Tám truy vấn V1 có lỗi đã được sửa (Q04, Q08, Q09, Q10, Q12, Q13, Q15, Q16); mỗi truy vấn được kiểm bằng phép tính độc lập trong Python (nhóm test QRY: 37/37 PASS).

**Ví dụ 1 — Q16: ba loại thiếu dữ liệu, LEFT JOIN trên lưới lịch × thành viên tại thời điểm.**

```sql
SELECT d.DatasetCode,s.Ticker,t.TradeDate AS MissingSession
FROM dbo.Dataset d
JOIN dbo.TradingDay t ON t.DatasetId=d.DatasetId AND t.TradeDate<=d.ObservedThrough
JOIN dbo.IndexMembership m ON m.IndexId=d.UniverseIndexId AND t.TradeDate BETWEEN
    m.ValidFrom AND m.ValidTo
JOIN dbo.Stock s ON s.StockId=m.StockId
LEFT JOIN dbo.DailyPrice p ON p.DatasetId=d.DatasetId AND p.StockId=m.StockId AND
    p.TradeDate=t.TradeDate
WHERE p.StockId IS NULL
ORDER BY d.DatasetCode,s.Ticker,t.TradeDate;
```

Kết quả thực tế:

| DatasetCode | Ticker | MissingSession |
|-------------------------------------|-----------|-------------------------|
| SYNTHETIC_DEMO_V2_ALT | DEMO02 | 2025-01-22 |
| SYNTHETIC_DEMO_V2_ALT | DEMO04 | 2025-02-05 |
| SYNTHETIC_DEMO_V2_ALT | DEMO06 | 2025-02-12 |
| SYNTHETIC_DEMO_V2_ALT | DEMO08 | 2025-02-10 |

*Diễn giải:* 4 phiên thiếu giá thật ở dataset 2 (đều là lỗ hổng cài chủ ý); dataset 1 đầy đủ nên không có dòng. DEMO08 trước 03/02 không bị báo vì chưa là thành viên chỉ số.

**Ví dụ 2 — Q10: dự báo đáng lẽ phải có nhưng chưa được lưu (EXCEPT + CROSS APPLY hàm theo thời điểm).**

```sql
WITH Expected AS(
  SELECT r.RunId,m.StockId,fo.OriginDate
  FROM dbo.ModelRun r JOIN dbo.Dataset d ON d.DatasetId=r.DatasetId
  JOIN dbo.ForecastOrigin fo ON fo.RunId=r.RunId
  CROSS APPLY dbo.fn_IndexMembersAsOf(d.UniverseIndexId,fo.OriginDate) m
  WHERE d.UniverseIndexId IS NOT NULL)
SELECT r.RunCode,s.Ticker,x.OriginDate
FROM (SELECT RunId,StockId,OriginDate FROM Expected EXCEPT SELECT
    RunId,StockId,OriginDate FROM dbo.Prediction) x
JOIN dbo.ModelRun r ON r.RunId=x.RunId JOIN dbo.Stock s ON s.StockId=x.StockId
ORDER BY r.RunCode,x.OriginDate,s.Ticker;
```

Kết quả: **20 dòng** (bản V1 của truy vấn này trả 0 dòng vì so sánh theo `StockId` toàn cục).

| RunCode | Ticker | OriginDate |
|----------------------------------|--------------|------------------------|
| DEMO_MODEL1_H5 | DEMO02 | 2025-02-17 |
| DEMO_MODEL1_H5 | DEMO03 | 2025-02-17 |
| DEMO_MODEL1_H5 | DEMO04 | 2025-02-17 |
| DEMO_MODEL1_H5 | DEMO05 | 2025-02-17 |
| DEMO_MODEL1_H5 | DEMO06 | 2025-02-17 |
| DEMO_MODEL1_H5 | DEMO07 | 2025-02-17 |
| … |  |  |

**Ví dụ 3 — Q18: bẫy NULL của `NOT IN`.**

```sql
DECLARE @Seen TABLE(IndustryId int NULL);
INSERT @Seen VALUES(1),(NULL);
SELECT 'NOT IN' AS Method,COUNT(*) AS UnusedIndustriesReported
FROM dbo.Industry i WHERE i.IndustryId NOT IN(SELECT IndustryId FROM @Seen)
UNION ALL
SELECT 'NOT EXISTS',COUNT(*)
FROM dbo.Industry i WHERE NOT EXISTS(SELECT 1 FROM @Seen s WHERE
    s.IndustryId=i.IndustryId);
```

| Method | UnusedIndustriesReported |
|---------------------|---------------------------------------------------|
| NOT IN | 0 |
| NOT EXISTS | 1 |

`NOT IN` trả 0 vì `x NOT IN (1, NULL)` là UNKNOWN với mọi x ≠ 1; `NOT EXISTS` trả đúng 1.

**Ví dụ 4 — Q23: so sánh hai mô hình chỉ trên tập quan sát chung.**

| RunCode | EvaluableOwn | CommonObservations | Accuracy | BrierScore | NaturalLogLoss |
|----------------|-----------|----------------|-------|---------|-------------|
| DEMO_MODEL1_H5_ALT | 106 | 100 | 0.530000 | 0.297081 | 1.094115 |
| DEMO_MODEL2_H5_ALT | 100 | 100 | 0.480000 | 0.296982 | 0.824864 |

Mỗi mô hình có số quan sát riêng khác nhau (cột `EvaluableOwn`) nhưng được chấm trên cùng tập `CommonObservations`. Chênh lệch Brier rất nhỏ trên dữ liệu mô phỏng; không có kiểm định thống kê nên không kết luận mô hình nào tốt hơn.

# 13. View

Sáu view: `vw_LatestStockPrice`, `vw_StudyUniverse`, `vw_VN30SnapshotJune2026`, `vw_ModelPerformance`, `vw_DatasetCoverage`, `vw_ImportBatchSummary`. Vai trò phân tích đọc được view nhưng không đọc bảng gốc (Mục 18).

```sql
CREATE OR ALTER VIEW dbo.vw_ModelPerformance AS
 SELECT p.RunId,p.RunCode,p.ModelId,p.DatasetId,p.TargetId,p.HorizonSessions,
    d.ObservedThrough AS EvaluationAsOf,
  p.StoredRows,p.EvaluatedRows,p.ExcludedRows,p.ImmatureRows,p.BeyondObservedRows,
    p.MissingOriginPriceRows,p.MissingTargetPriceRows,
  p.EvaluationCoverage,p.Accuracy,p.BrierScore,p.NaturalLogLoss
 FROM dbo.fn_ModelPerformance(CONVERT(date,'99991231'),NULL,NULL) p JOIN dbo.Dataset d
    ON d.DatasetId=p.DatasetId;
```

# 14. Hàm

Sáu hàm: `fn_CalculateReturn`, `fn_CheckPredictionDirection` (vô hướng); `fn_IndexMembersAsOf`, `fn_PredictionEvaluation`, `fn_EligiblePredictions`, `fn_ModelPerformance` (hàm bảng). Hàm bảng inline được optimizer mở rộng vào truy vấn nên dùng được với `CROSS APPLY`.

```sql
CREATE OR ALTER FUNCTION dbo.fn_IndexMembersAsOf(@IndexId int,@AsOfDate date)
RETURNS TABLE AS RETURN
 SELECT m.IndexId,m.StockId,s.Ticker,m.ValidFrom,m.ValidTo,m.EvidenceNote
 FROM dbo.IndexMembership m JOIN dbo.Stock s ON s.StockId=m.StockId
 WHERE m.IndexId=@IndexId AND @AsOfDate BETWEEN m.ValidFrom AND m.ValidTo;
```

Hàm đánh giá duy nhất — bảy trạng thái theo thứ tự ưu tiên `ASOF_MISSING` → `NOT_OUT_OF_SAMPLE` → `IMMATURE` → `BEYOND_OBSERVED` → `MISSING_ORIGIN_PRICE` → `MISSING_TARGET_PRICE` → `ELIGIBLE`. Mỗi dự báo có đúng một trạng thái; tổng các trạng thái bằng số dự báo lưu. Nhãn: dự đoán 1 khi `p ≥ ngưỡng`; log-loss kẹp xác suất ở 1e-12.

# 15. Thủ tục lưu trữ

Năm thủ tục: `usp_InsertDailyPrice`, `usp_AddPrediction`, `usp_GetModelPerformance`, `usp_CompareModels`, `usp_ImportDailyPrices`. Hợp đồng giao dịch: khi chưa có giao dịch thì thủ tục tự mở và cam kết/hoàn tác; khi người gọi đã có giao dịch thì dùng `SAVE TRANSACTION`; thủ tục kiểm tra trước các luật của trigger để lỗi đến dưới dạng khả phục hồi. `usp_ImportDailyPrices` từ chối chạy trong giao dịch của người gọi (51050) vì sổ cái `FAILED` phải bền.

```sql
CREATE OR ALTER PROCEDURE dbo.usp_InsertDailyPrice
 @DatasetId int,@StockId int,@TradeDate date,@OpenPrice decimal(19,6),@HighPrice
    decimal(19,6),
 @LowPrice decimal(19,6),@ClosePrice decimal(19,6),@Volume bigint,@AllowUpdate
    bit=0,@BatchId int=NULL,@Reason nvarchar(400)=NULL
AS
BEGIN
 SET NOCOUNT ON; SET XACT_ABORT OFF;
 IF @DatasetId IS NULL OR @StockId IS NULL OR @TradeDate IS NULL OR @OpenPrice IS NULL
    OR @HighPrice IS NULL OR @LowPrice IS NULL OR @ClosePrice IS NULL OR @Volume IS NULL
 OR @OpenPrice<=0 OR @ClosePrice<=0 OR @LowPrice<=0 OR @HighPrice<@OpenPrice OR
    @HighPrice<@ClosePrice OR @HighPrice<@LowPrice
 OR @LowPrice>@OpenPrice OR @LowPrice>@ClosePrice OR @Volume<0
  THROW 51010,N'OHLCV khong hop le.',1;
 IF NOT EXISTS(SELECT 1 FROM dbo.Dataset WHERE DatasetId=@DatasetId) OR NOT
    EXISTS(SELECT 1 FROM dbo.Stock WHERE StockId=@StockId)
  THROW 51014,N'Dataset hoac ma co phieu khong ton tai.',1;
 -- Re-check of tr_DailyPrice_Scope so the failure is recoverable (not a doomed
    transaction).
 IF EXISTS(SELECT 1 FROM dbo.Stock s JOIN dbo.Dataset d ON d.DatasetId=@DatasetId
  WHERE s.StockId=@StockId AND (s.MarketId<>d.MarketId OR s.IsSynthetic<>CASE WHEN
    d.DataKind='SYNTHETIC' THEN 1 ELSE 0 END))
  THROW 51001,N'Gia khong cung thi truong/loai du lieu.',1;
 IF NOT EXISTS(SELECT 1 FROM dbo.TradingDay WHERE DatasetId=@DatasetId AND
    TradeDate=@TradeDate)
  THROW 51011,N'Ngay khong thuoc lich phien cua dataset.',1;
 IF @TradeDate>(SELECT ObservedThrough FROM dbo.Dataset WHERE DatasetId=@DatasetId)
  THROW 51001,N'Ngay vuot ngay quan sat cua dataset.',1;
 DECLARE @Own bit=CASE WHEN @@TRANCOUNT=0 THEN 1 ELSE 0 END;
 BEGIN TRY
  IF @Own=1 BEGIN TRANSACTION; ELSE SAVE TRANSACTION PriceSave;
  IF @BatchId IS NULL
  BEGIN
   SELECT @BatchId=BatchId FROM dbo.ImportBatch WITH(UPDLOCK,HOLDLOCK) WHERE
    DatasetId=@DatasetId AND SourceKind='MANUAL_ENTRY' AND Status='OPEN';
   IF @BatchId IS NULL
   BEGIN
    INSERT dbo.ImportBatch(DatasetId,SourceKind,SourceLabel)
    VALUES(@DatasetId,'MANUAL_ENTRY',N'Nhap tay qua usp_InsertDailyPrice');
    SET @BatchId=SCOPE_IDENTITY();
   END;
  END
  ELSE IF NOT EXISTS(SELECT 1 FROM dbo.ImportBatch WITH(UPDLOCK) WHERE
    DatasetId=@DatasetId AND BatchId=@BatchId AND Status='OPEN')
   THROW 51044,N'Lo nhap khong ton tai, khac dataset hoac khong con OPEN.',1;
```

# 16. Trigger

15 trigger, tất cả set-based (đọc toàn bộ `inserted`/`deleted`). Ví dụ — `tr_Prediction_Eligibility` chặn dự báo sai loại thị trường (51002) và mã không thuộc universe tại ngày gốc (51041); `tr_IndexMembership_Overlap` chặn hai khoảng hiệu lực chồng lấn của cùng một mã (51004). (Việc chặn UPDATE dự báo đã lưu — 51040 — nằm ở `tr_Prediction_Immutable`. Trigger này **chỉ chặn UPDATE**: DELETE không bị trigger chặn mà bị chặn bằng phân quyền — vai trò vận hành/phân tích/giám khảo không có quyền DELETE; chủ sở hữu thì xoá được. Đây là hạn chế đã nêu ở Mục 23.)

```sql
CREATE OR ALTER TRIGGER dbo.tr_Prediction_Eligibility ON dbo.Prediction AFTER
    INSERT,UPDATE AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(SELECT 1 FROM inserted i JOIN dbo.ModelRun r ON r.RunId=i.RunId JOIN
    dbo.Dataset d ON d.DatasetId=r.DatasetId JOIN dbo.Stock s ON s.StockId=i.StockId
  WHERE s.MarketId<>d.MarketId OR s.IsSynthetic<>CASE WHEN d.DataKind='SYNTHETIC' THEN
    1 ELSE 0 END)
  THROW 51002,N'Du bao sai thi truong hoac loai du lieu.',1;
 IF EXISTS(SELECT 1 FROM inserted i JOIN dbo.ModelRun r ON r.RunId=i.RunId JOIN
    dbo.Dataset d ON d.DatasetId=r.DatasetId
  WHERE d.UniverseIndexId IS NOT NULL
  AND NOT EXISTS(SELECT 1 FROM dbo.IndexMembership m WITH(HOLDLOCK) WHERE
    m.IndexId=d.UniverseIndexId AND m.StockId=i.StockId AND i.OriginDate BETWEEN
    m.ValidFrom AND m.ValidTo))
  THROW 51041,N'Ma khong thuoc universe cua dataset tai ngay goc (point-in-time).',1;
END;
```

```sql
CREATE OR ALTER TRIGGER dbo.tr_IndexMembership_Overlap ON dbo.IndexMembership AFTER
    INSERT,UPDATE AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(SELECT 1 FROM inserted i JOIN dbo.Stock s ON s.StockId=i.StockId JOIN
    dbo.StockIndex x ON x.IndexId=i.IndexId WHERE s.MarketId<>x.MarketId)
  THROW 51003,N'Thanh phan chi so sai thi truong.',1;
 -- Range locks prevent two sessions from inserting overlapping intervals at the same
    time.
 IF EXISTS(SELECT 1 FROM inserted i JOIN dbo.IndexMembership m WITH(UPDLOCK,HOLDLOCK)
  ON m.IndexId=i.IndexId AND m.StockId=i.StockId AND m.ValidFrom<>i.ValidFrom AND
    m.ValidFrom<=i.ValidTo AND m.ValidTo>=i.ValidFrom)
  THROW 51004,N'Khoang hieu luc thanh phan chi so bi chong lan.',1;
END;
```

Trigger chỉ dùng khi khoá ngoại/CHECK không biểu diễn được (liên bảng, theo thời gian, bất biến). Trigger set-based nên một `UPDATE` 17 dòng của `ForecastOrigin` bị từ chối cả lệnh, cả 17 đích vẫn đúng (`INT-21`).

# 17. Giao dịch và đồng thời

Các phép đo trên engine 17.0.1165.4 (không phải giả định):

| Tình huống | Trạng thái sau lỗi | Test |
|---|---|---|
| Lỗi thủ tục, `XACT_ABORT OFF`, trong `TRY…CATCH` | `XACT_STATE = 1` (rollback về savepoint dùng được) | PROC-12 |
| `THROW` từ trigger trong `TRY…CATCH` của người gọi | `XACT_STATE = -1` (chỉ còn ROLLBACK) | PROC-18 |
| `THROW` từ trigger, không có `TRY…CATCH` | engine rollback toàn bộ giao dịch | PROC-18b |
| `XACT_ABORT ON` + lỗi | `XACT_STATE = -1`, savepoint không bao giờ chạy | PROC-19 |

**Thí nghiệm hai phiên thật** (hai kết nối, chặn được chứng minh bằng `sys.dm_exec_requests.blocking_session_id`): cùng khoá/giá khác nhau → phiên sau chờ rồi nhận 51012, không mất cập nhật (CONC-02); mỗi lần trong 8 cuộc đua nhập trùng tệp đều đúng một lô `CLOSED` và một lô `FAILED` (CONC-04); deadlock cố ý: engine giết đúng một phiên (1205), phiên kia chạy tiếp, thử lại thành công (CONC-18). Năm mức cô lập đều tái hiện được hiện tượng tương ứng (dirty read CONC-12, non-repeatable CONC-13, phantom CONC-16, REPEATABLE READ CONC-14, SERIALIZABLE CONC-17, SNAPSHOT CONC-15).

**Sao lưu/khôi phục.** Bằng chứng phục hồi riêng thuộc lần thử trước. Đợt nghiệm thu ứng dụng không tạo tệp backup và không kiểm chứng point-in-time restore.

# 18. Bảo mật

Ba vai trò CSDL: `ml_data_operator` (nạp qua thủ tục, không chạm bảng), `ml_research_analyst` (đọc view và hàm đánh giá), `ml_examiner_readonly` (chỉ đọc). Thử bằng `EXECUTE AS USER … WITHOUT LOGIN` — không có đăng nhập thật, không có mật khẩu: operator bị từ chối đọc/xoá bảng gốc (229) và tắt trigger (1088); analyst đọc được view nhưng không ghi (229); examiner thấy 482 dự báo nhưng không ghi được. Nhóm test SEC: 16/16 PASS. Chưa làm: TDE, Row-Level Security, SQL Server Audit.

# 19. Chỉ mục và hiệu năng

Phép đo: 1 000 000 dòng giá, 388 000 dự báo; `SET STATISTICS IO, TIME`; trung vị 5 lần; cache **ấm**; một máy. Kết quả (logical reads, trung vị):

| Truy vấn | Đủ chỉ mục | Thiếu chỉ mục nhắm tới |
|---|---|---|
| B3 — mặt cắt một ngày | 11 | 5 828 (thiếu `IX_DailyPrice_Date`) |
| B4 — cửa sổ 10 phiên, trung bình theo mã | 65 | 9 596 (thiếu `IX_DailyPrice_Date`) |
| B8 — dự báo theo ngày gốc | 15 | 1 695 (thiếu `IX_Prediction_Date`) |
| B5 — đếm dòng theo lô | 2 618 | 9 598 (thiếu `IX_DailyPrice_Batch`) |

Benchmark chỉ đo cache ấm trên một máy. Không kết luận về chi phí ghi, I/O lạnh hoặc hiệu quả trên cấu hình khác.

# 20. Quản lý chất lượng dữ liệu

* **Nhập liệu:** bảng staging toàn chuỗi; chín lý do loại (`BAD_NUMBER`, `BAD_DATE`, `UNKNOWN_TICKER`, `NOT_TRADING_DAY`, `OHLC_INVALID`, `NEGATIVE_VOLUME`, `BEYOND_OBSERVED`, `CONFLICT_IN_FILE`, `CONFLICT_EXISTING`); chế độ `ABORT` hoặc `SKIP`; cùng SHA-256 bị từ chối (51052).
* **Nguồn gốc:** mỗi giá thuộc một lô; Q25 truy vết một dự báo tới lô cung cấp giá gốc/đích.
* **Phạm vi dataset và thời điểm:** `ObservedThrough`, universe theo thời điểm, trạng thái trưởng thành.
* **Ba loại thiếu** (Q28): chưa quan sát, không kỳ vọng (không thuộc universe), thiếu thật — chỉ loại cuối là lỗ hổng dữ liệu.
* **Hiệu chỉnh giá** cần lý do và được ghi `PriceCorrectionLog` (chỉ thêm).

## Giao diện đối chiếu với SQL Server

React gửi yêu cầu tới FastAPI cục bộ. GET /v1/overview đọc api.vw_Overview. Đối chiếu tổng số giá với COUNT_BIG(*) trên dbo.DailyPrice. Dự báo và hiệu năng dùng chung dbo.fn_PredictionEvaluation qua api.fn_Forecasts và dbo.fn_ModelPerformance. Giữ nguyên ngày đánh giá và dataset khi so sánh. Xem docs/UI_TO_SQL_MAP.md.

Schema api thêm 7 view, 8 hàm trả bảng và 1 thủ tục trên 17 bảng lõi. Hai user WITHOUT LOGIN kế thừa quyền đọc và vận hành. FastAPI dùng EXECUTE AS rồi REVERT. HTTP chưa xác thực, chỉ dùng trên loopback.

POST /v1/imports kiểm tra CSV, tính SHA-256 và ghi staging theo UUID. dbo.usp_ImportDailyPrices quản lý giao dịch. ABORT hoàn tác giá khi lỗi và ghi đợt FAILED riêng. SKIP giữ dòng hợp lệ. Xác minh qua sổ cái và đếm lại giá.

## Lớp workstation (schema app) — ứng dụng quản trị dữ liệu thị trường

Lớp thứ ba bổ sung (không sửa lõi và không sửa schema api): 10 bảng, 12 thủ tục, 3 hàm trả bảng và 14 view trong schema `app`, do `dbo` sở hữu để chuỗi quyền sở hữu cho phép hai user WITHOUT LOGIN làm việc mà không cần quyền trên bảng gốc. Cài đặt theo thứ tự và được chặn bằng extended property `MarketLabWorkstation` (mã 52901).

| Nhóm chức năng | Đối tượng SQL | Màn hình |
|---|---|---|
| Tổng quan vận hành | `app.vw_Dashboard`, `app.vw_SyncStatus`, `app.vw_WorkerStatus`, `app.vw_SyncRun` | Command center, Synchronization |
| Dữ liệu thị trường | `app.fn_MarketInstruments`, `app.fn_PriceHistory`, `app.fn_MarketBreadth` | Market data |
| Thư viện truy vấn (16 câu) | `app.QueryLibrary`, `app.usp_RunLibraryQuery` | Query library |
| Thủ tục / hàm / view | `app.ProcedureInfo`, `app.FunctionInfo`, `app.ViewInfo`, `app.usp_EvaluateFunction`, `app.usp_PreviewView` | Stored procedures, Functions, Reports & views |
| Khám phá CSDL | `app.vw_TableCatalog`, `ColumnCatalog`, `ConstraintCatalog`, `IndexCatalog`, `RelationshipCatalog`, `ObjectCatalog`, `app.usp_BrowseTable` | Database explorer |
| Nhập hai bước | `app.usp_PreviewImport`, `app.ImportPreview` → `dbo.usp_ImportDailyPrices` | Import & export |
| Đồng bộ tự động | `marketlab_api/worker.py`, `app.SyncSettings`, `app.SyncRun`, `app.usp_StartSyncRun`, `app.usp_FinishSyncRun`, `app.usp_Heartbeat` | Synchronization |
| Minh hoạ toàn vẹn và chỉ mục | `app.usp_IntegrityDemo`, `app.usp_IndexDemo` với `SET STATISTICS IO ON` | Integrity & transactions, Index performance |

**Dữ liệu thị trường thật.** Dataset `REAL_MARKET_VN30_EOD` được nạp từ endpoint công khai của VNDIRECT (30 mã VN30, OHLCV ngày, giá không điều chỉnh). Mọi giá trị lưu vào `dbo.DailyPrice` đều lấy từ phản hồi của nhà cung cấp; dòng SQL Server từ chối được `dbo.usp_ImportDailyPrices` ghi vào `dbo.ImportReject` và đếm trong `app.SyncRun`. Quyền phân phối lại **chưa** được xác lập (`RightsStatus = PUBLIC_ENDPOINT_RIGHTS_UNVERIFIED`), nên dataset này không dùng cho mô hình: trigger `tr_ModelRun_Guard` chặn gắn lần chạy mô hình vào dataset `REAL_MARKET`.

**Đồng bộ và khoá.** `app.usp_StartSyncRun` đóng một lần chạy `RUNNING` treo quá 30 phút thành `FAILED` (kèm lý do) rồi mở lần chạy mới; một chỉ mục duy nhất có điều kiện `UX_SyncRun_Active` bảo đảm mỗi dataset chỉ có một lần chạy hoạt động, lần thứ hai bị từ chối với mã 53018. Worker nền đọc `app.vw_SyncStatus` và ghi nhịp tim vào `app.WorkerHeartbeat`, nên trạng thái của nó quan sát được từ SQL Server chứ không chỉ từ tiến trình Python.

**Nhập hai bước.** `POST /v1/workstation/imports/preview` ghi tệp vào `stg.DailyPriceImport`, để `app.usp_PreviewImport` phân loại từng dòng (cùng chín lý do như trên) và trả về token + bản xem trước; **chưa** ghi giá. `POST /v1/workstation/imports/confirm` mới gọi `dbo.usp_ImportDailyPrices`. Token dùng một lần, hết hạn sau 2 giờ, và staging của các bản xem trước hết hạn được dọn tự động.

**Xuất dữ liệu.** `POST /v1/workstation/export` sinh CSV (UTF-8 có BOM), XLSX (openpyxl) hoặc JSON từ chính các thủ tục đọc, nên tệp khớp với màn hình; ô văn bản bắt đầu bằng `=`, `+`, `-`, `@` được vô hiệu hoá để tránh chèn công thức.

# 21. Kiểm thử

Kiểm thử tích hợp trên bản sao sạch. Lần chạy trên SQL Server 17.0.1165.4 Standard Developer Edition (64-bit), commit `2e6799f24cfa+dirty`: **407 bản ghi** — 400 PASS, 1 NOT RUN, 6 NOT APPLICABLE.

| Nhóm | Nội dung | PASS | Khác |
|-------|--------------------------------------------|----|-----------------|
| DEP | triển khai mới / lặp lại, kiểm kê đối tượng | 11 | — |
| INT | ràng buộc, trigger, mã lỗi chính xác | 55 | — |
| EVAL | định nghĩa đánh giá = oracle độc lập | 29 | — |
| PROC | thủ tục, giao dịch, savepoint | 25 | — |
| IMP | nhập liệu, sổ cái, từ chối | 17 | — |
| SEC | vai trò, GRANT/DENY | 16 | — |
| CONC | hai phiên, cô lập, deadlock | 19 | 1 NOT RUN |
| MIG | migration V1→V2 | 15 | — |
| QRY | 30 truy vấn = phép tính độc lập | 37 | — |
| DEMO | các tệp demo SSMS | 13 | — |
| COMPAT | 44 test V1 nguyên văn trên V2 | 42 | 6 NOT APPLICABLE |
| APP | API, quyền và nhập đồng thời | 43 | — |
| E2E | trình duyệt đối chiếu SQL | 22 | — |
| WS | lớp workstation: 16 truy vấn, đồng bộ, khám phá CSDL, nhập hai bước | 48 | — |
| DOCS | tài liệu nhất quán | 8 | — |

Chi tiết từng test (mô tả, kỳ vọng, thực tế, thời điểm UTC, phiên bản engine, SHA): `evidence/final/results.json` và `SUMMARY.md`.

* **Tương thích V1:** 44 test V1 chạy **nguyên văn** trên V2 — 38 PASS không sửa, 6 NOT APPLICABLE có lý do hợp đồng thay đổi và mã lỗi dự kiến, 0 chưa giải thích.
* **NOT RUN / NOT VERIFIED:** CONC-20 (nhiều instance, Availability Group, leo thang khoá dưới tải) — không được tính là đạt.
* **Một lỗi của chính bộ test** được ghi để minh bạch: CONC-16 từng fail một lần vì kết nối lấy từ pool ODBC còn mức cô lập SNAPSHOT của test trước; đã sửa bằng cách mỗi phiên đặt rõ `READ COMMITTED`, chạy lại đạt.

# 22. Trình diễn trực tiếp

![Tổng quan trước nhập, đối chiếu số dòng với bảng gốc trong E2E-01](../evidence/final/e2e_screens/overview.png){ width=15cm }

![Nhập CSV vào sandbox và đối chiếu sổ cái trong E2E-10](../evidence/final/e2e_screens/import_ok.png){ width=15cm }


Năm demo trong SSMS (8–10 phút), mỗi tệp được test tự động chạy và kiểm kết quả (nhóm DEMO: 13/13 PASS): (1) thiết kế và toàn vẹn — tám thao tác sai bị chặn đúng mã lỗi; (2) truy vấn phức tạp — JOIN 4 bảng, GROUP BY + HAVING, truy vấn con tương quan, UNION/UNION ALL, bẫy NULL; (3) thủ tục và giao dịch — savepoint, giao dịch hỏng, ROLLBACK; (4) đúng đắn theo thời điểm — dự báo chưa trưởng thành không bị chấm, điểm NULL; (5) đồng thời — hai cửa sổ thật, phiên B bị chặn và đợi. Kết quả thực tế của demo 1:

```text
Changed database context to 'MarketLabV2_Demo'.
--- 1. OHLC inconsistent (High < Low) through the procedure: expect 51010
    error 51010: OHLCV khong hop le.
--- 2. Date outside the dataset trading calendar (Saturday 2025-01-04): expect 51011
    error 51011: Ngay khong thuoc lich phien cua dataset.
--- 3. Forecast for a stock that was NOT a member of the dataset universe on the origin
    date (DEMO08 joins only on 2025-02-03): expect 51041
    error 51041: Ma khong thuoc universe cua dataset tai ngay goc (point-in-time).
--- 4. A stored forecast cannot be rewritten (append-only): expect 51040
    error 51040: Du bao da luu la bat bien (append-only); khong UPDATE.
--- 5. Overlapping membership interval for the same stock and index: expect 51004
    error 51004: Khoang hieu luc thanh phan chi so bi chong lan.
--- 6. Removing a membership that stored forecasts depend on: expect 51043
    error 51043: Thay doi thanh phan chi so se lam du bao da luu nam ngoai universe.
--- 7. Duplicate primary key, plain engine constraint: expect 2627
    error 2627: Violation of PRIMARY KEY constraint 'PK_TradingDay'. Cannot insert
    duplicate key in object 'dbo.TradingDay'. The duplicate key value is (1,
    2025-01-02).
--- 8. Real research data cannot be labelled as our own synthetic data (CHECK): expect
    547
```

Hướng dẫn: `docs/DEMO_GUIDE.md`; tệp tổng hợp `demo/MASTER_DEMO.sql`.

# 23. Hạn chế và hướng phát triển

**Phạm vi kiểm chứng**

* Một instance, một máy, một phiên bản engine (SQL Server 17.0.1165.4); phiên bản khác **NOT VERIFIED**.
* Dữ liệu mô phỏng; không có kết luận về thị trường thật; không phải khuyến nghị đầu tư.
* Đồng thời: các cuộc đua lặp 8 lần chứng minh *bất biến*, không đo thông lượng; leo thang khoá dưới tải: NOT VERIFIED.
* Benchmark cache ấm, một lần chạy mỗi cấu hình; chi phí ghi của chỉ mục không kết luận.
* Sao lưu và phục hồi không nằm trong lần chạy hồi quy này.
* Bảo mật mức CSDL, chưa có TDE/RLS/Audit. Dự báo đã lưu chỉ được bảo vệ khỏi UPDATE bằng trigger; chống DELETE dựa vào phân quyền, nên chủ sở hữu CSDL (`db_owner`) vẫn xoá được.
* Chuẩn hoá phân tích bằng tay; `DailyPrice` là ngoại lệ BCNF có chủ ý.
* Nâng cấp từ lược đồ 12 bảng cũ chưa kiểm thử; không có downgrade.

**Hướng phát triển:** kiểm thử đa phiên bản; point-in-time restore với log backup; đo I/O lạnh và chi phí ghi; thử tải đồng thời; SQL Server Audit và Row-Level Security; kiểm định thống kê cho so sánh mô hình.

# Phụ lục A — Cách chạy lại

```powershell
sqlcmd -S localhost -E -C -I -b -f 65001 -i v2\sql\all_in_one.sql
uv run --no-project --with pyodbc python v2\tests\run_suite.py
uv run --no-project python v2\scripts\check_v2_publication.py
```

Xem `v2/START_HERE.md`, `v2/docs/TESTING.md`.

# Phụ lục B — Nguồn khái niệm nghiên cứu

Mười kho trong tài khoản `nicholas-atptit` (đọc ở mức khái niệm; SHA đầy đủ và ngày đọc trong `docs/RESEARCH_INTEGRATION_MATRIX.md`). Đây là **tài liệu tham chiếu nội bộ của nhóm nghiên cứu**, không phải trích dẫn học thuật; không có kết quả thực nghiệm nào của chúng được dùng hay xác minh trong báo cáo này.
