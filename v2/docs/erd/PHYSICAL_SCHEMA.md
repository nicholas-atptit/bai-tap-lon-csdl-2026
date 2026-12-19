# PHYSICAL_SCHEMA (generated from SQL Server metadata — do not edit)

17 tables, 21 foreign keys, 31 CHECK constraints, 15 triggers, 7 non-key indexes.

## dbo.DailyPrice

| Column | Type | Null | Key |
|---|---|---|---|
| DatasetId | int | NOT NULL | PK |
| StockId | int | NOT NULL | PK |
| TradeDate | date | NOT NULL | PK |
| OpenPrice | decimal(19,6) | NOT NULL |  |
| HighPrice | decimal(19,6) | NOT NULL |  |
| LowPrice | decimal(19,6) | NOT NULL |  |
| ClosePrice | decimal(19,6) | NOT NULL |  |
| Volume | bigint | NOT NULL |  |
| LoadedAt | datetime2(0) | NOT NULL |  |
| BatchId | int | NOT NULL |  |

Foreign keys: `FK_DailyPrice_Batch` (DatasetId, BatchId) → dbo.ImportBatch(DatasetId, BatchId); `FK_DailyPrice_Stock` (StockId) → dbo.Stock(StockId); `FK_DailyPrice_TradingDay` (DatasetId, TradeDate) → dbo.TradingDay(DatasetId, TradeDate)

Indexes: `IX_DailyPrice_Batch` (DatasetId, BatchId); `IX_DailyPrice_Date` (DatasetId, TradeDate, StockId) INCLUDE (ClosePrice, Volume)

CHECK: `CK_DailyPrice_OHLC`, `CK_DailyPrice_Positive`, `CK_DailyPrice_Volume`

Triggers: `tr_DailyPrice_Scope`

## dbo.Dataset

| Column | Type | Null | Key |
|---|---|---|---|
| DatasetId | int | NOT NULL | PK |
| DatasetCode | varchar(80) | NOT NULL |  |
| MarketId | int | NOT NULL |  |
| DataKind | varchar(20) | NOT NULL |  |
| PriceBasis | varchar(40) | NOT NULL |  |
| PriceUnit | nvarchar(100) | NOT NULL |  |
| ObservedThrough | date | NOT NULL |  |
| ManifestPath | nvarchar(400) | NOT NULL |  |
| ProvenanceNote | nvarchar(1000) | NOT NULL |  |
| AdjustmentBasis | varchar(12) | NOT NULL |  |
| RightsStatus | varchar(40) | NOT NULL |  |
| UniverseIndexId | int | NULL |  |

Foreign keys: `FK_Dataset_Market` (MarketId) → dbo.Market(MarketId); `FK_Dataset_UniverseIndex` (UniverseIndexId, MarketId) → dbo.StockIndex(IndexId, MarketId)

Unique: `UQ_Dataset_Code` (DatasetCode)

CHECK: `CK_Dataset_Adjustment`, `CK_Dataset_Basis`, `CK_Dataset_Kind`, `CK_Dataset_Rights`

Triggers: `tr_Dataset_Guard`

## dbo.ForecastModel

| Column | Type | Null | Key |
|---|---|---|---|
| ModelId | int | NOT NULL | PK |
| ModelCode | varchar(70) | NOT NULL |  |
| ModelName | nvarchar(160) | NOT NULL |  |
| MethodNote | nvarchar(500) | NOT NULL |  |

Unique: `UQ_ForecastModel_Code` (ModelCode)

## dbo.ForecastOrigin

| Column | Type | Null | Key |
|---|---|---|---|
| RunId | int | NOT NULL | PK |
| OriginDate | date | NOT NULL | PK |
| TargetDate | date | NOT NULL |  |

Foreign keys: `FK_ForecastOrigin_Run` (RunId) → dbo.ModelRun(RunId)

CHECK: `CK_ForecastOrigin_Dates`

Triggers: `tr_ForecastOrigin_Eligibility`

## dbo.ImportBatch

| Column | Type | Null | Key |
|---|---|---|---|
| BatchId | int | NOT NULL | PK IDENTITY |
| DatasetId | int | NOT NULL |  |
| SourceKind | varchar(24) | NOT NULL |  |
| SourceLabel | nvarchar(200) | NOT NULL |  |
| SourceSha256 | char(64) | NULL |  |
| RowsReceived | int | NOT NULL |  |
| RowsAccepted | int | NOT NULL |  |
| RowsAlreadyPresent | int | NOT NULL |  |
| RowsRejected | int | NOT NULL |  |
| Status | varchar(6) | NOT NULL |  |
| FailureReason | nvarchar(400) | NULL |  |
| StartedAt | datetime2(0) | NOT NULL |  |
| FinishedAt | datetime2(0) | NULL |  |
| ImportedBy | sysname | NOT NULL |  |

Foreign keys: `FK_ImportBatch_Dataset` (DatasetId) → dbo.Dataset(DatasetId)

