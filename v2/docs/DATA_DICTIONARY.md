# DATA_DICTIONARY (sinh tự động từ metadata SQL Server — không sửa tay)

17 bảng, 21 khoá ngoại. Kiểu dữ liệu, NULL, khoá lấy từ `sys.*`; mô tả ngắn ở cột ‘Ghi chú’. Xem thêm `NORMALIZATION_DESIGN.md` (hạt dữ liệu, FD) và `ERROR_CODES.md`.

## dbo.DailyPrice

Giá OHLCV theo (dataset, mã, ngày), mỗi dòng thuộc một lô nhập cùng dataset. Thiếu giá = không có dòng.

| Cột | Kiểu | NULL | Khoá | Ghi chú |
|---|---|---|---|---|
| DatasetId | int | không | PK, FK→ImportBatch.DatasetId, FK→TradingDay.DatasetId |  |
| StockId | int | không | PK, FK→Stock.StockId |  |
| TradeDate | date | không | PK, FK→TradingDay.TradeDate |  |
| OpenPrice | decimal(19,6) | không |  |  |
| HighPrice | decimal(19,6) | không |  |  |
| LowPrice | decimal(19,6) | không |  |  |
| ClosePrice | decimal(19,6) | không |  |  |
| Volume | bigint | không |  |  |
| LoadedAt | datetime2(0) | không |  | Thời điểm nạp (UTC), mặc định `SYSUTCDATETIME()` — chỉ để kiểm toán, không dùng trong đánh giá. |
| BatchId | int | không | FK→ImportBatch.BatchId | Lô nhập cung cấp dòng giá; khoá ngoại ghép (DatasetId, BatchId) bảo đảm cùng dataset. |

- **CHECK:** `CK_DailyPrice_OHLC` `([HighPrice]>=[OpenPrice] AND [HighPrice]>=[ClosePrice] AND [HighPrice]>=[LowPrice] AND [LowPrice]<=[OpenPrice] AND [LowPrice]<=[ClosePrice])`; `CK_DailyPrice_Positive` `([OpenPrice]>(0) AND [HighPrice]>(0) AND [LowPrice]>(0) AND [ClosePrice]>(0))`; `CK_DailyPrice_Volume` `([Volume]>=(0))`
- **Trigger:** `tr_DailyPrice_Scope`

## dbo.Dataset

Một tập dữ liệu có ngữ nghĩa cố định: loại (SYNTHETIC/REAL_PRIVATE), cơ sở giá, đơn vị, `ObservedThrough`, cơ sở điều chỉnh, quyền sử dụng, universe. Bất biến khi đã dùng (51007).

| Cột | Kiểu | NULL | Khoá | Ghi chú |
|---|---|---|---|---|
| DatasetId | int | không | PK |  |
| DatasetCode | varchar(80) | không |  |  |
| MarketId | int | không | FK→Market.MarketId, FK→StockIndex.MarketId |  |
| DataKind | varchar(20) | không |  |  |
| PriceBasis | varchar(40) | không |  |  |
| PriceUnit | nvarchar(100) | không |  |  |
| ObservedThrough | date | không |  | Ngày cuối mà nguồn đã quan sát; dự báo có ngày đích sau mốc này không bao giờ được chấm (BEYOND_OBSERVED). |
| ManifestPath | nvarchar(400) | không |  |  |
| ProvenanceNote | nvarchar(1000) | không |  |  |
| AdjustmentBasis | varchar(12) | không |  | UNKNOWN/UNADJUSTED/ADJUSTED. Mặc định UNKNOWN: không giả định giá đã điều chỉnh. |
| RightsStatus | varchar(40) | không |  | Quyền dữ liệu; CHECK buộc dữ liệu REAL_PRIVATE không bao giờ là SYNTHETIC_OWN. |
| UniverseIndexId | int | có | FK→StockIndex.IndexId | Chỉ số định nghĩa universe kỳ vọng; khoá ngoại ghép (cùng thị trường); đóng băng khi đã có run. |

