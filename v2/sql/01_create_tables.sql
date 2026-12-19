-- 01 - Tables (16). Re-runnable: each CREATE is guarded. Layers are marked in comments.
USE [MarketLabV2_Demo];
GO
SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;   -- required by the filtered unique index on ImportBatch
GO
------------------------------------------------------------------ REFERENCE / MASTER DATA
IF OBJECT_ID(N'dbo.Market',N'U') IS NULL
CREATE TABLE dbo.Market(
 MarketId int NOT NULL CONSTRAINT PK_Market PRIMARY KEY,
 MarketCode varchar(12) NOT NULL CONSTRAINT UQ_Market_Code UNIQUE,
 MarketName nvarchar(120) NOT NULL,
 CurrencyCode char(3) NOT NULL
);
IF OBJECT_ID(N'dbo.Industry',N'U') IS NULL
CREATE TABLE dbo.Industry(
 IndustryId int NOT NULL CONSTRAINT PK_Industry PRIMARY KEY,
 IndustryCode varchar(30) NOT NULL CONSTRAINT UQ_Industry_Code UNIQUE,
 IndustryName nvarchar(120) NOT NULL,
 EvidenceNote nvarchar(400) NOT NULL
);
IF OBJECT_ID(N'dbo.Stock',N'U') IS NULL
CREATE TABLE dbo.Stock(
 StockId int NOT NULL CONSTRAINT PK_Stock PRIMARY KEY,
 MarketId int NOT NULL CONSTRAINT FK_Stock_Market REFERENCES dbo.Market(MarketId),
 Ticker varchar(20) NOT NULL,
 CompanyName nvarchar(200) NULL,            -- NULL = unknown (never fabricated)
 IndustryId int NULL CONSTRAINT FK_Stock_Industry REFERENCES dbo.Industry(IndustryId),   -- NULL = unknown
 IsSynthetic bit NOT NULL CONSTRAINT DF_Stock_Synthetic DEFAULT(0),
 CONSTRAINT UQ_Stock_MarketTicker UNIQUE(MarketId,Ticker)   -- ticker identity is scoped to a market
);
IF OBJECT_ID(N'dbo.StockIndex',N'U') IS NULL
CREATE TABLE dbo.StockIndex(
 IndexId int NOT NULL CONSTRAINT PK_StockIndex PRIMARY KEY,
 MarketId int NOT NULL CONSTRAINT FK_StockIndex_Market REFERENCES dbo.Market(MarketId),
 IndexCode varchar(20) NOT NULL,
 IndexName nvarchar(150) NOT NULL,
 CONSTRAINT UQ_StockIndex_Code UNIQUE(MarketId,IndexCode),
 CONSTRAINT UQ_StockIndex_IdMarket UNIQUE(IndexId,MarketId)  -- V2: target of the composite FK from Dataset
);
IF OBJECT_ID(N'dbo.IndexMembership',N'U') IS NULL
CREATE TABLE dbo.IndexMembership(
 IndexId int NOT NULL CONSTRAINT FK_IndexMembership_Index REFERENCES dbo.StockIndex(IndexId),
 StockId int NOT NULL CONSTRAINT FK_IndexMembership_Stock REFERENCES dbo.Stock(StockId),
 ValidFrom date NOT NULL,
 ValidTo date NOT NULL,
 EvidenceNote nvarchar(500) NOT NULL,
 CONSTRAINT PK_IndexMembership PRIMARY KEY(IndexId,StockId,ValidFrom),
 CONSTRAINT CK_IndexMembership_Dates CHECK(ValidTo>=ValidFrom)
);
------------------------------------------------------------------ DATASET + TEMPORAL LAYER
IF OBJECT_ID(N'dbo.Dataset',N'U') IS NULL
CREATE TABLE dbo.Dataset(
 DatasetId int NOT NULL CONSTRAINT PK_Dataset PRIMARY KEY,
 DatasetCode varchar(80) NOT NULL CONSTRAINT UQ_Dataset_Code UNIQUE,
 MarketId int NOT NULL CONSTRAINT FK_Dataset_Market REFERENCES dbo.Market(MarketId),
 DataKind varchar(20) NOT NULL CONSTRAINT CK_Dataset_Kind CHECK(DataKind IN ('SYNTHETIC','REAL_PRIVATE')),
 PriceBasis varchar(40) NOT NULL CONSTRAINT CK_Dataset_Basis CHECK(PriceBasis='SOURCE_CLOSE'),
 PriceUnit nvarchar(100) NOT NULL,
 ObservedThrough date NOT NULL,
 ManifestPath nvarchar(400) NOT NULL,
 ProvenanceNote nvarchar(1000) NOT NULL,
 -- V2 columns (research lessons: adjustment semantics are unknown unless proven; rights must be explicit)
 AdjustmentBasis varchar(12) NOT NULL CONSTRAINT DF_Dataset_Adjustment DEFAULT('UNKNOWN')
   CONSTRAINT CK_Dataset_Adjustment CHECK(AdjustmentBasis IN ('UNKNOWN','UNADJUSTED','ADJUSTED')),
 RightsStatus varchar(40) NOT NULL CONSTRAINT DF_Dataset_Rights DEFAULT('WITHHELD_RIGHTS_UNESTABLISHED'),
 UniverseIndexId int NULL,   -- point-in-time universe: stocks expected in this dataset = members of this index on each date
 CONSTRAINT CK_Dataset_Rights CHECK((DataKind='SYNTHETIC' AND RightsStatus='SYNTHETIC_OWN')
   OR (DataKind='REAL_PRIVATE' AND RightsStatus IN ('WITHHELD_RIGHTS_UNESTABLISHED','AUTHORIZED_PRIVATE_USE'))),
 CONSTRAINT FK_Dataset_UniverseIndex FOREIGN KEY(UniverseIndexId,MarketId) REFERENCES dbo.StockIndex(IndexId,MarketId)  -- same market, declaratively
);
IF OBJECT_ID(N'dbo.TradingDay',N'U') IS NULL
CREATE TABLE dbo.TradingDay(
 DatasetId int NOT NULL CONSTRAINT FK_TradingDay_Dataset REFERENCES dbo.Dataset(DatasetId),
 TradeDate date NOT NULL,
 CONSTRAINT PK_TradingDay PRIMARY KEY(DatasetId,TradeDate)
);
------------------------------------------------------------------ PROVENANCE LAYER (V2)
IF OBJECT_ID(N'dbo.ImportBatch',N'U') IS NULL
CREATE TABLE dbo.ImportBatch(
 BatchId int IDENTITY(1,1) NOT NULL CONSTRAINT PK_ImportBatch PRIMARY KEY,
 DatasetId int NOT NULL CONSTRAINT FK_ImportBatch_Dataset REFERENCES dbo.Dataset(DatasetId),
 SourceKind varchar(24) NOT NULL CONSTRAINT CK_ImportBatch_Kind CHECK(SourceKind IN ('SYNTHETIC_GENERATOR','CSV_STAGING','MANUAL_ENTRY','LEGACY_MIGRATION')),
 SourceLabel nvarchar(200) NOT NULL,
 SourceSha256 char(64) NULL CONSTRAINT CK_ImportBatch_Sha CHECK(SourceSha256 IS NULL OR (LEN(SourceSha256)=64 AND SourceSha256 NOT LIKE '%[^0-9a-f]%')),
 RowsReceived int NOT NULL CONSTRAINT DF_ImportBatch_Recv DEFAULT(0) CONSTRAINT CK_ImportBatch_Recv CHECK(RowsReceived>=0),
 RowsAccepted int NOT NULL CONSTRAINT DF_ImportBatch_Acc DEFAULT(0) CONSTRAINT CK_ImportBatch_Acc CHECK(RowsAccepted>=0),
 RowsAlreadyPresent int NOT NULL CONSTRAINT DF_ImportBatch_Pres DEFAULT(0) CONSTRAINT CK_ImportBatch_Pres CHECK(RowsAlreadyPresent>=0),
 RowsRejected int NOT NULL CONSTRAINT DF_ImportBatch_Rej DEFAULT(0) CONSTRAINT CK_ImportBatch_Rej CHECK(RowsRejected>=0),
 Status varchar(6) NOT NULL CONSTRAINT DF_ImportBatch_Status DEFAULT('OPEN') CONSTRAINT CK_ImportBatch_Status CHECK(Status IN ('OPEN','CLOSED','FAILED')),
 FailureReason nvarchar(400) NULL,
 StartedAt datetime2(0) NOT NULL CONSTRAINT DF_ImportBatch_Start DEFAULT(SYSUTCDATETIME()),
 FinishedAt datetime2(0) NULL,
 ImportedBy sysname NOT NULL CONSTRAINT DF_ImportBatch_By DEFAULT(SUSER_SNAME()),
 CONSTRAINT UQ_ImportBatch_DatasetBatch UNIQUE(DatasetId,BatchId),   -- target of the composite FK from DailyPrice
 CONSTRAINT CK_ImportBatch_Counts CHECK(Status<>'CLOSED' OR RowsReceived=RowsAccepted+RowsAlreadyPresent+RowsRejected),
 CONSTRAINT CK_ImportBatch_Failure CHECK((Status='FAILED' AND FailureReason IS NOT NULL) OR (Status<>'FAILED' AND FailureReason IS NULL)),
 CONSTRAINT CK_ImportBatch_Finish CHECK((Status='OPEN' AND FinishedAt IS NULL) OR (Status<>'OPEN' AND FinishedAt IS NOT NULL AND FinishedAt>=StartedAt)),
 CONSTRAINT CK_ImportBatch_CsvNeedsHash CHECK(SourceKind<>'CSV_STAGING' OR SourceSha256 IS NOT NULL)
);
-- The same source file (same checksum) cannot be imported twice into one dataset unless the earlier attempt FAILED.
IF NOT EXISTS(SELECT 1 FROM sys.indexes WHERE object_id=OBJECT_ID(N'dbo.ImportBatch') AND name=N'UX_ImportBatch_Source')
 CREATE UNIQUE INDEX UX_ImportBatch_Source ON dbo.ImportBatch(DatasetId,SourceSha256) WHERE SourceSha256 IS NOT NULL AND Status<>'FAILED';