Unique: `UQ_ImportBatch_DatasetBatch` (DatasetId, BatchId); `UX_ImportBatch_OpenManual` (DatasetId) filtered; `UX_ImportBatch_Source` (DatasetId, SourceSha256) filtered

Indexes: `UX_ImportBatch_OpenManual` (DatasetId) WHERE ([SourceKind]='MANUAL_ENTRY' AND [Status]='OPEN'); `UX_ImportBatch_Source` (DatasetId, SourceSha256) WHERE ([SourceSha256] IS NOT NULL AND [Status]<>'FAILED')

CHECK: `CK_ImportBatch_Acc`, `CK_ImportBatch_Counts`, `CK_ImportBatch_CsvNeedsHash`, `CK_ImportBatch_Failure`, `CK_ImportBatch_Finish`, `CK_ImportBatch_Kind`, `CK_ImportBatch_Pres`, `CK_ImportBatch_Recv`, `CK_ImportBatch_Rej`, `CK_ImportBatch_Sha`, `CK_ImportBatch_Status`

Triggers: `tr_ImportBatch_NoDelete`, `tr_ImportBatch_Seal`

## dbo.ImportReject

| Column | Type | Null | Key |
|---|---|---|---|
| BatchId | int | NOT NULL | PK |
| RowNumber | int | NOT NULL | PK |
| ReasonCode | varchar(24) | NOT NULL |  |
| ReasonDetail | nvarchar(400) | NULL |  |
| RawRecord | nvarchar(1000) | NOT NULL |  |

Foreign keys: `FK_ImportReject_Batch` (BatchId) → dbo.ImportBatch(BatchId)

CHECK: `CK_ImportReject_Reason`

## dbo.IndexMembership

| Column | Type | Null | Key |
|---|---|---|---|
| IndexId | int | NOT NULL | PK |
| StockId | int | NOT NULL | PK |
| ValidFrom | date | NOT NULL | PK |
| ValidTo | date | NOT NULL |  |
| EvidenceNote | nvarchar(500) | NOT NULL |  |

Foreign keys: `FK_IndexMembership_Index` (IndexId) → dbo.StockIndex(IndexId); `FK_IndexMembership_Stock` (StockId) → dbo.Stock(StockId)

Indexes: `IX_IndexMembership_Stock` (StockId, ValidFrom) INCLUDE (IndexId, ValidTo)

CHECK: `CK_IndexMembership_Dates`

Triggers: `tr_IndexMembership_Dependents`, `tr_IndexMembership_Overlap`

## dbo.Industry

| Column | Type | Null | Key |
|---|---|---|---|
| IndustryId | int | NOT NULL | PK |
| IndustryCode | varchar(30) | NOT NULL |  |
| IndustryName | nvarchar(120) | NOT NULL |  |
| EvidenceNote | nvarchar(400) | NOT NULL |  |

Unique: `UQ_Industry_Code` (IndustryCode)

## dbo.Market

| Column | Type | Null | Key |
|---|---|---|---|
| MarketId | int | NOT NULL | PK |
| MarketCode | varchar(12) | NOT NULL |  |
| MarketName | nvarchar(120) | NOT NULL |  |
| CurrencyCode | char(3) | NOT NULL |  |

Unique: `UQ_Market_Code` (MarketCode)

## dbo.ModelRun

| Column | Type | Null | Key |
|---|---|---|---|
| RunId | int | NOT NULL | PK |
| RunCode | varchar(100) | NOT NULL |  |
| ModelId | int | NOT NULL |  |
| DatasetId | int | NOT NULL |  |
| TargetId | int | NOT NULL |  |
| TrainStart | date | NOT NULL |  |
| TrainEnd | date | NOT NULL |  |
| ValidationEnd | date | NOT NULL |  |
| SelectedC | decimal(12,6) | NULL |  |
| Threshold | decimal(9,8) | NOT NULL |  |
| EvaluationClass | varchar(40) | NOT NULL |  |
| SourceRun | nvarchar(200) | NOT NULL |  |
| CompletedAt | datetime2(0) | NULL |  |

Foreign keys: `FK_ModelRun_Dataset` (DatasetId) → dbo.Dataset(DatasetId); `FK_ModelRun_Model` (ModelId) → dbo.ForecastModel(ModelId); `FK_ModelRun_Target` (TargetId) → dbo.TargetDefinition(TargetId)

Unique: `UQ_ModelRun_Code` (RunCode)

Indexes: `IX_ModelRun_Model` (ModelId, DatasetId, TargetId)

CHECK: `CK_ModelRun_C`, `CK_ModelRun_Class`, `CK_ModelRun_Dates`, `CK_ModelRun_Threshold`

Triggers: `tr_ModelRun_Guard`

## dbo.Prediction

| Column | Type | Null | Key |
|---|---|---|---|
| RunId | int | NOT NULL | PK |
| StockId | int | NOT NULL | PK |
| OriginDate | date | NOT NULL | PK |
| ProbabilityPositive | decimal(19,16) | NOT NULL |  |
| LoadedAt | datetime2(0) | NOT NULL |  |