- **Duy nhất:** `UQ_Dataset_Code`(DatasetCode)
- **CHECK:** `CK_Dataset_Adjustment` `([AdjustmentBasis]='ADJUSTED' OR [AdjustmentBasis]='UNADJUSTED' OR [AdjustmentBasis]='UNKNOWN')`; `CK_Dataset_Basis` `([PriceBasis]='SOURCE_CLOSE')`; `CK_Dataset_Kind` `([DataKind]='REAL_PRIVATE' OR [DataKind]='SYNTHETIC')`; `CK_Dataset_Rights` `([DataKind]='SYNTHETIC' AND [RightsStatus]='SYNTHETIC_OWN' OR [DataKind]='REAL_PRIVATE' AND ([RightsStatus]='AUTHORIZED_PRIVATE_USE' OR [RightsStatus]='WITHHELD_RIGHTS_UNESTABLISHED'))`
- **Trigger:** `tr_Dataset_Guard`

## dbo.ForecastModel

Mô hình dự báo (danh mục).

| Cột | Kiểu | NULL | Khoá | Ghi chú |
|---|---|---|---|---|
| ModelId | int | không | PK |  |
| ModelCode | varchar(70) | không |  |  |
| ModelName | nvarchar(160) | không |  |  |
| MethodNote | nvarchar(500) | không |  |  |

- **Duy nhất:** `UQ_ForecastModel_Code`(ModelCode)

## dbo.ForecastOrigin

Ngày gốc của một run và ngày đích tương ứng (lưu một lần cho mỗi gốc, không lặp theo mã).

| Cột | Kiểu | NULL | Khoá | Ghi chú |
|---|---|---|---|---|
| RunId | int | không | PK, FK→ModelRun.RunId |  |
| OriginDate | date | không | PK |  |
| TargetDate | date | không |  | Ngày đích; phải đúng horizon phiên theo lịch dataset (51002). |

- **CHECK:** `CK_ForecastOrigin_Dates` `([TargetDate]>[OriginDate])`
- **Trigger:** `tr_ForecastOrigin_Eligibility`

## dbo.ImportBatch

Sổ cái nhập liệu: nguồn, SHA-256, bộ đếm, trạng thái OPEN/CLOSED/FAILED, người nhập. Đóng rồi là bất biến, không xoá.

| Cột | Kiểu | NULL | Khoá | Ghi chú |
|---|---|---|---|---|
| BatchId | int | không | PK, IDENTITY |  |
| DatasetId | int | không | FK→Dataset.DatasetId |  |
| SourceKind | varchar(24) | không |  |  |
| SourceLabel | nvarchar(200) | không |  |  |
| SourceSha256 | char(64) | có |  | SHA-256 của tệp nguồn (thường); chỉ mục duy nhất có điều kiện chặn nhập cùng tệp hai lần. |
| RowsReceived | int | không |  |  |
| RowsAccepted | int | không |  |  |
| RowsAlreadyPresent | int | không |  |  |
| RowsRejected | int | không |  |  |
| Status | varchar(6) | không |  |  |
| FailureReason | nvarchar(400) | có |  |  |
| StartedAt | datetime2(0) | không |  |  |
| FinishedAt | datetime2(0) | có |  |  |
| ImportedBy | sysname | không |  | `SUSER_SNAME()` của người nhập. |