-- At most one standing OPEN manual-entry batch per dataset: makes get-or-create in usp_InsertDailyPrice race-safe.
IF NOT EXISTS(SELECT 1 FROM sys.indexes WHERE object_id=OBJECT_ID(N'dbo.ImportBatch') AND name=N'UX_ImportBatch_OpenManual')
 CREATE UNIQUE INDEX UX_ImportBatch_OpenManual ON dbo.ImportBatch(DatasetId) WHERE SourceKind='MANUAL_ENTRY' AND Status='OPEN';
IF OBJECT_ID(N'dbo.ImportReject',N'U') IS NULL
CREATE TABLE dbo.ImportReject(
 BatchId int NOT NULL CONSTRAINT FK_ImportReject_Batch REFERENCES dbo.ImportBatch(BatchId),
 RowNumber int NOT NULL,
 ReasonCode varchar(24) NOT NULL CONSTRAINT CK_ImportReject_Reason CHECK(ReasonCode IN
   ('BAD_NUMBER','BAD_DATE','UNKNOWN_TICKER','NOT_TRADING_DAY','OHLC_INVALID','NEGATIVE_VOLUME','BEYOND_OBSERVED','CONFLICT_IN_FILE','CONFLICT_EXISTING')),
 ReasonDetail nvarchar(400) NULL,
 RawRecord nvarchar(1000) NOT NULL,
 CONSTRAINT PK_ImportReject PRIMARY KEY(BatchId,RowNumber)
);
------------------------------------------------------------------ MARKET OBSERVATIONS
IF OBJECT_ID(N'dbo.DailyPrice',N'U') IS NULL
CREATE TABLE dbo.DailyPrice(
 DatasetId int NOT NULL,
 StockId int NOT NULL CONSTRAINT FK_DailyPrice_Stock REFERENCES dbo.Stock(StockId),
 TradeDate date NOT NULL,
 OpenPrice decimal(19,6) NOT NULL,
 HighPrice decimal(19,6) NOT NULL,
 LowPrice decimal(19,6) NOT NULL,
 ClosePrice decimal(19,6) NOT NULL,
 Volume bigint NOT NULL,
 LoadedAt datetime2(0) NOT NULL CONSTRAINT DF_DailyPrice_LoadedAt DEFAULT(SYSUTCDATETIME()),
 BatchId int NOT NULL,       -- V2: provenance, same dataset enforced by the composite FK below
 CONSTRAINT PK_DailyPrice PRIMARY KEY(DatasetId,StockId,TradeDate),
 CONSTRAINT FK_DailyPrice_TradingDay FOREIGN KEY(DatasetId,TradeDate) REFERENCES dbo.TradingDay(DatasetId,TradeDate),
 CONSTRAINT FK_DailyPrice_Batch FOREIGN KEY(DatasetId,BatchId) REFERENCES dbo.ImportBatch(DatasetId,BatchId),
 CONSTRAINT CK_DailyPrice_Positive CHECK(OpenPrice>0 AND HighPrice>0 AND LowPrice>0 AND ClosePrice>0),
 CONSTRAINT CK_DailyPrice_OHLC CHECK(HighPrice>=OpenPrice AND HighPrice>=ClosePrice AND HighPrice>=LowPrice AND LowPrice<=OpenPrice AND LowPrice<=ClosePrice),
 CONSTRAINT CK_DailyPrice_Volume CHECK(Volume>=0)
);
IF OBJECT_ID(N'dbo.PriceCorrectionLog',N'U') IS NULL
CREATE TABLE dbo.PriceCorrectionLog(
 CorrectionId int IDENTITY(1,1) NOT NULL CONSTRAINT PK_PriceCorrectionLog PRIMARY KEY,
 DatasetId int NOT NULL, StockId int NOT NULL, TradeDate date NOT NULL,
 OldOpen decimal(19,6) NOT NULL, OldHigh decimal(19,6) NOT NULL, OldLow decimal(19,6) NOT NULL, OldClose decimal(19,6) NOT NULL, OldVolume bigint NOT NULL,
 NewOpen decimal(19,6) NOT NULL, NewHigh decimal(19,6) NOT NULL, NewLow decimal(19,6) NOT NULL, NewClose decimal(19,6) NOT NULL, NewVolume bigint NOT NULL,
 Reason nvarchar(400) NOT NULL CONSTRAINT CK_PriceCorrection_Reason CHECK(LEN(LTRIM(RTRIM(Reason)))>0),
 CorrectedBy sysname NOT NULL CONSTRAINT DF_PriceCorrection_By DEFAULT(SUSER_SNAME()),
 CorrectedAt datetime2(0) NOT NULL CONSTRAINT DF_PriceCorrection_At DEFAULT(SYSUTCDATETIME()),
 CONSTRAINT FK_PriceCorrection_Price FOREIGN KEY(DatasetId,StockId,TradeDate) REFERENCES dbo.DailyPrice(DatasetId,StockId,TradeDate),
 CONSTRAINT CK_PriceCorrection_Changed CHECK(OldOpen<>NewOpen OR OldHigh<>NewHigh OR OldLow<>NewLow OR OldClose<>NewClose OR OldVolume<>NewVolume)
);
------------------------------------------------------------------ RESEARCH CONFIGURATION + PREDICTIONS
IF OBJECT_ID(N'dbo.ForecastModel',N'U') IS NULL
CREATE TABLE dbo.ForecastModel(
 ModelId int NOT NULL CONSTRAINT PK_ForecastModel PRIMARY KEY,
 ModelCode varchar(70) NOT NULL CONSTRAINT UQ_ForecastModel_Code UNIQUE,
 ModelName nvarchar(160) NOT NULL,
 MethodNote nvarchar(500) NOT NULL
);
IF OBJECT_ID(N'dbo.TargetDefinition',N'U') IS NULL
CREATE TABLE dbo.TargetDefinition(
 TargetId int NOT NULL CONSTRAINT PK_TargetDefinition PRIMARY KEY,
 TargetCode varchar(50) NOT NULL CONSTRAINT UQ_TargetDefinition_Code UNIQUE,
 HorizonSessions int NOT NULL CONSTRAINT CK_Target_Horizon CHECK(HorizonSessions>0),
 OutputType varchar(40) NOT NULL CONSTRAINT CK_Target_Output CHECK(OutputType='PROBABILITY_CLOSE_UP'),
 LabelRule varchar(80) NOT NULL CONSTRAINT CK_Target_Rule CHECK(LabelRule='CLOSE_TARGET_GT_CLOSE_ORIGIN_ELSE_ZERO'),
 CONSTRAINT UQ_Target_Definition UNIQUE(HorizonSessions,OutputType,LabelRule)
);
IF OBJECT_ID(N'dbo.ModelRun',N'U') IS NULL
CREATE TABLE dbo.ModelRun(
 RunId int NOT NULL CONSTRAINT PK_ModelRun PRIMARY KEY,
 RunCode varchar(100) NOT NULL CONSTRAINT UQ_ModelRun_Code UNIQUE,
 ModelId int NOT NULL CONSTRAINT FK_ModelRun_Model REFERENCES dbo.ForecastModel(ModelId),
 DatasetId int NOT NULL CONSTRAINT FK_ModelRun_Dataset REFERENCES dbo.Dataset(DatasetId),
 TargetId int NOT NULL CONSTRAINT FK_ModelRun_Target REFERENCES dbo.TargetDefinition(TargetId),
 TrainStart date NOT NULL,
 TrainEnd date NOT NULL,
 ValidationEnd date NOT NULL,
 SelectedC decimal(12,6) NULL,
 Threshold decimal(9,8) NOT NULL CONSTRAINT DF_ModelRun_Threshold DEFAULT(0.5),
 EvaluationClass varchar(40) NOT NULL CONSTRAINT CK_ModelRun_Class CHECK(EvaluationClass IN ('SYNTHETIC_TEST','RETROSPECTIVE_OOS')),
 SourceRun nvarchar(200) NOT NULL,
 CompletedAt datetime2(0) NULL,
 CONSTRAINT CK_ModelRun_Dates CHECK(TrainStart<=TrainEnd AND TrainEnd<ValidationEnd),
 CONSTRAINT CK_ModelRun_Threshold CHECK(Threshold>0 AND Threshold<1),
 CONSTRAINT CK_ModelRun_C CHECK(SelectedC IS NULL OR SelectedC>0)
);
-- (RunId,OriginDate) -> TargetDate: stored once per origin, not once per stock (2NF).
IF OBJECT_ID(N'dbo.ForecastOrigin',N'U') IS NULL
CREATE TABLE dbo.ForecastOrigin(
 RunId int NOT NULL CONSTRAINT FK_ForecastOrigin_Run REFERENCES dbo.ModelRun(RunId),
 OriginDate date NOT NULL,
 TargetDate date NOT NULL,
 CONSTRAINT PK_ForecastOrigin PRIMARY KEY(RunId,OriginDate),
 CONSTRAINT CK_ForecastOrigin_Dates CHECK(TargetDate>OriginDate)
);
IF OBJECT_ID(N'dbo.Prediction',N'U') IS NULL
CREATE TABLE dbo.Prediction(
 RunId int NOT NULL CONSTRAINT FK_Prediction_Run REFERENCES dbo.ModelRun(RunId),
 StockId int NOT NULL CONSTRAINT FK_Prediction_Stock REFERENCES dbo.Stock(StockId),
 OriginDate date NOT NULL,
 ProbabilityPositive decimal(19,16) NOT NULL,
 LoadedAt datetime2(0) NOT NULL CONSTRAINT DF_Prediction_LoadedAt DEFAULT(SYSUTCDATETIME()),
 CONSTRAINT PK_Prediction PRIMARY KEY(RunId,StockId,OriginDate),
 CONSTRAINT FK_Prediction_ForecastOrigin FOREIGN KEY(RunId,OriginDate) REFERENCES dbo.ForecastOrigin(RunId,OriginDate),
 CONSTRAINT CK_Prediction_Probability CHECK(ProbabilityPositive BETWEEN 0 AND 1)
);
GO
-- Staging area for imports (transient, caller-keyed). Strings on purpose: bad input must be rejected, not crash the load.
IF SCHEMA_ID(N'stg') IS NULL EXEC(N'CREATE SCHEMA stg');
GO
IF OBJECT_ID(N'stg.DailyPriceImport',N'U') IS NULL
CREATE TABLE stg.DailyPriceImport(
 StageKey uniqueidentifier NOT NULL,
 RowNumber int NOT NULL,
 Ticker varchar(40) NULL,
 TradeDate varchar(30) NULL,
 OpenPrice varchar(40) NULL, HighPrice varchar(40) NULL, LowPrice varchar(40) NULL, ClosePrice varchar(40) NULL, Volume varchar(40) NULL,
 CONSTRAINT PK_DailyPriceImport PRIMARY KEY(StageKey,RowNumber)
);
GO