Foreign keys: `FK_Prediction_ForecastOrigin` (RunId, OriginDate) → dbo.ForecastOrigin(RunId, OriginDate); `FK_Prediction_Run` (RunId) → dbo.ModelRun(RunId); `FK_Prediction_Stock` (StockId) → dbo.Stock(StockId)

Indexes: `IX_Prediction_Date` (OriginDate, RunId, StockId) INCLUDE (ProbabilityPositive)

CHECK: `CK_Prediction_Probability`

Triggers: `tr_Prediction_Eligibility`, `tr_Prediction_Immutable`

## dbo.PriceCorrectionLog

| Column | Type | Null | Key |
|---|---|---|---|
| CorrectionId | int | NOT NULL | PK IDENTITY |
| DatasetId | int | NOT NULL |  |
| StockId | int | NOT NULL |  |
| TradeDate | date | NOT NULL |  |
| OldOpen | decimal(19,6) | NOT NULL |  |
| OldHigh | decimal(19,6) | NOT NULL |  |
| OldLow | decimal(19,6) | NOT NULL |  |
| OldClose | decimal(19,6) | NOT NULL |  |
| OldVolume | bigint | NOT NULL |  |
| NewOpen | decimal(19,6) | NOT NULL |  |
| NewHigh | decimal(19,6) | NOT NULL |  |
| NewLow | decimal(19,6) | NOT NULL |  |
| NewClose | decimal(19,6) | NOT NULL |  |
| NewVolume | bigint | NOT NULL |  |
| Reason | nvarchar(400) | NOT NULL |  |
| CorrectedBy | sysname | NOT NULL |  |
| CorrectedAt | datetime2(0) | NOT NULL |  |

Foreign keys: `FK_PriceCorrection_Price` (DatasetId, StockId, TradeDate) → dbo.DailyPrice(DatasetId, StockId, TradeDate)

CHECK: `CK_PriceCorrection_Changed`, `CK_PriceCorrection_Reason`

Triggers: `tr_PriceCorrectionLog_AppendOnly`

## dbo.Stock

| Column | Type | Null | Key |
|---|---|---|---|
| StockId | int | NOT NULL | PK |
| MarketId | int | NOT NULL |  |
| Ticker | varchar(20) | NOT NULL |  |
| CompanyName | nvarchar(200) | NULL |  |
| IndustryId | int | NULL |  |
| IsSynthetic | bit | NOT NULL |  |

Foreign keys: `FK_Stock_Industry` (IndustryId) → dbo.Industry(IndustryId); `FK_Stock_Market` (MarketId) → dbo.Market(MarketId)

Unique: `UQ_Stock_MarketTicker` (MarketId, Ticker)

Triggers: `tr_Stock_Guard`

## dbo.StockIndex

| Column | Type | Null | Key |
|---|---|---|---|
| IndexId | int | NOT NULL | PK |
| MarketId | int | NOT NULL |  |
| IndexCode | varchar(20) | NOT NULL |  |
| IndexName | nvarchar(150) | NOT NULL |  |

Foreign keys: `FK_StockIndex_Market` (MarketId) → dbo.Market(MarketId)

Unique: `UQ_StockIndex_Code` (MarketId, IndexCode); `UQ_StockIndex_IdMarket` (IndexId, MarketId)

Triggers: `tr_StockIndex_Guard`

## dbo.TargetDefinition

| Column | Type | Null | Key |
|---|---|---|---|
| TargetId | int | NOT NULL | PK |
| TargetCode | varchar(50) | NOT NULL |  |
| HorizonSessions | int | NOT NULL |  |
| OutputType | varchar(40) | NOT NULL |  |
| LabelRule | varchar(80) | NOT NULL |  |

Unique: `UQ_Target_Definition` (HorizonSessions, OutputType, LabelRule); `UQ_TargetDefinition_Code` (TargetCode)

CHECK: `CK_Target_Horizon`, `CK_Target_Output`, `CK_Target_Rule`

Triggers: `tr_TargetDefinition_Guard`

## dbo.TradingDay

| Column | Type | Null | Key |
|---|---|---|---|
| DatasetId | int | NOT NULL | PK |
| TradeDate | date | NOT NULL | PK |

Foreign keys: `FK_TradingDay_Dataset` (DatasetId) → dbo.Dataset(DatasetId)

Triggers: `tr_TradingDay_Guard`

## stg.DailyPriceImport

| Column | Type | Null | Key |
|---|---|---|---|
| StageKey | uniqueidentifier | NOT NULL | PK |
| RowNumber | int | NOT NULL | PK |
| Ticker | varchar(40) | NULL |  |
| TradeDate | varchar(30) | NULL |  |
| OpenPrice | varchar(40) | NULL |  |
| HighPrice | varchar(40) | NULL |  |
| LowPrice | varchar(40) | NULL |  |
| ClosePrice | varchar(40) | NULL |  |
| Volume | varchar(40) | NULL |  |