- **Duy nhất:** `UQ_ImportBatch_DatasetBatch`(DatasetId, BatchId); `UX_ImportBatch_OpenManual`(DatasetId) có điều kiện; `UX_ImportBatch_Source`(DatasetId, SourceSha256) có điều kiện
- **CHECK:** `CK_ImportBatch_Acc` `([RowsAccepted]>=(0))`; `CK_ImportBatch_Counts` `([Status]<>'CLOSED' OR [RowsReceived]=(([RowsAccepted]+[RowsAlreadyPresent])+[RowsRejected]))`; `CK_ImportBatch_CsvNeedsHash` `([SourceKind]<>'CSV_STAGING' OR [SourceSha256] IS NOT NULL)`; `CK_ImportBatch_Failure` `([Status]='FAILED' AND [FailureReason] IS NOT NULL OR [Status]<>'FAILED' AND [FailureReason] IS NULL)`; `CK_ImportBatch_Finish` `([Status]='OPEN' AND [FinishedAt] IS NULL OR [Status]<>'OPEN' AND [FinishedAt] IS NOT NULL AND [FinishedAt]>=[StartedAt])`; `CK_ImportBatch_Kind` `([SourceKind]='LEGACY_MIGRATION' OR [SourceKind]='MANUAL_ENTRY' OR [SourceKind]='CSV_STAGING' OR [SourceKind]='SYNTHETIC_GENERATOR')`; `CK_ImportBatch_Pres` `([RowsAlreadyPresent]>=(0))`; `CK_ImportBatch_Recv` `([RowsReceived]>=(0))`; `CK_ImportBatch_Rej` `([RowsRejected]>=(0))`; `CK_ImportBatch_Sha` `([SourceSha256] IS NULL OR len([SourceSha256])=(64) AND NOT [SourceSha256] like '%[^0-9a-f]%')`; `CK_ImportBatch_Status` `([Status]='FAILED' OR [Status]='CLOSED' OR [Status]='OPEN')`
- **Trigger:** `tr_ImportBatch_NoDelete`, `tr_ImportBatch_Seal`

## dbo.ImportReject

Chi tiết từng dòng bị từ chối của một lô (lý do + bản ghi thô).

| Cột | Kiểu | NULL | Khoá | Ghi chú |
|---|---|---|---|---|
| BatchId | int | không | PK, FK→ImportBatch.BatchId |  |
| RowNumber | int | không | PK |  |
| ReasonCode | varchar(24) | không |  |  |
| ReasonDetail | nvarchar(400) | có |  |  |
| RawRecord | nvarchar(1000) | không |  |  |

- **CHECK:** `CK_ImportReject_Reason` `([ReasonCode]='CONFLICT_EXISTING' OR [ReasonCode]='CONFLICT_IN_FILE' OR [ReasonCode]='BEYOND_OBSERVED' OR [ReasonCode]='NEGATIVE_VOLUME' OR [ReasonCode]='OHLC_INVALID' OR [ReasonCode]='NOT_TRADING_DAY' OR [ReasonCode]='UNKNOWN_TICKER' OR [ReasonCode]='BAD_DATE' OR [ReasonCode]='BAD_NUMBER')`

## dbo.IndexMembership

Thành viên chỉ số theo **khoảng hiệu lực** `[ValidFrom, ValidTo]` — nền tảng của universe point-in-time; không chồng lấn (trigger 51004).

| Cột | Kiểu | NULL | Khoá | Ghi chú |
|---|---|---|---|---|
| IndexId | int | không | PK, FK→StockIndex.IndexId |  |
| StockId | int | không | PK, FK→Stock.StockId |  |
| ValidFrom | date | không | PK |  |
| ValidTo | date | không |  |  |
| EvidenceNote | nvarchar(500) | không |  |  |

- **CHECK:** `CK_IndexMembership_Dates` `([ValidTo]>=[ValidFrom])`
- **Trigger:** `tr_IndexMembership_Dependents`, `tr_IndexMembership_Overlap`

## dbo.Industry

Ngành (danh mục tham chiếu), có ghi chú bằng chứng. Mã cổ phiếu có thể chưa có ngành (NULL = chưa biết).

| Cột | Kiểu | NULL | Khoá | Ghi chú |
|---|---|---|---|---|
| IndustryId | int | không | PK |  |
| IndustryCode | varchar(30) | không |  |  |
| IndustryName | nvarchar(120) | không |  |  |
| EvidenceNote | nvarchar(400) | không |  |  |

- **Duy nhất:** `UQ_Industry_Code`(IndustryCode)

## dbo.Market

Thị trường (mã, tên, tiền tệ). Gốc của mọi phạm vi 'cùng thị trường'.

| Cột | Kiểu | NULL | Khoá | Ghi chú |
|---|---|---|---|---|
| MarketId | int | không | PK |  |
| MarketCode | varchar(12) | không |  |  |
| MarketName | nvarchar(120) | không |  |  |
| CurrencyCode | char(3) | không |  |  |

- **Duy nhất:** `UQ_Market_Code`(MarketCode)

## dbo.ModelRun

Một lần chạy mô hình trên một dataset: cửa sổ huấn luyện/kiểm định, ngưỡng, lớp đánh giá. Bất biến khi đã có dự báo (51006).

| Cột | Kiểu | NULL | Khoá | Ghi chú |
|---|---|---|---|---|
| RunId | int | không | PK |  |
| RunCode | varchar(100) | không |  |  |
| ModelId | int | không | FK→ForecastModel.ModelId |  |
| DatasetId | int | không | FK→Dataset.DatasetId |  |
| TargetId | int | không | FK→TargetDefinition.TargetId |  |
| TrainStart | date | không |  |  |
| TrainEnd | date | không |  |  |
| ValidationEnd | date | không |  |  |
| SelectedC | decimal(12,6) | có |  |  |
| Threshold | decimal(9,8) | không |  | Ngưỡng nhãn dự đoán: p ≥ ngưỡng ⇒ 1. |
| EvaluationClass | varchar(40) | không |  | SYNTHETIC_TEST hoặc RETROSPECTIVE_OOS; trigger buộc khớp loại dataset (51005). |
| SourceRun | nvarchar(200) | không |  |  |
| CompletedAt | datetime2(0) | có |  |  |

- **Duy nhất:** `UQ_ModelRun_Code`(RunCode)
- **CHECK:** `CK_ModelRun_C` `([SelectedC] IS NULL OR [SelectedC]>(0))`; `CK_ModelRun_Class` `([EvaluationClass]='RETROSPECTIVE_OOS' OR [EvaluationClass]='SYNTHETIC_TEST')`; `CK_ModelRun_Dates` `([TrainStart]<=[TrainEnd] AND [TrainEnd]<[ValidationEnd])`; `CK_ModelRun_Threshold` `([Threshold]>(0) AND [Threshold]<(1))`
- **Trigger:** `tr_ModelRun_Guard`

## dbo.Prediction

Xác suất tăng giá của một mã tại một gốc của một run. Append-only (51040).

| Cột | Kiểu | NULL | Khoá | Ghi chú |
|---|---|---|---|---|
| RunId | int | không | PK, FK→ForecastOrigin.RunId, FK→ModelRun.RunId |  |
| StockId | int | không | PK, FK→Stock.StockId |  |
| OriginDate | date | không | PK, FK→ForecastOrigin.OriginDate |  |
| ProbabilityPositive | decimal(19,16) | không |  | Xác suất đóng cửa ngày đích > đóng cửa ngày gốc; CHECK 0..1. |
| LoadedAt | datetime2(0) | không |  |  |

- **CHECK:** `CK_Prediction_Probability` `([ProbabilityPositive]>=(0) AND [ProbabilityPositive]<=(1))`
- **Trigger:** `tr_Prediction_Eligibility`, `tr_Prediction_Immutable`

## dbo.PriceCorrectionLog

Nhật ký hiệu chỉnh giá (giá trị cũ/mới, lý do, người sửa); chỉ thêm.

| Cột | Kiểu | NULL | Khoá | Ghi chú |
|---|---|---|---|---|
| CorrectionId | int | không | PK, IDENTITY |  |
| DatasetId | int | không | FK→DailyPrice.DatasetId |  |
| StockId | int | không | FK→DailyPrice.StockId |  |
| TradeDate | date | không | FK→DailyPrice.TradeDate |  |
| OldOpen | decimal(19,6) | không |  |  |
| OldHigh | decimal(19,6) | không |  |  |
| OldLow | decimal(19,6) | không |  |  |
| OldClose | decimal(19,6) | không |  |  |
| OldVolume | bigint | không |  |  |
| NewOpen | decimal(19,6) | không |  |  |
| NewHigh | decimal(19,6) | không |  |  |
| NewLow | decimal(19,6) | không |  |  |
| NewClose | decimal(19,6) | không |  |  |
| NewVolume | bigint | không |  |  |
| Reason | nvarchar(400) | không |  |  |
| CorrectedBy | sysname | không |  |  |
| CorrectedAt | datetime2(0) | không |  |  |

- **CHECK:** `CK_PriceCorrection_Changed` `([OldOpen]<>[NewOpen] OR [OldHigh]<>[NewHigh] OR [OldLow]<>[NewLow] OR [OldClose]<>[NewClose] OR [OldVolume]<>[NewVolume])`; `CK_PriceCorrection_Reason` `(len(ltrim(rtrim([Reason])))>(0))`
- **Trigger:** `tr_PriceCorrectionLog_AppendOnly`

## dbo.Stock

Mã cổ phiếu trong một thị trường; `IsSynthetic` đánh dấu mã mô phỏng.

| Cột | Kiểu | NULL | Khoá | Ghi chú |
|---|---|---|---|---|
| StockId | int | không | PK |  |
| MarketId | int | không | FK→Market.MarketId |  |
| Ticker | varchar(20) | không |  |  |
| CompanyName | nvarchar(200) | có |  | NULL = chưa biết (không bịa). |
| IndustryId | int | có | FK→Industry.IndustryId | NULL = chưa biết ngành. |
| IsSynthetic | bit | không |  |  |

- **Duy nhất:** `UQ_Stock_MarketTicker`(MarketId, Ticker)
- **Trigger:** `tr_Stock_Guard`

## dbo.StockIndex

Chỉ số (ví dụ rổ mô phỏng DEMOPIT) thuộc một thị trường.

| Cột | Kiểu | NULL | Khoá | Ghi chú |
|---|---|---|---|---|
| IndexId | int | không | PK |  |
| MarketId | int | không | FK→Market.MarketId |  |
| IndexCode | varchar(20) | không |  |  |
| IndexName | nvarchar(150) | không |  |  |

- **Duy nhất:** `UQ_StockIndex_Code`(MarketId, IndexCode); `UQ_StockIndex_IdMarket`(IndexId, MarketId)
- **Trigger:** `tr_StockIndex_Guard`

## dbo.TargetDefinition

Định nghĩa nhãn: horizon (số phiên), kiểu đầu ra, quy tắc nhãn; bất biến khi đã dùng.

| Cột | Kiểu | NULL | Khoá | Ghi chú |
|---|---|---|---|---|
| TargetId | int | không | PK |  |
| TargetCode | varchar(50) | không |  |  |
| HorizonSessions | int | không |  |  |
| OutputType | varchar(40) | không |  |  |
| LabelRule | varchar(80) | không |  |  |

- **Duy nhất:** `UQ_Target_Definition`(HorizonSessions, OutputType, LabelRule); `UQ_TargetDefinition_Code`(TargetCode)
- **CHECK:** `CK_Target_Horizon` `([HorizonSessions]>(0))`; `CK_Target_Output` `([OutputType]='PROBABILITY_CLOSE_UP')`; `CK_Target_Rule` `([LabelRule]='CLOSE_TARGET_GT_CLOSE_ORIGIN_ELSE_ZERO')`
- **Trigger:** `tr_TargetDefinition_Guard`

## dbo.TradingDay

Lịch phiên **theo dataset**; giá và dự báo phải rơi vào lịch này.

| Cột | Kiểu | NULL | Khoá | Ghi chú |
|---|---|---|---|---|
| DatasetId | int | không | PK, FK→Dataset.DatasetId |  |
| TradeDate | date | không | PK |  |

- **Trigger:** `tr_TradingDay_Guard`

## stg.DailyPriceImport

Bảng staging (chuỗi) cho `usp_ImportDailyPrices`; tạm thời, khoá theo `StageKey`.

| Cột | Kiểu | NULL | Khoá | Ghi chú |
|---|---|---|---|---|
| StageKey | uniqueidentifier | không | PK |  |
| RowNumber | int | không | PK |  |
| Ticker | varchar(40) | có |  |  |
| TradeDate | varchar(30) | có |  |  |
| OpenPrice | varchar(40) | có |  |  |
| HighPrice | varchar(40) | có |  |  |
| LowPrice | varchar(40) | có |  |  |
| ClosePrice | varchar(40) | có |  |  |
| Volume | varchar(40) | có |  |  |
