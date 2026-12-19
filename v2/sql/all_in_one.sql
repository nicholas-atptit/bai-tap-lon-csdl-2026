-- FILE: 00_create_database.sql
-- MarketLab VN30 V2 (Research-Informed RDBMS for Equity Market Data and Forecast Evaluation)
-- Student: Luong Minh Quan - B24DCKD070 - PTIT. Synthetic demonstration data only.
-- Safe to re-run: never DROPs, never resets, refuses to adopt an unrelated or V1 database.
-- Verified engine: SQL Server 2025 (17.0) Developer. Older-engine compatibility is NOT VERIFIED.
USE master;
GO
SET NOCOUNT ON;
IF DB_ID(N'MarketLabV2_Demo') IS NULL
    EXEC(N'CREATE DATABASE [MarketLabV2_Demo]');
GO
USE [MarketLabV2_Demo];
GO
-- Guard 1: a populated database that is not MarketLab 2.0 is never adopted (SET NOEXEC skips every later batch).
IF EXISTS(SELECT 1 FROM sys.tables WHERE is_ms_shipped=0)
   AND NOT EXISTS(SELECT 1 FROM sys.extended_properties WHERE class=0 AND name=N'MarketLabSchema' AND CONVERT(nvarchar(50),value)=N'2.0')
BEGIN
    IF EXISTS(SELECT 1 FROM sys.extended_properties WHERE class=0 AND name=N'MarketLabSchema' AND CONVERT(nvarchar(50),value)=N'1.0')
        RAISERROR(N'Database la MarketLab 1.0. Khong trien khai de len; chay v2/migrations/V1_to_V2.sql.',16,1);
    ELSE
        RAISERROR(N'Database co san khong thuoc MarketLab 2.0. Dung trien khai, khong dung database nay.',16,1);
    SET NOEXEC ON;
END;
GO
-- Identity marker (set first) and completion marker (set last). A half-deployed database is detectable.
IF NOT EXISTS(SELECT 1 FROM sys.extended_properties WHERE class=0 AND name=N'MarketLabSchema')
    EXEC sys.sp_addextendedproperty @name=N'MarketLabSchema',@value=N'2.0';
IF NOT EXISTS(SELECT 1 FROM sys.extended_properties WHERE class=0 AND name=N'MarketLabDeployState')
    EXEC sys.sp_addextendedproperty @name=N'MarketLabDeployState',@value=N'IN_PROGRESS';
ELSE
    EXEC sys.sp_updateextendedproperty @name=N'MarketLabDeployState',@value=N'IN_PROGRESS';
GO

-- FILE: 01_create_tables.sql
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

-- FILE: 02_constraints_indexes.sql
-- 02 - Cross-table / temporal rules (triggers) and indexes.
-- Why triggers: CHECK constraints see only the current row, so they cannot express
-- "this price's stock belongs to the dataset's market" or "this target date is exactly N sessions after the origin".
-- Every trigger below is SET-BASED (works for 1 or many rows) and written with CREATE OR ALTER (re-runnable).
-- Error numbers 51001-51047 are listed in v2/docs/ERROR_CODES.md.
USE [MarketLabV2_Demo];
GO
-- Run configuration is frozen as soon as forecasts exist; run kind must match dataset kind.
CREATE OR ALTER TRIGGER dbo.tr_ModelRun_Guard ON dbo.ModelRun AFTER INSERT,UPDATE AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(SELECT 1 FROM inserted i JOIN dbo.Dataset d ON d.DatasetId=i.DatasetId
  WHERE (d.DataKind='SYNTHETIC' AND i.EvaluationClass<>'SYNTHETIC_TEST') OR (d.DataKind='REAL_PRIVATE' AND i.EvaluationClass<>'RETROSPECTIVE_OOS'))
  THROW 51005,N'Loai model run khong khop dataset.',1;
 IF EXISTS(SELECT 1 FROM inserted i JOIN deleted o ON o.RunId=i.RunId WHERE EXISTS(SELECT 1 FROM dbo.ForecastOrigin p WHERE p.RunId=i.RunId)
  AND EXISTS(SELECT i.RunCode,i.ModelId,i.DatasetId,i.TargetId,i.TrainStart,i.TrainEnd,i.ValidationEnd,i.SelectedC,i.Threshold,i.EvaluationClass,i.SourceRun,i.CompletedAt
             EXCEPT SELECT o.RunCode,o.ModelId,o.DatasetId,o.TargetId,o.TrainStart,o.TrainEnd,o.ValidationEnd,o.SelectedC,o.Threshold,o.EvaluationClass,o.SourceRun,o.CompletedAt))
  THROW 51006,N'Run da co du bao la bat bien; tao run moi.',1;
END;
GO
-- Dataset semantics are frozen once prices or runs depend on them. RightsStatus is a governance state and stays editable.
CREATE OR ALTER TRIGGER dbo.tr_Dataset_Guard ON dbo.Dataset AFTER UPDATE AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(SELECT 1 FROM inserted i JOIN deleted o ON o.DatasetId=i.DatasetId
  WHERE (EXISTS(SELECT 1 FROM dbo.DailyPrice p WHERE p.DatasetId=i.DatasetId) OR EXISTS(SELECT 1 FROM dbo.ModelRun r WHERE r.DatasetId=i.DatasetId))
  AND EXISTS(SELECT i.DatasetCode,i.MarketId,i.DataKind,i.PriceBasis,i.PriceUnit,i.ObservedThrough,i.AdjustmentBasis
             EXCEPT SELECT o.DatasetCode,o.MarketId,o.DataKind,o.PriceBasis,o.PriceUnit,o.ObservedThrough,o.AdjustmentBasis))
  THROW 51007,N'Ngu nghia dataset da su dung la bat bien; tao dataset moi.',1;
 -- The universe definition decides which stocks may be forecast; it is frozen once a run exists.
 IF EXISTS(SELECT 1 FROM inserted i JOIN deleted o ON o.DatasetId=i.DatasetId
  WHERE EXISTS(SELECT 1 FROM dbo.ModelRun r WHERE r.DatasetId=i.DatasetId)
  AND EXISTS(SELECT i.UniverseIndexId EXCEPT SELECT o.UniverseIndexId))
  THROW 51007,N'Universe cua dataset da co run la bat bien.',1;
END;
GO
CREATE OR ALTER TRIGGER dbo.tr_Stock_Guard ON dbo.Stock AFTER UPDATE AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(SELECT 1 FROM inserted i JOIN deleted o ON o.StockId=i.StockId WHERE (i.MarketId<>o.MarketId OR i.IsSynthetic<>o.IsSynthetic)
  AND (EXISTS(SELECT 1 FROM dbo.DailyPrice p WHERE p.StockId=i.StockId) OR EXISTS(SELECT 1 FROM dbo.Prediction p WHERE p.StockId=i.StockId) OR EXISTS(SELECT 1 FROM dbo.IndexMembership m WHERE m.StockId=i.StockId)))
  THROW 51008,N'Khong doi thi truong/loai ma da su dung.',1;
END;
GO
CREATE OR ALTER TRIGGER dbo.tr_TargetDefinition_Guard ON dbo.TargetDefinition AFTER UPDATE AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(SELECT 1 FROM inserted i JOIN deleted o ON o.TargetId=i.TargetId WHERE EXISTS(SELECT 1 FROM dbo.ModelRun r WHERE r.TargetId=i.TargetId)
  AND EXISTS(SELECT i.TargetCode,i.HorizonSessions,i.OutputType,i.LabelRule EXCEPT SELECT o.TargetCode,o.HorizonSessions,o.OutputType,o.LabelRule))
  THROW 51009,N'Dinh nghia muc tieu da su dung la bat bien.',1;
END;
GO
-- A calendar change may never silently change the horizon of a stored forecast origin.
CREATE OR ALTER TRIGGER dbo.tr_TradingDay_Guard ON dbo.TradingDay AFTER INSERT,UPDATE,DELETE AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(SELECT 1 FROM dbo.ForecastOrigin p JOIN dbo.ModelRun r ON r.RunId=p.RunId JOIN dbo.TargetDefinition t ON t.TargetId=r.TargetId
  WHERE r.DatasetId IN(SELECT DatasetId FROM inserted UNION SELECT DatasetId FROM deleted)
  AND (NOT EXISTS(SELECT 1 FROM dbo.TradingDay td WHERE td.DatasetId=r.DatasetId AND td.TradeDate=p.OriginDate)
    OR NOT EXISTS(SELECT 1 FROM dbo.TradingDay td WHERE td.DatasetId=r.DatasetId AND td.TradeDate=p.TargetDate)
    OR (SELECT COUNT(*) FROM dbo.TradingDay td WHERE td.DatasetId=r.DatasetId AND td.TradeDate>p.OriginDate AND td.TradeDate<=p.TargetDate)<>t.HorizonSessions))
  THROW 51022,N'Thay doi lich lam sai horizon cua du bao da luu.',1;
END;
GO
CREATE OR ALTER TRIGGER dbo.tr_StockIndex_Guard ON dbo.StockIndex AFTER UPDATE AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(SELECT 1 FROM inserted i JOIN dbo.IndexMembership m ON m.IndexId=i.IndexId JOIN dbo.Stock s ON s.StockId=m.StockId WHERE s.MarketId<>i.MarketId)
  THROW 51003,N'Chi so khong cung thi truong voi thanh phan.',1;
END;
GO
-- Price row must match the dataset's market and data kind, must not exceed ObservedThrough,
-- and a NEW row may only enter an OPEN import batch (a closed batch is sealed evidence).
CREATE OR ALTER TRIGGER dbo.tr_DailyPrice_Scope ON dbo.DailyPrice AFTER INSERT,UPDATE AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(SELECT 1 FROM inserted i JOIN dbo.Stock s ON s.StockId=i.StockId JOIN dbo.Dataset d ON d.DatasetId=i.DatasetId
  WHERE s.MarketId<>d.MarketId OR s.IsSynthetic<>CASE WHEN d.DataKind='SYNTHETIC' THEN 1 ELSE 0 END OR i.TradeDate>d.ObservedThrough)
  THROW 51001,N'Gia khong cung thi truong/loai du lieu hoac vuot ngay quan sat.',1;
 IF EXISTS(SELECT 1 FROM inserted i JOIN dbo.ImportBatch b ON b.DatasetId=i.DatasetId AND b.BatchId=i.BatchId
  WHERE b.Status<>'OPEN' AND NOT EXISTS(SELECT 1 FROM deleted o WHERE o.DatasetId=i.DatasetId AND o.StockId=i.StockId AND o.TradeDate=i.TradeDate))
  THROW 51044,N'Lo nhap da dong hoac that bai; khong them gia vao lo nay.',1;
END;
GO
-- Origin: strictly after validation period, both dates in the dataset calendar, target exactly HorizonSessions sessions later.
CREATE OR ALTER TRIGGER dbo.tr_ForecastOrigin_Eligibility ON dbo.ForecastOrigin AFTER INSERT,UPDATE AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(SELECT 1 FROM inserted i JOIN dbo.ModelRun r ON r.RunId=i.RunId
  JOIN dbo.TargetDefinition t ON t.TargetId=r.TargetId JOIN dbo.Dataset d ON d.DatasetId=r.DatasetId
  WHERE i.OriginDate<=r.ValidationEnd
  OR NOT EXISTS(SELECT 1 FROM dbo.TradingDay td WHERE td.DatasetId=r.DatasetId AND td.TradeDate=i.OriginDate)
  OR NOT EXISTS(SELECT 1 FROM dbo.TradingDay td WHERE td.DatasetId=r.DatasetId AND td.TradeDate=i.TargetDate)
  OR (SELECT COUNT(*) FROM dbo.TradingDay td WHERE td.DatasetId=r.DatasetId AND td.TradeDate>i.OriginDate AND td.TradeDate<=i.TargetDate)<>t.HorizonSessions)
  THROW 51002,N'Du bao sai lich phien, horizon, pham vi hoac khong ngoai mau.',1;
END;
GO
-- Prediction: stock must belong to the run dataset's market and kind; if the dataset declares a universe index,
-- the stock must be a member ON THE ORIGIN DATE (point-in-time, not today's constituents).
-- WITH(HOLDLOCK) keeps a range lock so a concurrent membership change cannot slip in before this transaction commits.
CREATE OR ALTER TRIGGER dbo.tr_Prediction_Eligibility ON dbo.Prediction AFTER INSERT,UPDATE AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(SELECT 1 FROM inserted i JOIN dbo.ModelRun r ON r.RunId=i.RunId JOIN dbo.Dataset d ON d.DatasetId=r.DatasetId JOIN dbo.Stock s ON s.StockId=i.StockId
  WHERE s.MarketId<>d.MarketId OR s.IsSynthetic<>CASE WHEN d.DataKind='SYNTHETIC' THEN 1 ELSE 0 END)
  THROW 51002,N'Du bao sai thi truong hoac loai du lieu.',1;
 IF EXISTS(SELECT 1 FROM inserted i JOIN dbo.ModelRun r ON r.RunId=i.RunId JOIN dbo.Dataset d ON d.DatasetId=r.DatasetId
  WHERE d.UniverseIndexId IS NOT NULL
  AND NOT EXISTS(SELECT 1 FROM dbo.IndexMembership m WITH(HOLDLOCK) WHERE m.IndexId=d.UniverseIndexId AND m.StockId=i.StockId AND i.OriginDate BETWEEN m.ValidFrom AND m.ValidTo))
  THROW 51041,N'Ma khong thuoc universe cua dataset tai ngay goc (point-in-time).',1;
END;
GO
-- Stored forecasts are append-only. A wrong probability is corrected by an explicit, authorised DELETE + re-insert, never a silent UPDATE.
CREATE OR ALTER TRIGGER dbo.tr_Prediction_Immutable ON dbo.Prediction AFTER UPDATE AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(SELECT 1 FROM inserted)
  THROW 51040,N'Du bao da luu la bat bien (append-only); khong UPDATE.',1;
END;
GO
CREATE OR ALTER TRIGGER dbo.tr_IndexMembership_Overlap ON dbo.IndexMembership AFTER INSERT,UPDATE AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(SELECT 1 FROM inserted i JOIN dbo.Stock s ON s.StockId=i.StockId JOIN dbo.StockIndex x ON x.IndexId=i.IndexId WHERE s.MarketId<>x.MarketId)
  THROW 51003,N'Thanh phan chi so sai thi truong.',1;
 -- Range locks prevent two sessions from inserting overlapping intervals at the same time.
 IF EXISTS(SELECT 1 FROM inserted i JOIN dbo.IndexMembership m WITH(UPDLOCK,HOLDLOCK)
  ON m.IndexId=i.IndexId AND m.StockId=i.StockId AND m.ValidFrom<>i.ValidFrom AND m.ValidFrom<=i.ValidTo AND m.ValidTo>=i.ValidFrom)
  THROW 51004,N'Khoang hieu luc thanh phan chi so bi chong lan.',1;
END;
GO
-- Shrinking or deleting a membership interval must not leave stored forecasts outside their point-in-time universe.
CREATE OR ALTER TRIGGER dbo.tr_IndexMembership_Dependents ON dbo.IndexMembership AFTER UPDATE,DELETE AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(SELECT 1 FROM (SELECT DISTINCT IndexId,StockId FROM deleted) k
  JOIN dbo.Dataset d ON d.UniverseIndexId=k.IndexId JOIN dbo.ModelRun r ON r.DatasetId=d.DatasetId
  JOIN dbo.Prediction p ON p.RunId=r.RunId AND p.StockId=k.StockId
  WHERE NOT EXISTS(SELECT 1 FROM dbo.IndexMembership m WHERE m.IndexId=k.IndexId AND m.StockId=k.StockId AND p.OriginDate BETWEEN m.ValidFrom AND m.ValidTo))
  THROW 51043,N'Thay doi thanh phan chi so se lam du bao da luu nam ngoai universe.',1;
END;
GO
-- Import ledger: a CLOSED or FAILED batch is sealed evidence; ledger rows are never deleted.
CREATE OR ALTER TRIGGER dbo.tr_ImportBatch_Seal ON dbo.ImportBatch AFTER UPDATE AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(SELECT 1 FROM inserted i JOIN deleted o ON o.BatchId=i.BatchId WHERE o.Status IN('CLOSED','FAILED')
  AND EXISTS(SELECT i.DatasetId,i.SourceKind,i.SourceLabel,i.SourceSha256,i.RowsReceived,i.RowsAccepted,i.RowsAlreadyPresent,i.RowsRejected,i.Status,i.FailureReason,i.StartedAt,i.FinishedAt,i.ImportedBy
             EXCEPT SELECT o.DatasetId,o.SourceKind,o.SourceLabel,o.SourceSha256,o.RowsReceived,o.RowsAccepted,o.RowsAlreadyPresent,o.RowsRejected,o.Status,o.FailureReason,o.StartedAt,o.FinishedAt,o.ImportedBy))
  THROW 51045,N'Lo nhap da dong/that bai la bat bien.',1;
END;
GO
CREATE OR ALTER TRIGGER dbo.tr_ImportBatch_NoDelete ON dbo.ImportBatch AFTER DELETE AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(SELECT 1 FROM deleted)
  THROW 51046,N'So cai nhap chi them, khong xoa.',1;
END;
GO
CREATE OR ALTER TRIGGER dbo.tr_PriceCorrectionLog_AppendOnly ON dbo.PriceCorrectionLog AFTER UPDATE,DELETE AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(SELECT 1 FROM deleted UNION ALL SELECT 1 FROM inserted)
  THROW 51047,N'Nhat ky hieu chinh gia chi them, khong sua/xoa.',1;
END;
GO
------------------------------------------------------------------ INDEXES (each justified in v2/docs/INDEXING_PERFORMANCE.md)
IF NOT EXISTS(SELECT 1 FROM sys.indexes WHERE object_id=OBJECT_ID('dbo.DailyPrice') AND name='IX_DailyPrice_Date')
 CREATE INDEX IX_DailyPrice_Date ON dbo.DailyPrice(DatasetId,TradeDate,StockId) INCLUDE(ClosePrice,Volume);
IF NOT EXISTS(SELECT 1 FROM sys.indexes WHERE object_id=OBJECT_ID('dbo.DailyPrice') AND name='IX_DailyPrice_Batch')
 CREATE INDEX IX_DailyPrice_Batch ON dbo.DailyPrice(DatasetId,BatchId);
IF NOT EXISTS(SELECT 1 FROM sys.indexes WHERE object_id=OBJECT_ID('dbo.IndexMembership') AND name='IX_IndexMembership_Stock')
 CREATE INDEX IX_IndexMembership_Stock ON dbo.IndexMembership(StockId,ValidFrom) INCLUDE(IndexId,ValidTo);
IF NOT EXISTS(SELECT 1 FROM sys.indexes WHERE object_id=OBJECT_ID('dbo.ModelRun') AND name='IX_ModelRun_Model')
 CREATE INDEX IX_ModelRun_Model ON dbo.ModelRun(ModelId,DatasetId,TargetId);
IF NOT EXISTS(SELECT 1 FROM sys.indexes WHERE object_id=OBJECT_ID('dbo.Prediction') AND name='IX_Prediction_Date')
 CREATE INDEX IX_Prediction_Date ON dbo.Prediction(OriginDate,RunId,StockId) INCLUDE(ProbabilityPositive);
GO

-- FILE: 03_insert_sample_data.sql
-- 03 - SYNTHETIC demonstration data only. GENERATED by v2/scripts/build_v2.py - do not edit by hand.
-- Idempotent: identical rows are skipped, a row with the same key but different values aborts the whole load (error 51100).
USE [MarketLabV2_Demo];
GO
SET NOCOUNT ON; SET XACT_ABORT ON; SET QUOTED_IDENTIFIER ON;
BEGIN TRY
 BEGIN TRANSACTION;
 DECLARE @Added int;
 SET @Added=0;
 IF EXISTS(SELECT 1 FROM dbo.[Market] d JOIN (VALUES
(1,N'DEMO',N'Thị trường mô phỏng',N'VND')
) v([MarketId],[MarketCode],[MarketName],[CurrencyCode]) ON d.[MarketId]=v.[MarketId] WHERE EXISTS(SELECT d.[MarketId],d.[MarketCode],d.[MarketName],d.[CurrencyCode] EXCEPT SELECT v.[MarketId],v.[MarketCode],v.[MarketName],v.[CurrencyCode])) THROW 51100,N'Import conflict: Market',1;
 INSERT dbo.[Market]([MarketId],[MarketCode],[MarketName],[CurrencyCode]) SELECT v.[MarketId],v.[MarketCode],v.[MarketName],v.[CurrencyCode] FROM (VALUES
(1,N'DEMO',N'Thị trường mô phỏng',N'VND')
) v([MarketId],[MarketCode],[MarketName],[CurrencyCode]) WHERE NOT EXISTS(SELECT 1 FROM dbo.[Market] d WITH(UPDLOCK,HOLDLOCK) WHERE d.[MarketId]=v.[MarketId]);
 SET @Added=@Added+@@ROWCOUNT;
 PRINT N'Market: input 1 rows, inserted ' + CONVERT(nvarchar(20),@Added);
 SET @Added=0;
 IF EXISTS(SELECT 1 FROM dbo.[Industry] d JOIN (VALUES
(1,N'DEMO_SECTOR_1',N'Ngành mô phỏng 1',N'Dữ liệu danh mục mô phỏng, không ánh xạ ngành thực.'),
(2,N'DEMO_SECTOR_2',N'Ngành mô phỏng 2',N'Dữ liệu danh mục mô phỏng, không ánh xạ ngành thực.')
) v([IndustryId],[IndustryCode],[IndustryName],[EvidenceNote]) ON d.[IndustryId]=v.[IndustryId] WHERE EXISTS(SELECT d.[IndustryId],d.[IndustryCode],d.[IndustryName],d.[EvidenceNote] EXCEPT SELECT v.[IndustryId],v.[IndustryCode],v.[IndustryName],v.[EvidenceNote])) THROW 51100,N'Import conflict: Industry',1;
 INSERT dbo.[Industry]([IndustryId],[IndustryCode],[IndustryName],[EvidenceNote]) SELECT v.[IndustryId],v.[IndustryCode],v.[IndustryName],v.[EvidenceNote] FROM (VALUES
(1,N'DEMO_SECTOR_1',N'Ngành mô phỏng 1',N'Dữ liệu danh mục mô phỏng, không ánh xạ ngành thực.'),
(2,N'DEMO_SECTOR_2',N'Ngành mô phỏng 2',N'Dữ liệu danh mục mô phỏng, không ánh xạ ngành thực.')
) v([IndustryId],[IndustryCode],[IndustryName],[EvidenceNote]) WHERE NOT EXISTS(SELECT 1 FROM dbo.[Industry] d WITH(UPDLOCK,HOLDLOCK) WHERE d.[IndustryId]=v.[IndustryId]);
 SET @Added=@Added+@@ROWCOUNT;
 PRINT N'Industry: input 2 rows, inserted ' + CONVERT(nvarchar(20),@Added);
 SET @Added=0;
 IF EXISTS(SELECT 1 FROM dbo.[Stock] d JOIN (VALUES
(1,1,N'DEMO01',N'Công ty mô phỏng 1',1,1),
(2,1,N'DEMO02',N'Công ty mô phỏng 2',1,1),
(3,1,N'DEMO03',N'Công ty mô phỏng 3',1,1),
(4,1,N'DEMO04',N'Công ty mô phỏng 4',1,1),
(5,1,N'DEMO05',N'Công ty mô phỏng 5',2,1),
(6,1,N'DEMO06',N'Công ty mô phỏng 6',2,1),
(7,1,N'DEMO07',N'Công ty mô phỏng 7',2,1),
(8,1,N'DEMO08',N'Công ty mô phỏng 8',2,1)
) v([StockId],[MarketId],[Ticker],[CompanyName],[IndustryId],[IsSynthetic]) ON d.[StockId]=v.[StockId] WHERE EXISTS(SELECT d.[StockId],d.[MarketId],d.[Ticker],d.[CompanyName],d.[IndustryId],d.[IsSynthetic] EXCEPT SELECT v.[StockId],v.[MarketId],v.[Ticker],v.[CompanyName],v.[IndustryId],v.[IsSynthetic])) THROW 51100,N'Import conflict: Stock',1;
 INSERT dbo.[Stock]([StockId],[MarketId],[Ticker],[CompanyName],[IndustryId],[IsSynthetic]) SELECT v.[StockId],v.[MarketId],v.[Ticker],v.[CompanyName],v.[IndustryId],v.[IsSynthetic] FROM (VALUES
(1,1,N'DEMO01',N'Công ty mô phỏng 1',1,1),
(2,1,N'DEMO02',N'Công ty mô phỏng 2',1,1),
(3,1,N'DEMO03',N'Công ty mô phỏng 3',1,1),
(4,1,N'DEMO04',N'Công ty mô phỏng 4',1,1),
(5,1,N'DEMO05',N'Công ty mô phỏng 5',2,1),
(6,1,N'DEMO06',N'Công ty mô phỏng 6',2,1),
(7,1,N'DEMO07',N'Công ty mô phỏng 7',2,1),
(8,1,N'DEMO08',N'Công ty mô phỏng 8',2,1)
) v([StockId],[MarketId],[Ticker],[CompanyName],[IndustryId],[IsSynthetic]) WHERE NOT EXISTS(SELECT 1 FROM dbo.[Stock] d WITH(UPDLOCK,HOLDLOCK) WHERE d.[StockId]=v.[StockId]);
 SET @Added=@Added+@@ROWCOUNT;
 PRINT N'Stock: input 8 rows, inserted ' + CONVERT(nvarchar(20),@Added);
 SET @Added=0;
 IF EXISTS(SELECT 1 FROM dbo.[StockIndex] d JOIN (VALUES
(1,1,N'DEMO8',N'Chỉ số mô phỏng 8 mã'),
(2,1,N'DEMOPIT',N'Chỉ số mô phỏng có thành phần thay đổi (point-in-time)')
) v([IndexId],[MarketId],[IndexCode],[IndexName]) ON d.[IndexId]=v.[IndexId] WHERE EXISTS(SELECT d.[IndexId],d.[MarketId],d.[IndexCode],d.[IndexName] EXCEPT SELECT v.[IndexId],v.[MarketId],v.[IndexCode],v.[IndexName])) THROW 51100,N'Import conflict: StockIndex',1;
 INSERT dbo.[StockIndex]([IndexId],[MarketId],[IndexCode],[IndexName]) SELECT v.[IndexId],v.[MarketId],v.[IndexCode],v.[IndexName] FROM (VALUES
(1,1,N'DEMO8',N'Chỉ số mô phỏng 8 mã'),
(2,1,N'DEMOPIT',N'Chỉ số mô phỏng có thành phần thay đổi (point-in-time)')
) v([IndexId],[MarketId],[IndexCode],[IndexName]) WHERE NOT EXISTS(SELECT 1 FROM dbo.[StockIndex] d WITH(UPDLOCK,HOLDLOCK) WHERE d.[IndexId]=v.[IndexId]);
 SET @Added=@Added+@@ROWCOUNT;
 PRINT N'StockIndex: input 2 rows, inserted ' + CONVERT(nvarchar(20),@Added);
 SET @Added=0;
 IF EXISTS(SELECT 1 FROM dbo.[IndexMembership] d JOIN (VALUES
(1,1,N'2025-01-02',N'2025-02-28',N'Khoảng hiệu lực mô phỏng'),
(1,2,N'2025-01-02',N'2025-02-28',N'Khoảng hiệu lực mô phỏng'),
(1,3,N'2025-01-02',N'2025-02-28',N'Khoảng hiệu lực mô phỏng'),
(1,4,N'2025-01-02',N'2025-02-28',N'Khoảng hiệu lực mô phỏng'),
(1,5,N'2025-01-02',N'2025-02-28',N'Khoảng hiệu lực mô phỏng'),
(1,6,N'2025-01-02',N'2025-02-28',N'Khoảng hiệu lực mô phỏng'),
(1,7,N'2025-01-02',N'2025-02-28',N'Khoảng hiệu lực mô phỏng'),
(1,8,N'2025-01-02',N'2025-02-28',N'Khoảng hiệu lực mô phỏng'),
(2,1,N'2025-01-02',N'2025-02-28',N'Khoảng hiệu lực mô phỏng (V2)'),
(2,2,N'2025-01-02',N'2025-02-28',N'Khoảng hiệu lực mô phỏng (V2)'),
(2,3,N'2025-01-02',N'2025-02-28',N'Khoảng hiệu lực mô phỏng (V2)'),
(2,4,N'2025-01-02',N'2025-02-28',N'Khoảng hiệu lực mô phỏng (V2)'),
(2,5,N'2025-01-02',N'2025-01-17',N'Khoảng hiệu lực mô phỏng (V2)'),
(2,5,N'2025-02-03',N'2025-02-28',N'Khoảng hiệu lực mô phỏng (V2)'),
(2,6,N'2025-01-02',N'2025-02-28',N'Khoảng hiệu lực mô phỏng (V2)'),
(2,7,N'2025-01-02',N'2025-01-31',N'Khoảng hiệu lực mô phỏng (V2)'),
(2,8,N'2025-02-03',N'2025-02-28',N'Khoảng hiệu lực mô phỏng (V2)')
) v([IndexId],[StockId],[ValidFrom],[ValidTo],[EvidenceNote]) ON d.[IndexId]=v.[IndexId] AND d.[StockId]=v.[StockId] AND d.[ValidFrom]=v.[ValidFrom] WHERE EXISTS(SELECT d.[IndexId],d.[StockId],d.[ValidFrom],d.[ValidTo],d.[EvidenceNote] EXCEPT SELECT v.[IndexId],v.[StockId],v.[ValidFrom],v.[ValidTo],v.[EvidenceNote])) THROW 51100,N'Import conflict: IndexMembership',1;
 INSERT dbo.[IndexMembership]([IndexId],[StockId],[ValidFrom],[ValidTo],[EvidenceNote]) SELECT v.[IndexId],v.[StockId],v.[ValidFrom],v.[ValidTo],v.[EvidenceNote] FROM (VALUES
(1,1,N'2025-01-02',N'2025-02-28',N'Khoảng hiệu lực mô phỏng'),
(1,2,N'2025-01-02',N'2025-02-28',N'Khoảng hiệu lực mô phỏng'),
(1,3,N'2025-01-02',N'2025-02-28',N'Khoảng hiệu lực mô phỏng'),
(1,4,N'2025-01-02',N'2025-02-28',N'Khoảng hiệu lực mô phỏng'),
(1,5,N'2025-01-02',N'2025-02-28',N'Khoảng hiệu lực mô phỏng'),
(1,6,N'2025-01-02',N'2025-02-28',N'Khoảng hiệu lực mô phỏng'),
(1,7,N'2025-01-02',N'2025-02-28',N'Khoảng hiệu lực mô phỏng'),
(1,8,N'2025-01-02',N'2025-02-28',N'Khoảng hiệu lực mô phỏng'),
(2,1,N'2025-01-02',N'2025-02-28',N'Khoảng hiệu lực mô phỏng (V2)'),
(2,2,N'2025-01-02',N'2025-02-28',N'Khoảng hiệu lực mô phỏng (V2)'),
(2,3,N'2025-01-02',N'2025-02-28',N'Khoảng hiệu lực mô phỏng (V2)'),
(2,4,N'2025-01-02',N'2025-02-28',N'Khoảng hiệu lực mô phỏng (V2)'),
(2,5,N'2025-01-02',N'2025-01-17',N'Khoảng hiệu lực mô phỏng (V2)'),
(2,5,N'2025-02-03',N'2025-02-28',N'Khoảng hiệu lực mô phỏng (V2)'),
(2,6,N'2025-01-02',N'2025-02-28',N'Khoảng hiệu lực mô phỏng (V2)'),
(2,7,N'2025-01-02',N'2025-01-31',N'Khoảng hiệu lực mô phỏng (V2)'),
(2,8,N'2025-02-03',N'2025-02-28',N'Khoảng hiệu lực mô phỏng (V2)')
) v([IndexId],[StockId],[ValidFrom],[ValidTo],[EvidenceNote]) WHERE NOT EXISTS(SELECT 1 FROM dbo.[IndexMembership] d WITH(UPDLOCK,HOLDLOCK) WHERE d.[IndexId]=v.[IndexId] AND d.[StockId]=v.[StockId] AND d.[ValidFrom]=v.[ValidFrom]);
 SET @Added=@Added+@@ROWCOUNT;
 PRINT N'IndexMembership: input 17 rows, inserted ' + CONVERT(nvarchar(20),@Added);
 SET @Added=0;
 IF EXISTS(SELECT 1 FROM dbo.[Dataset] d JOIN (VALUES
(1,N'SYNTHETIC_DEMO_V1',1,N'SYNTHETIC',N'SOURCE_CLOSE',N'Đơn vị mô phỏng',N'2025-02-19',N'data/sample/tables.json',N'DỮ LIỆU MÔ PHỎNG, không phải giao dịch hay kết quả nghiên cứu.',N'UNADJUSTED',N'SYNTHETIC_OWN',1),
(2,N'SYNTHETIC_DEMO_V2_ALT',1,N'SYNTHETIC',N'SOURCE_CLOSE',N'Nghìn đơn vị mô phỏng (x1000)',N'2025-02-19',N'v2/data/sample/tables.json',N'DỮ LIỆU MÔ PHỎNG V2: giá V1 nhân 1000, có khoảng trống cố ý và universe theo thời điểm.',N'UNADJUSTED',N'SYNTHETIC_OWN',2),
(3,N'SYNTHETIC_IMPORT_SANDBOX',1,N'SYNTHETIC',N'SOURCE_CLOSE',N'Đơn vị mô phỏng',N'2025-02-19',N'v2/sql/11_import_demo.sql',N'DỮ LIỆU MÔ PHỎNG: dataset rỗng dành cho demo nhập file có sổ cái.',N'UNADJUSTED',N'SYNTHETIC_OWN',NULL)
) v([DatasetId],[DatasetCode],[MarketId],[DataKind],[PriceBasis],[PriceUnit],[ObservedThrough],[ManifestPath],[ProvenanceNote],[AdjustmentBasis],[RightsStatus],[UniverseIndexId]) ON d.[DatasetId]=v.[DatasetId] WHERE EXISTS(SELECT d.[DatasetId],d.[DatasetCode],d.[MarketId],d.[DataKind],d.[PriceBasis],d.[PriceUnit],d.[ObservedThrough],d.[ManifestPath],d.[ProvenanceNote],d.[AdjustmentBasis],d.[RightsStatus],d.[UniverseIndexId] EXCEPT SELECT v.[DatasetId],v.[DatasetCode],v.[MarketId],v.[DataKind],v.[PriceBasis],v.[PriceUnit],v.[ObservedThrough],v.[ManifestPath],v.[ProvenanceNote],v.[AdjustmentBasis],v.[RightsStatus],v.[UniverseIndexId])) THROW 51100,N'Import conflict: Dataset',1;
 INSERT dbo.[Dataset]([DatasetId],[DatasetCode],[MarketId],[DataKind],[PriceBasis],[PriceUnit],[ObservedThrough],[ManifestPath],[ProvenanceNote],[AdjustmentBasis],[RightsStatus],[UniverseIndexId]) SELECT v.[DatasetId],v.[DatasetCode],v.[MarketId],v.[DataKind],v.[PriceBasis],v.[PriceUnit],v.[ObservedThrough],v.[ManifestPath],v.[ProvenanceNote],v.[AdjustmentBasis],v.[RightsStatus],v.[UniverseIndexId] FROM (VALUES
(1,N'SYNTHETIC_DEMO_V1',1,N'SYNTHETIC',N'SOURCE_CLOSE',N'Đơn vị mô phỏng',N'2025-02-19',N'data/sample/tables.json',N'DỮ LIỆU MÔ PHỎNG, không phải giao dịch hay kết quả nghiên cứu.',N'UNADJUSTED',N'SYNTHETIC_OWN',1),
(2,N'SYNTHETIC_DEMO_V2_ALT',1,N'SYNTHETIC',N'SOURCE_CLOSE',N'Nghìn đơn vị mô phỏng (x1000)',N'2025-02-19',N'v2/data/sample/tables.json',N'DỮ LIỆU MÔ PHỎNG V2: giá V1 nhân 1000, có khoảng trống cố ý và universe theo thời điểm.',N'UNADJUSTED',N'SYNTHETIC_OWN',2),
(3,N'SYNTHETIC_IMPORT_SANDBOX',1,N'SYNTHETIC',N'SOURCE_CLOSE',N'Đơn vị mô phỏng',N'2025-02-19',N'v2/sql/11_import_demo.sql',N'DỮ LIỆU MÔ PHỎNG: dataset rỗng dành cho demo nhập file có sổ cái.',N'UNADJUSTED',N'SYNTHETIC_OWN',NULL)
) v([DatasetId],[DatasetCode],[MarketId],[DataKind],[PriceBasis],[PriceUnit],[ObservedThrough],[ManifestPath],[ProvenanceNote],[AdjustmentBasis],[RightsStatus],[UniverseIndexId]) WHERE NOT EXISTS(SELECT 1 FROM dbo.[Dataset] d WITH(UPDLOCK,HOLDLOCK) WHERE d.[DatasetId]=v.[DatasetId]);
 SET @Added=@Added+@@ROWCOUNT;
 PRINT N'Dataset: input 3 rows, inserted ' + CONVERT(nvarchar(20),@Added);
 SET @Added=0;
 IF EXISTS(SELECT 1 FROM dbo.[TradingDay] d JOIN (VALUES
(1,N'2025-01-02'),
(1,N'2025-01-03'),
(1,N'2025-01-06'),
(1,N'2025-01-07'),
(1,N'2025-01-08'),
(1,N'2025-01-09'),
(1,N'2025-01-10'),
(1,N'2025-01-13'),
(1,N'2025-01-14'),
(1,N'2025-01-15'),
(1,N'2025-01-16'),
(1,N'2025-01-17'),
(1,N'2025-01-20'),
(1,N'2025-01-21'),
(1,N'2025-01-22'),
(1,N'2025-01-23'),
(1,N'2025-01-24'),
(1,N'2025-01-27'),
(1,N'2025-01-28'),
(1,N'2025-01-29'),
(1,N'2025-01-30'),
(1,N'2025-01-31'),
(1,N'2025-02-03'),
(1,N'2025-02-04'),
(1,N'2025-02-05'),
(1,N'2025-02-06'),
(1,N'2025-02-07'),
(1,N'2025-02-10'),
(1,N'2025-02-11'),
(1,N'2025-02-12'),
(1,N'2025-02-13'),
(1,N'2025-02-14'),
(1,N'2025-02-17'),
(1,N'2025-02-18'),
(1,N'2025-02-19'),
(1,N'2025-02-20'),
(1,N'2025-02-21'),
(1,N'2025-02-24'),
(1,N'2025-02-25'),
(1,N'2025-02-26'),
(1,N'2025-02-27'),
(1,N'2025-02-28'),
(2,N'2025-01-02'),
(2,N'2025-01-03'),
(2,N'2025-01-06'),
(2,N'2025-01-07'),
(2,N'2025-01-08'),
(2,N'2025-01-09'),
(2,N'2025-01-10'),
(2,N'2025-01-13'),
(2,N'2025-01-14'),
(2,N'2025-01-15'),
(2,N'2025-01-16'),
(2,N'2025-01-17'),
(2,N'2025-01-20'),
(2,N'2025-01-21'),
(2,N'2025-01-22'),
(2,N'2025-01-23'),
(2,N'2025-01-24'),
(2,N'2025-01-27'),
(2,N'2025-01-28'),
(2,N'2025-01-29'),
(2,N'2025-01-30'),
(2,N'2025-01-31'),
(2,N'2025-02-03'),
(2,N'2025-02-04'),
(2,N'2025-02-05'),
(2,N'2025-02-06'),
(2,N'2025-02-07'),
(2,N'2025-02-10'),
(2,N'2025-02-11'),
(2,N'2025-02-12'),
(2,N'2025-02-13'),
(2,N'2025-02-14'),
(2,N'2025-02-17'),
(2,N'2025-02-18'),
(2,N'2025-02-19'),
(2,N'2025-02-20'),
(2,N'2025-02-21'),
(2,N'2025-02-24'),
(2,N'2025-02-25'),
(2,N'2025-02-26'),
(2,N'2025-02-27'),
(2,N'2025-02-28'),
(3,N'2025-01-02'),
(3,N'2025-01-03'),
(3,N'2025-01-06'),
(3,N'2025-01-07'),
(3,N'2025-01-08'),
(3,N'2025-01-09'),
(3,N'2025-01-10'),
(3,N'2025-01-13'),
(3,N'2025-01-14'),
(3,N'2025-01-15'),
(3,N'2025-01-16'),
(3,N'2025-01-17'),
(3,N'2025-01-20'),
(3,N'2025-01-21'),
(3,N'2025-01-22'),
(3,N'2025-01-23'),
(3,N'2025-01-24'),
(3,N'2025-01-27'),
(3,N'2025-01-28'),
(3,N'2025-01-29'),
(3,N'2025-01-30'),
(3,N'2025-01-31'),
(3,N'2025-02-03'),
(3,N'2025-02-04'),
(3,N'2025-02-05'),
(3,N'2025-02-06'),
(3,N'2025-02-07'),
(3,N'2025-02-10'),
(3,N'2025-02-11'),
(3,N'2025-02-12'),
(3,N'2025-02-13'),
(3,N'2025-02-14'),
(3,N'2025-02-17'),
(3,N'2025-02-18'),
(3,N'2025-02-19'),
(3,N'2025-02-20'),
(3,N'2025-02-21'),
(3,N'2025-02-24'),
(3,N'2025-02-25'),
(3,N'2025-02-26'),
(3,N'2025-02-27'),
(3,N'2025-02-28')
) v([DatasetId],[TradeDate]) ON d.[DatasetId]=v.[DatasetId] AND d.[TradeDate]=v.[TradeDate] WHERE EXISTS(SELECT d.[DatasetId],d.[TradeDate] EXCEPT SELECT v.[DatasetId],v.[TradeDate])) THROW 51100,N'Import conflict: TradingDay',1;
 INSERT dbo.[TradingDay]([DatasetId],[TradeDate]) SELECT v.[DatasetId],v.[TradeDate] FROM (VALUES
(1,N'2025-01-02'),
(1,N'2025-01-03'),
(1,N'2025-01-06'),
(1,N'2025-01-07'),
(1,N'2025-01-08'),
(1,N'2025-01-09'),
(1,N'2025-01-10'),
(1,N'2025-01-13'),
(1,N'2025-01-14'),
(1,N'2025-01-15'),
(1,N'2025-01-16'),
(1,N'2025-01-17'),
(1,N'2025-01-20'),
(1,N'2025-01-21'),
(1,N'2025-01-22'),
(1,N'2025-01-23'),
(1,N'2025-01-24'),
(1,N'2025-01-27'),
(1,N'2025-01-28'),
(1,N'2025-01-29'),
(1,N'2025-01-30'),
(1,N'2025-01-31'),
(1,N'2025-02-03'),
(1,N'2025-02-04'),
(1,N'2025-02-05'),
(1,N'2025-02-06'),
(1,N'2025-02-07'),
(1,N'2025-02-10'),
(1,N'2025-02-11'),
(1,N'2025-02-12'),
(1,N'2025-02-13'),
(1,N'2025-02-14'),
(1,N'2025-02-17'),
(1,N'2025-02-18'),
(1,N'2025-02-19'),
(1,N'2025-02-20'),
(1,N'2025-02-21'),
(1,N'2025-02-24'),
(1,N'2025-02-25'),
(1,N'2025-02-26'),
(1,N'2025-02-27'),
(1,N'2025-02-28'),
(2,N'2025-01-02'),
(2,N'2025-01-03'),
(2,N'2025-01-06'),
(2,N'2025-01-07'),
(2,N'2025-01-08'),
(2,N'2025-01-09'),
(2,N'2025-01-10'),
(2,N'2025-01-13'),
(2,N'2025-01-14'),
(2,N'2025-01-15'),
(2,N'2025-01-16'),
(2,N'2025-01-17'),
(2,N'2025-01-20'),
(2,N'2025-01-21'),
(2,N'2025-01-22'),
(2,N'2025-01-23'),
(2,N'2025-01-24'),
(2,N'2025-01-27'),
(2,N'2025-01-28'),
(2,N'2025-01-29'),
(2,N'2025-01-30'),
(2,N'2025-01-31'),
(2,N'2025-02-03'),
(2,N'2025-02-04'),
(2,N'2025-02-05'),
(2,N'2025-02-06'),
(2,N'2025-02-07'),
(2,N'2025-02-10'),
(2,N'2025-02-11'),
(2,N'2025-02-12'),
(2,N'2025-02-13'),
(2,N'2025-02-14'),
(2,N'2025-02-17'),
(2,N'2025-02-18'),
(2,N'2025-02-19'),
(2,N'2025-02-20'),
(2,N'2025-02-21'),
(2,N'2025-02-24'),
(2,N'2025-02-25'),
(2,N'2025-02-26'),
(2,N'2025-02-27'),
(2,N'2025-02-28'),
(3,N'2025-01-02'),
(3,N'2025-01-03'),
(3,N'2025-01-06'),
(3,N'2025-01-07'),
(3,N'2025-01-08'),
(3,N'2025-01-09'),
(3,N'2025-01-10'),
(3,N'2025-01-13'),
(3,N'2025-01-14'),
(3,N'2025-01-15'),
(3,N'2025-01-16'),
(3,N'2025-01-17'),
(3,N'2025-01-20'),
(3,N'2025-01-21'),
(3,N'2025-01-22'),
(3,N'2025-01-23'),
(3,N'2025-01-24'),
(3,N'2025-01-27'),
(3,N'2025-01-28'),
(3,N'2025-01-29'),
(3,N'2025-01-30'),
(3,N'2025-01-31'),
(3,N'2025-02-03'),
(3,N'2025-02-04'),
(3,N'2025-02-05'),
(3,N'2025-02-06'),
(3,N'2025-02-07'),
(3,N'2025-02-10'),
(3,N'2025-02-11'),
(3,N'2025-02-12'),
(3,N'2025-02-13'),
(3,N'2025-02-14'),
(3,N'2025-02-17'),
(3,N'2025-02-18'),
(3,N'2025-02-19'),
(3,N'2025-02-20'),
(3,N'2025-02-21'),
(3,N'2025-02-24'),
(3,N'2025-02-25'),
(3,N'2025-02-26'),
(3,N'2025-02-27'),
(3,N'2025-02-28')
) v([DatasetId],[TradeDate]) WHERE NOT EXISTS(SELECT 1 FROM dbo.[TradingDay] d WITH(UPDLOCK,HOLDLOCK) WHERE d.[DatasetId]=v.[DatasetId] AND d.[TradeDate]=v.[TradeDate]);
 SET @Added=@Added+@@ROWCOUNT;
 PRINT N'TradingDay: input 126 rows, inserted ' + CONVERT(nvarchar(20),@Added);
 SET IDENTITY_INSERT dbo.[ImportBatch] ON;
 SET @Added=0;
 IF EXISTS(SELECT 1 FROM dbo.[ImportBatch] d JOIN (VALUES
(1,1,N'SYNTHETIC_GENERATOR',N'V1 synthetic fixture data/sample/tables.json (canonical-json SHA-256)',N'cdb41360f35bfad5d8ff2d8a807e7de5c3617b4b101fbcfc382c557b1ea36611',280,280,0,0,N'CLOSED'),
(2,2,N'SYNTHETIC_GENERATOR',N'V2 deterministic extension derived from the V1 fixture (canonical-json SHA-256 of its rows)',N'9f1d0b7cc139518ed13e2a441dc0a762fb3ea612769a729fe97f02cb993ee5e0',254,254,0,0,N'CLOSED')
) v([BatchId],[DatasetId],[SourceKind],[SourceLabel],[SourceSha256],[RowsReceived],[RowsAccepted],[RowsAlreadyPresent],[RowsRejected],[Status]) ON d.[BatchId]=v.[BatchId] WHERE EXISTS(SELECT d.[BatchId],d.[DatasetId],d.[SourceKind],d.[SourceLabel],d.[SourceSha256],d.[RowsReceived],d.[RowsAccepted],d.[RowsAlreadyPresent],d.[RowsRejected],d.[Status] EXCEPT SELECT v.[BatchId],v.[DatasetId],v.[SourceKind],v.[SourceLabel],v.[SourceSha256],v.[RowsReceived],v.[RowsAccepted],v.[RowsAlreadyPresent],v.[RowsRejected],v.[Status])) THROW 51100,N'Import conflict: ImportBatch',1;
 INSERT dbo.[ImportBatch]([BatchId],[DatasetId],[SourceKind],[SourceLabel],[SourceSha256],[RowsReceived],[RowsAccepted],[RowsAlreadyPresent],[RowsRejected]) SELECT v.[BatchId],v.[DatasetId],v.[SourceKind],v.[SourceLabel],v.[SourceSha256],v.[RowsReceived],v.[RowsAccepted],v.[RowsAlreadyPresent],v.[RowsRejected] FROM (VALUES
(1,1,N'SYNTHETIC_GENERATOR',N'V1 synthetic fixture data/sample/tables.json (canonical-json SHA-256)',N'cdb41360f35bfad5d8ff2d8a807e7de5c3617b4b101fbcfc382c557b1ea36611',280,280,0,0,N'CLOSED'),
(2,2,N'SYNTHETIC_GENERATOR',N'V2 deterministic extension derived from the V1 fixture (canonical-json SHA-256 of its rows)',N'9f1d0b7cc139518ed13e2a441dc0a762fb3ea612769a729fe97f02cb993ee5e0',254,254,0,0,N'CLOSED')
) v([BatchId],[DatasetId],[SourceKind],[SourceLabel],[SourceSha256],[RowsReceived],[RowsAccepted],[RowsAlreadyPresent],[RowsRejected],[Status]) WHERE NOT EXISTS(SELECT 1 FROM dbo.[ImportBatch] d WITH(UPDLOCK,HOLDLOCK) WHERE d.[BatchId]=v.[BatchId]);
 SET @Added=@Added+@@ROWCOUNT;
 SET IDENTITY_INSERT dbo.[ImportBatch] OFF;
 PRINT N'ImportBatch: input 2 rows, inserted ' + CONVERT(nvarchar(20),@Added);
 SET @Added=0;
 IF EXISTS(SELECT 1 FROM dbo.[DailyPrice] d JOIN (VALUES
(1,1,N'2025-01-02',23.2622,23.7622,22.5098,23.0098,11000,1),
(1,1,N'2025-01-03',23.5623,24.0623,22.7895,23.2895,11200,1),
(1,1,N'2025-01-06',23.1925,23.6925,22.6502,23.1502,11400,1),
(1,1,N'2025-01-07',22.445,23.172,21.945,22.672,11600,1),
(1,1,N'2025-01-08',21.7657,22.5534,21.2657,22.0534,11800,1),
(1,1,N'2025-01-09',21.458,22.0418,20.958,21.5418,12000,1),
(1,1,N'2025-01-10',21.5447,22.0447,20.8476,21.3476,12200,1),
(1,1,N'2025-01-13',21.8667,22.3667,21.0699,21.5699,12400,1),
(1,1,N'2025-01-14',22.2861,22.7861,21.6625,22.1625,12600,1),
(1,1,N'2025-01-15',22.7867,23.4499,22.2867,22.9499,12800,1),
(1,1,N'2025-01-16',23.3884,24.1884,22.8884,23.6884,13000,1),
(1,1,N'2025-01-17',23.9905,24.6515,23.4905,24.1515,13200,1),
(1,1,N'2025-01-20',24.335,24.835,23.7089,24.2089,13400,1),
(1,1,N'2025-01-21',24.1691,24.6691,23.3719,23.8719,13600,1),
(1,1,N'2025-01-22',23.4848,23.9848,22.7897,23.2897,13800,1),
(1,1,N'2025-01-23',22.6108,23.1972,22.1108,22.6972,14000,1),
(1,1,N'2025-01-24',22.0443,22.8327,21.5443,22.3327,14200,1),
(1,1,N'2025-01-27',22.1297,22.855,21.6297,22.355,14400,1),
(1,1,N'2025-01-28',22.8328,23.3328,22.2878,22.7878,14600,1),
(1,1,N'2025-01-29',23.7852,24.2852,23.0113,23.5113,14800,1),
(1,1,N'2025-01-30',24.5552,25.0552,23.8042,24.3042,15000,1),
(1,1,N'2025-01-31',24.9183,25.421,24.4183,24.921,15200,1),
(1,1,N'2025-02-03',24.9237,25.6776,24.4237,25.1776,15400,1),
(1,1,N'2025-02-04',24.7442,25.5159,24.2442,25.0159,15600,1),
(1,1,N'2025-02-05',24.484,25.0237,23.984,24.5237,15800,1),
(1,1,N'2025-02-06',24.1333,24.6333,23.4045,23.9045,16000,1),
(1,1,N'2025-02-07',23.6929,24.1929,22.906,23.406,16200,1),
(1,1,N'2025-02-10',23.315,23.815,22.7337,23.2337,16400,1),
(1,1,N'2025-02-11',23.2803,23.9794,22.7803,23.4794,16600,1),
(1,1,N'2025-02-12',23.7921,24.5885,23.2921,24.0885,16800,1),
(1,1,N'2025-02-13',24.7587,25.3799,24.2587,24.8799,17000,1),
(1,1,N'2025-02-14',25.7738,26.2738,25.1084,25.6084,17200,1),
(1,1,N'2025-02-17',26.351,26.851,25.551,26.051,17400,1),
(1,1,N'2025-02-18',26.2433,26.7433,25.5846,26.0846,17600,1),
(1,1,N'2025-02-19',25.6003,26.2288,25.1003,25.7288,17800,1),
(1,2,N'2025-01-02',25.364,25.864,24.5912,25.0912,12000,1),
(1,2,N'2025-01-03',24.7509,25.2509,24.2086,24.7086,12200,1),
(1,2,N'2025-01-06',23.883,24.61,23.383,24.11,12400,1),
(1,2,N'2025-01-07',23.2481,24.0358,22.7481,23.5358,12600,1),
(1,2,N'2025-01-08',23.1343,23.7181,22.6343,23.2181,12800,1),
(1,2,N'2025-01-09',23.4964,23.9964,22.7993,23.2993,13000,1),
(1,2,N'2025-01-10',24.0793,24.5793,23.2825,23.7825,13200,1),
(1,2,N'2025-01-13',24.6539,25.1539,24.0303,24.5303,13400,1),
(1,2,N'2025-01-14',25.1497,25.8129,24.6497,25.3129,13600,1),
(1,2,N'2025-01-15',25.5884,26.3884,25.0884,25.8884,13800,1),
(1,2,N'2025-01-16',25.9262,26.5872,25.4262,26.0872,14000,1),
(1,2,N'2025-01-17',25.9974,26.4974,25.3713,25.8713,14200,1),
(1,2,N'2025-01-20',25.6447,26.1447,24.8475,25.3475,14400,1),
(1,2,N'2025-01-21',24.9253,25.4253,24.2302,24.7302,14600,1),
(1,2,N'2025-01-22',24.1802,24.7666,23.6802,24.2666,14800,1),
(1,2,N'2025-01-23',23.8616,24.65,23.3616,24.15,15000,1),
(1,2,N'2025-01-24',24.2273,24.9526,23.7273,24.4526,15200,1),
(1,2,N'2025-01-27',25.1451,25.6451,24.6001,25.1001,15400,1),
(1,2,N'2025-01-28',26.1717,26.6717,25.3978,25.8978,15600,1),
(1,2,N'2025-01-29',26.8495,27.3495,26.0985,26.5985,15800,1),
(1,2,N'2025-01-30',26.986,27.4887,26.486,26.9887,16000,1),
(1,2,N'2025-01-31',26.7098,27.4637,26.2098,26.9637,16200,1),
(1,2,N'2025-02-03',26.292,27.0637,25.792,26.5637,16400,1),
(1,2,N'2025-02-04',25.92,26.4597,25.42,25.9597,16600,1),
(1,2,N'2025-02-05',25.6231,26.1231,24.8943,25.3943,16800,1),
(1,2,N'2025-02-06',25.3832,25.8832,24.5963,25.0963,17000,1),
(1,2,N'2025-02-07',25.2827,25.7827,24.7014,25.2014,17200,1),
(1,2,N'2025-02-10',25.5051,26.2042,25.0051,25.7042,17400,1),
(1,2,N'2025-02-11',26.1642,26.9606,25.6642,26.4606,17600,1),
(1,2,N'2025-02-12',27.1165,27.7377,26.6165,27.2377,17800,1),
(1,2,N'2025-02-13',27.9609,28.4609,27.2955,27.7955,18000,1),
(1,2,N'2025-02-14',28.2707,28.7707,27.4707,27.9707,18200,1),
(1,2,N'2025-02-17',27.8921,28.3921,27.2334,27.7334,18400,1),
(1,2,N'2025-02-18',27.0695,27.698,26.5695,27.198,18600,1),
(1,2,N'2025-02-19',26.2854,27.0829,25.7854,26.5829,18800,1),
(1,3,N'2025-01-02',26.2116,26.7116,25.6693,26.1693,13000,1),
(1,3,N'2025-01-03',25.332,26.059,24.832,25.559,13200,1),
(1,3,N'2025-01-06',24.8464,25.6341,24.3464,25.1341,13400,1),
(1,3,N'2025-01-07',24.9908,25.5746,24.4908,25.0746,13600,1),
(1,3,N'2025-01-08',25.6298,26.1298,24.9327,25.4327,13800,1),
(1,3,N'2025-01-09',26.4115,26.9115,25.6147,26.1147,14000,1),
(1,3,N'2025-01-10',27.0374,27.5374,26.4138,26.9138,14200,1),
(1,3,N'2025-01-13',27.4192,28.0824,26.9192,27.5824,14400,1),
(1,3,N'2025-01-14',27.6183,28.4183,27.1183,27.9183,14600,1),
(1,3,N'2025-01-15',27.6745,28.3355,27.1745,27.8355,14800,1),
(1,3,N'2025-01-16',27.5206,28.0206,26.8945,27.3945,15000,1),
(1,3,N'2025-01-17',27.078,27.578,26.2808,26.7808,15200,1),
(1,3,N'2025-01-20',26.4353,26.9353,25.7402,26.2402,15400,1),
(1,3,N'2025-01-21',25.9065,26.4929,25.4065,25.9929,15600,1),
(1,3,N'2025-01-22',25.8684,26.6568,25.3684,26.1568,15800,1),
(1,3,N'2025-01-23',26.4808,27.2061,25.9808,26.7061,16000,1),
(1,3,N'2025-01-24',27.5253,28.0253,26.9803,27.4803,16200,1),
(1,3,N'2025-01-27',28.5144,29.0144,27.7405,28.2405,16400,1),
(1,3,N'2025-01-28',29.0034,29.5034,28.2524,28.7524,16600,1),
(1,3,N'2025-01-29',28.8661,29.3688,28.3661,28.8688,16800,1),
(1,3,N'2025-01-30',28.3264,29.0803,27.8264,28.5803,17000,1),
(1,3,N'2025-01-31',27.7476,28.5193,27.2476,28.0193,17200,1),
(1,3,N'2025-02-03',27.3734,27.9131,26.8734,27.4131,17400,1),
(1,3,N'2025-02-04',27.2337,27.7337,26.5049,27.0049,17600,1),
(1,3,N'2025-02-05',27.2557,27.7557,26.4688,26.9688,17800,1),
(1,3,N'2025-02-06',27.4301,27.9301,26.8488,27.3488,18000,1),
(1,3,N'2025-02-07',27.8445,28.5436,27.3445,28.0436,18200,1),
(1,3,N'2025-02-10',28.5456,29.342,28.0456,28.842,18400,1),
(1,3,N'2025-02-11',29.3752,29.9964,28.8752,29.4964,18600,1),
(1,3,N'2025-02-12',29.9752,30.4752,29.3098,29.8098,18800,1),
(1,3,N'2025-02-13',30.004,30.504,29.204,29.704,19000,1),
(1,3,N'2025-02-14',29.4062,29.9062,28.7475,29.2475,19200,1),
(1,3,N'2025-02-17',28.5027,29.1312,28.0027,28.6312,19400,1),
(1,3,N'2025-02-18',27.8043,28.6018,27.3043,28.1018,19600,1),
(1,3,N'2025-02-19',27.6826,28.3757,27.1826,27.8757,19800,1),
(1,4,N'2025-01-02',26.8648,27.5918,26.3648,27.0918,14000,1),
(1,4,N'2025-01-03',26.6099,27.3976,26.1099,26.8976,14200,1),
(1,4,N'2025-01-06',27.0361,27.6199,26.5361,27.1199,14400,1),
(1,4,N'2025-01-07',27.9096,28.4096,27.2125,27.7125,14600,1),
(1,4,N'2025-01-08',28.7967,29.2967,27.9999,28.4999,14800,1),
(1,4,N'2025-01-09',29.362,29.862,28.7384,29.2384,15000,1),
(1,4,N'2025-01-10',29.5383,30.2015,29.0383,29.7015,15200,1),
(1,4,N'2025-01-13',29.4589,30.2589,28.9589,29.7589,15400,1),
(1,4,N'2025-01-14',29.2609,29.9219,28.7609,29.4219,15600,1),
(1,4,N'2025-01-15',28.9658,29.4658,28.3397,28.8397,15800,1),
(1,4,N'2025-01-16',28.5444,29.0444,27.7472,28.2472,16000,1),
(1,4,N'2025-01-17',28.0778,28.5778,27.3827,27.8827,16200,1),
(1,4,N'2025-01-20',27.8186,28.405,27.3186,27.905,16400,1),
(1,4,N'2025-01-21',28.0494,28.8378,27.5494,28.3378,16600,1),
(1,4,N'2025-01-22',28.836,29.5613,28.336,29.0613,16800,1),
(1,4,N'2025-01-23',29.8992,30.3992,29.3542,29.8542,17000,1),
(1,4,N'2025-01-24',30.7449,31.2449,29.971,30.471,17200,1),
(1,4,N'2025-01-27',30.9786,31.4786,30.2276,30.7276,17400,1),
(1,4,N'2025-01-28',30.5632,31.0659,30.0632,30.5659,17600,1),
(1,4,N'2025-01-29',29.8198,30.5737,29.3198,30.0737,17800,1),
(1,4,N'2025-01-30',29.1828,29.9545,28.6828,29.4545,18000,1),
(1,4,N'2025-01-31',28.9163,29.456,28.4163,28.956,18200,1),
(1,4,N'2025-02-03',29.0125,29.5125,28.2837,28.7837,18400,1),
(1,4,N'2025-02-04',29.3163,29.8163,28.5294,29.0294,18600,1),
(1,4,N'2025-02-05',29.7198,30.2198,29.1385,29.6385,18800,1),
(1,4,N'2025-02-06',30.2308,30.9299,29.7308,30.4299,19000,1),
(1,4,N'2025-02-07',30.862,31.6584,30.362,31.1584,19200,1),
(1,4,N'2025-02-10',31.4798,32.101,30.9798,31.601,19400,1),
(1,4,N'2025-02-11',31.8,32.3,31.1346,31.6346,19600,1),
(1,4,N'2025-02-12',31.5788,32.0788,30.7788,31.2788,19800,1),
(1,4,N'2025-02-13',30.8481,31.3481,30.1894,30.6894,20000,1),
(1,4,N'2025-02-14',29.9752,30.6037,29.4752,30.1037,20200,1),
(1,4,N'2025-02-17',29.4602,30.2577,28.9602,29.7577,20400,1),
(1,4,N'2025-02-18',29.6107,30.3038,29.1107,29.8038,20600,1),
(1,4,N'2025-02-19',30.3462,30.8462,29.7573,30.2573,20800,1),
(1,5,N'2025-01-02',28.5616,29.3493,28.0616,28.8493,15000,1),
(1,5,N'2025-01-03',29.2487,29.8325,28.7487,29.3325,15200,1),
(1,5,N'2025-01-06',30.2774,30.7774,29.5803,30.0803,15400,1),
(1,5,N'2025-01-07',31.1597,31.6597,30.3629,30.8629,15600,1),
(1,5,N'2025-01-08',31.562,32.062,30.9384,31.4384,15800,1),
(1,5,N'2025-01-09',31.474,32.1372,30.974,31.6372,16000,1),
(1,5,N'2025-01-10',31.1213,31.9213,30.6213,31.4213,16200,1),
(1,5,N'2025-01-13',30.7365,31.3975,30.2365,30.8975,16400,1),
(1,5,N'2025-01-14',30.4063,30.9063,29.7802,30.2802,16600,1),
(1,5,N'2025-01-15',30.1138,30.6138,29.3166,29.8166,16800,1)
) v([DatasetId],[StockId],[TradeDate],[OpenPrice],[HighPrice],[LowPrice],[ClosePrice],[Volume],[BatchId]) ON d.[DatasetId]=v.[DatasetId] AND d.[StockId]=v.[StockId] AND d.[TradeDate]=v.[TradeDate] WHERE EXISTS(SELECT d.[DatasetId],d.[StockId],d.[TradeDate],d.[OpenPrice],d.[HighPrice],d.[LowPrice],d.[ClosePrice],d.[Volume],d.[BatchId] EXCEPT SELECT v.[DatasetId],v.[StockId],v.[TradeDate],v.[OpenPrice],v.[HighPrice],v.[LowPrice],v.[ClosePrice],v.[Volume],v.[BatchId])) THROW 51100,N'Import conflict: DailyPrice',1;
 INSERT dbo.[DailyPrice]([DatasetId],[StockId],[TradeDate],[OpenPrice],[HighPrice],[LowPrice],[ClosePrice],[Volume],[BatchId]) SELECT v.[DatasetId],v.[StockId],v.[TradeDate],v.[OpenPrice],v.[HighPrice],v.[LowPrice],v.[ClosePrice],v.[Volume],v.[BatchId] FROM (VALUES
(1,1,N'2025-01-02',23.2622,23.7622,22.5098,23.0098,11000,1),
(1,1,N'2025-01-03',23.5623,24.0623,22.7895,23.2895,11200,1),
(1,1,N'2025-01-06',23.1925,23.6925,22.6502,23.1502,11400,1),
(1,1,N'2025-01-07',22.445,23.172,21.945,22.672,11600,1),
(1,1,N'2025-01-08',21.7657,22.5534,21.2657,22.0534,11800,1),
(1,1,N'2025-01-09',21.458,22.0418,20.958,21.5418,12000,1),
(1,1,N'2025-01-10',21.5447,22.0447,20.8476,21.3476,12200,1),
(1,1,N'2025-01-13',21.8667,22.3667,21.0699,21.5699,12400,1),
(1,1,N'2025-01-14',22.2861,22.7861,21.6625,22.1625,12600,1),
(1,1,N'2025-01-15',22.7867,23.4499,22.2867,22.9499,12800,1),
(1,1,N'2025-01-16',23.3884,24.1884,22.8884,23.6884,13000,1),
(1,1,N'2025-01-17',23.9905,24.6515,23.4905,24.1515,13200,1),
(1,1,N'2025-01-20',24.335,24.835,23.7089,24.2089,13400,1),
(1,1,N'2025-01-21',24.1691,24.6691,23.3719,23.8719,13600,1),
(1,1,N'2025-01-22',23.4848,23.9848,22.7897,23.2897,13800,1),
(1,1,N'2025-01-23',22.6108,23.1972,22.1108,22.6972,14000,1),
(1,1,N'2025-01-24',22.0443,22.8327,21.5443,22.3327,14200,1),
(1,1,N'2025-01-27',22.1297,22.855,21.6297,22.355,14400,1),
(1,1,N'2025-01-28',22.8328,23.3328,22.2878,22.7878,14600,1),
(1,1,N'2025-01-29',23.7852,24.2852,23.0113,23.5113,14800,1),
(1,1,N'2025-01-30',24.5552,25.0552,23.8042,24.3042,15000,1),
(1,1,N'2025-01-31',24.9183,25.421,24.4183,24.921,15200,1),
(1,1,N'2025-02-03',24.9237,25.6776,24.4237,25.1776,15400,1),
(1,1,N'2025-02-04',24.7442,25.5159,24.2442,25.0159,15600,1),
(1,1,N'2025-02-05',24.484,25.0237,23.984,24.5237,15800,1),
(1,1,N'2025-02-06',24.1333,24.6333,23.4045,23.9045,16000,1),
(1,1,N'2025-02-07',23.6929,24.1929,22.906,23.406,16200,1),
(1,1,N'2025-02-10',23.315,23.815,22.7337,23.2337,16400,1),
(1,1,N'2025-02-11',23.2803,23.9794,22.7803,23.4794,16600,1),
(1,1,N'2025-02-12',23.7921,24.5885,23.2921,24.0885,16800,1),
(1,1,N'2025-02-13',24.7587,25.3799,24.2587,24.8799,17000,1),
(1,1,N'2025-02-14',25.7738,26.2738,25.1084,25.6084,17200,1),
(1,1,N'2025-02-17',26.351,26.851,25.551,26.051,17400,1),
(1,1,N'2025-02-18',26.2433,26.7433,25.5846,26.0846,17600,1),
(1,1,N'2025-02-19',25.6003,26.2288,25.1003,25.7288,17800,1),
(1,2,N'2025-01-02',25.364,25.864,24.5912,25.0912,12000,1),
(1,2,N'2025-01-03',24.7509,25.2509,24.2086,24.7086,12200,1),
(1,2,N'2025-01-06',23.883,24.61,23.383,24.11,12400,1),
(1,2,N'2025-01-07',23.2481,24.0358,22.7481,23.5358,12600,1),
(1,2,N'2025-01-08',23.1343,23.7181,22.6343,23.2181,12800,1),
(1,2,N'2025-01-09',23.4964,23.9964,22.7993,23.2993,13000,1),
(1,2,N'2025-01-10',24.0793,24.5793,23.2825,23.7825,13200,1),
(1,2,N'2025-01-13',24.6539,25.1539,24.0303,24.5303,13400,1),
(1,2,N'2025-01-14',25.1497,25.8129,24.6497,25.3129,13600,1),
(1,2,N'2025-01-15',25.5884,26.3884,25.0884,25.8884,13800,1),
(1,2,N'2025-01-16',25.9262,26.5872,25.4262,26.0872,14000,1),
(1,2,N'2025-01-17',25.9974,26.4974,25.3713,25.8713,14200,1),
(1,2,N'2025-01-20',25.6447,26.1447,24.8475,25.3475,14400,1),
(1,2,N'2025-01-21',24.9253,25.4253,24.2302,24.7302,14600,1),
(1,2,N'2025-01-22',24.1802,24.7666,23.6802,24.2666,14800,1),
(1,2,N'2025-01-23',23.8616,24.65,23.3616,24.15,15000,1),
(1,2,N'2025-01-24',24.2273,24.9526,23.7273,24.4526,15200,1),
(1,2,N'2025-01-27',25.1451,25.6451,24.6001,25.1001,15400,1),
(1,2,N'2025-01-28',26.1717,26.6717,25.3978,25.8978,15600,1),
(1,2,N'2025-01-29',26.8495,27.3495,26.0985,26.5985,15800,1),
(1,2,N'2025-01-30',26.986,27.4887,26.486,26.9887,16000,1),
(1,2,N'2025-01-31',26.7098,27.4637,26.2098,26.9637,16200,1),
(1,2,N'2025-02-03',26.292,27.0637,25.792,26.5637,16400,1),
(1,2,N'2025-02-04',25.92,26.4597,25.42,25.9597,16600,1),
(1,2,N'2025-02-05',25.6231,26.1231,24.8943,25.3943,16800,1),
(1,2,N'2025-02-06',25.3832,25.8832,24.5963,25.0963,17000,1),
(1,2,N'2025-02-07',25.2827,25.7827,24.7014,25.2014,17200,1),
(1,2,N'2025-02-10',25.5051,26.2042,25.0051,25.7042,17400,1),
(1,2,N'2025-02-11',26.1642,26.9606,25.6642,26.4606,17600,1),
(1,2,N'2025-02-12',27.1165,27.7377,26.6165,27.2377,17800,1),
(1,2,N'2025-02-13',27.9609,28.4609,27.2955,27.7955,18000,1),
(1,2,N'2025-02-14',28.2707,28.7707,27.4707,27.9707,18200,1),
(1,2,N'2025-02-17',27.8921,28.3921,27.2334,27.7334,18400,1),
(1,2,N'2025-02-18',27.0695,27.698,26.5695,27.198,18600,1),
(1,2,N'2025-02-19',26.2854,27.0829,25.7854,26.5829,18800,1),
(1,3,N'2025-01-02',26.2116,26.7116,25.6693,26.1693,13000,1),
(1,3,N'2025-01-03',25.332,26.059,24.832,25.559,13200,1),
(1,3,N'2025-01-06',24.8464,25.6341,24.3464,25.1341,13400,1),
(1,3,N'2025-01-07',24.9908,25.5746,24.4908,25.0746,13600,1),
(1,3,N'2025-01-08',25.6298,26.1298,24.9327,25.4327,13800,1),
(1,3,N'2025-01-09',26.4115,26.9115,25.6147,26.1147,14000,1),
(1,3,N'2025-01-10',27.0374,27.5374,26.4138,26.9138,14200,1),
(1,3,N'2025-01-13',27.4192,28.0824,26.9192,27.5824,14400,1),
(1,3,N'2025-01-14',27.6183,28.4183,27.1183,27.9183,14600,1),
(1,3,N'2025-01-15',27.6745,28.3355,27.1745,27.8355,14800,1),
(1,3,N'2025-01-16',27.5206,28.0206,26.8945,27.3945,15000,1),
(1,3,N'2025-01-17',27.078,27.578,26.2808,26.7808,15200,1),
(1,3,N'2025-01-20',26.4353,26.9353,25.7402,26.2402,15400,1),
(1,3,N'2025-01-21',25.9065,26.4929,25.4065,25.9929,15600,1),
(1,3,N'2025-01-22',25.8684,26.6568,25.3684,26.1568,15800,1),
(1,3,N'2025-01-23',26.4808,27.2061,25.9808,26.7061,16000,1),
(1,3,N'2025-01-24',27.5253,28.0253,26.9803,27.4803,16200,1),
(1,3,N'2025-01-27',28.5144,29.0144,27.7405,28.2405,16400,1),
(1,3,N'2025-01-28',29.0034,29.5034,28.2524,28.7524,16600,1),
(1,3,N'2025-01-29',28.8661,29.3688,28.3661,28.8688,16800,1),
(1,3,N'2025-01-30',28.3264,29.0803,27.8264,28.5803,17000,1),
(1,3,N'2025-01-31',27.7476,28.5193,27.2476,28.0193,17200,1),
(1,3,N'2025-02-03',27.3734,27.9131,26.8734,27.4131,17400,1),
(1,3,N'2025-02-04',27.2337,27.7337,26.5049,27.0049,17600,1),
(1,3,N'2025-02-05',27.2557,27.7557,26.4688,26.9688,17800,1),
(1,3,N'2025-02-06',27.4301,27.9301,26.8488,27.3488,18000,1),
(1,3,N'2025-02-07',27.8445,28.5436,27.3445,28.0436,18200,1),
(1,3,N'2025-02-10',28.5456,29.342,28.0456,28.842,18400,1),
(1,3,N'2025-02-11',29.3752,29.9964,28.8752,29.4964,18600,1),
(1,3,N'2025-02-12',29.9752,30.4752,29.3098,29.8098,18800,1),
(1,3,N'2025-02-13',30.004,30.504,29.204,29.704,19000,1),
(1,3,N'2025-02-14',29.4062,29.9062,28.7475,29.2475,19200,1),
(1,3,N'2025-02-17',28.5027,29.1312,28.0027,28.6312,19400,1),
(1,3,N'2025-02-18',27.8043,28.6018,27.3043,28.1018,19600,1),
(1,3,N'2025-02-19',27.6826,28.3757,27.1826,27.8757,19800,1),
(1,4,N'2025-01-02',26.8648,27.5918,26.3648,27.0918,14000,1),
(1,4,N'2025-01-03',26.6099,27.3976,26.1099,26.8976,14200,1),
(1,4,N'2025-01-06',27.0361,27.6199,26.5361,27.1199,14400,1),
(1,4,N'2025-01-07',27.9096,28.4096,27.2125,27.7125,14600,1),
(1,4,N'2025-01-08',28.7967,29.2967,27.9999,28.4999,14800,1),
(1,4,N'2025-01-09',29.362,29.862,28.7384,29.2384,15000,1),
(1,4,N'2025-01-10',29.5383,30.2015,29.0383,29.7015,15200,1),
(1,4,N'2025-01-13',29.4589,30.2589,28.9589,29.7589,15400,1),
(1,4,N'2025-01-14',29.2609,29.9219,28.7609,29.4219,15600,1),
(1,4,N'2025-01-15',28.9658,29.4658,28.3397,28.8397,15800,1),
(1,4,N'2025-01-16',28.5444,29.0444,27.7472,28.2472,16000,1),
(1,4,N'2025-01-17',28.0778,28.5778,27.3827,27.8827,16200,1),
(1,4,N'2025-01-20',27.8186,28.405,27.3186,27.905,16400,1),
(1,4,N'2025-01-21',28.0494,28.8378,27.5494,28.3378,16600,1),
(1,4,N'2025-01-22',28.836,29.5613,28.336,29.0613,16800,1),
(1,4,N'2025-01-23',29.8992,30.3992,29.3542,29.8542,17000,1),
(1,4,N'2025-01-24',30.7449,31.2449,29.971,30.471,17200,1),
(1,4,N'2025-01-27',30.9786,31.4786,30.2276,30.7276,17400,1),
(1,4,N'2025-01-28',30.5632,31.0659,30.0632,30.5659,17600,1),
(1,4,N'2025-01-29',29.8198,30.5737,29.3198,30.0737,17800,1),
(1,4,N'2025-01-30',29.1828,29.9545,28.6828,29.4545,18000,1),
(1,4,N'2025-01-31',28.9163,29.456,28.4163,28.956,18200,1),
(1,4,N'2025-02-03',29.0125,29.5125,28.2837,28.7837,18400,1),
(1,4,N'2025-02-04',29.3163,29.8163,28.5294,29.0294,18600,1),
(1,4,N'2025-02-05',29.7198,30.2198,29.1385,29.6385,18800,1),
(1,4,N'2025-02-06',30.2308,30.9299,29.7308,30.4299,19000,1),
(1,4,N'2025-02-07',30.862,31.6584,30.362,31.1584,19200,1),
(1,4,N'2025-02-10',31.4798,32.101,30.9798,31.601,19400,1),
(1,4,N'2025-02-11',31.8,32.3,31.1346,31.6346,19600,1),
(1,4,N'2025-02-12',31.5788,32.0788,30.7788,31.2788,19800,1),
(1,4,N'2025-02-13',30.8481,31.3481,30.1894,30.6894,20000,1),
(1,4,N'2025-02-14',29.9752,30.6037,29.4752,30.1037,20200,1),
(1,4,N'2025-02-17',29.4602,30.2577,28.9602,29.7577,20400,1),
(1,4,N'2025-02-18',29.6107,30.3038,29.1107,29.8038,20600,1),
(1,4,N'2025-02-19',30.3462,30.8462,29.7573,30.2573,20800,1),
(1,5,N'2025-01-02',28.5616,29.3493,28.0616,28.8493,15000,1),
(1,5,N'2025-01-03',29.2487,29.8325,28.7487,29.3325,15200,1),
(1,5,N'2025-01-06',30.2774,30.7774,29.5803,30.0803,15400,1),
(1,5,N'2025-01-07',31.1597,31.6597,30.3629,30.8629,15600,1),
(1,5,N'2025-01-08',31.562,32.062,30.9384,31.4384,15800,1),
(1,5,N'2025-01-09',31.474,32.1372,30.974,31.6372,16000,1),
(1,5,N'2025-01-10',31.1213,31.9213,30.6213,31.4213,16200,1),
(1,5,N'2025-01-13',30.7365,31.3975,30.2365,30.8975,16400,1),
(1,5,N'2025-01-14',30.4063,30.9063,29.7802,30.2802,16600,1),
(1,5,N'2025-01-15',30.1138,30.6138,29.3166,29.8166,16800,1)
) v([DatasetId],[StockId],[TradeDate],[OpenPrice],[HighPrice],[LowPrice],[ClosePrice],[Volume],[BatchId]) WHERE NOT EXISTS(SELECT 1 FROM dbo.[DailyPrice] d WITH(UPDLOCK,HOLDLOCK) WHERE d.[DatasetId]=v.[DatasetId] AND d.[StockId]=v.[StockId] AND d.[TradeDate]=v.[TradeDate]);
 SET @Added=@Added+@@ROWCOUNT;
 IF EXISTS(SELECT 1 FROM dbo.[DailyPrice] d JOIN (VALUES
(1,5,N'2025-01-16',29.8951,30.3951,29.2,29.7,17000,1),
(1,5,N'2025-01-17',29.9162,30.5026,29.4162,30.0026,17200,1),
(1,5,N'2025-01-20',30.3617,31.1501,29.8617,30.6501,17400,1),
(1,5,N'2025-01-21',31.2225,31.9478,30.7225,31.4478,17600,1),
(1,5,N'2025-01-22',32.1935,32.6935,31.6485,32.1485,17800,1),
(1,5,N'2025-01-23',32.8126,33.3126,32.0387,32.5387,18000,1),
(1,5,N'2025-01-24',32.7647,33.2647,32.0137,32.5137,18200,1),
(1,5,N'2025-01-27',32.111,32.6137,31.611,32.1137,18400,1),
(1,5,N'2025-01-28',31.2558,32.0097,30.7558,31.5097,18600,1),
(1,5,N'2025-01-29',30.6726,31.4443,30.1726,30.9443,18800,1),
(1,5,N'2025-01-30',30.6066,31.1463,30.1066,30.6463,19000,1),
(1,5,N'2025-01-31',30.9802,31.4802,30.2514,30.7514,19200,1),
(1,5,N'2025-02-03',31.5411,32.0411,30.7542,31.2542,19400,1),
(1,5,N'2025-02-04',32.0919,32.5919,31.5106,32.0106,19600,1),
(1,5,N'2025-02-05',32.5886,33.2877,32.0886,32.7877,19800,1),
(1,5,N'2025-02-06',33.0491,33.8455,32.5491,33.3455,20000,1),
(1,5,N'2025-02-07',33.3995,34.0207,32.8995,33.5207,20200,1),
(1,5,N'2025-02-10',33.4488,33.9488,32.7834,33.2834,20400,1),
(1,5,N'2025-02-11',33.048,33.548,32.248,32.748,20600,1),
(1,5,N'2025-02-12',32.2916,32.7916,31.6329,32.1329,20800,1),
(1,5,N'2025-02-13',31.556,32.1845,31.056,31.6845,21000,1),
(1,5,N'2025-02-14',31.2934,32.0909,30.7934,31.5909,21200,1),
(1,5,N'2025-02-17',31.723,32.4161,31.223,31.9161,21400,1),
(1,5,N'2025-02-18',32.6669,33.1669,32.078,32.578,21600,1),
(1,5,N'2025-02-19',33.666,34.166,32.8769,33.3769,21800,1),
(1,6,N'2025-01-02',31.5809,32.1647,31.0809,31.6647,16000,1),
(1,6,N'2025-01-03',32.6609,33.1609,31.9638,32.4638,16200,1),
(1,6,N'2025-01-06',33.4292,33.9292,32.6324,33.1324,16400,1),
(1,6,N'2025-01-07',33.5919,34.0919,32.9683,33.4683,16600,1),
(1,6,N'2025-01-08',33.2223,33.8855,32.7223,33.3855,16800,1),
(1,6,N'2025-01-09',32.6445,33.4445,32.1445,32.9445,17000,1),
(1,6,N'2025-01-10',32.1698,32.8308,31.6698,32.3308,17200,1),
(1,6,N'2025-01-13',31.9163,32.4163,31.2902,31.7902,17400,1),
(1,6,N'2025-01-14',31.8401,32.3401,31.0429,31.5429,17600,1),
(1,6,N'2025-01-15',31.9019,32.4019,31.2068,31.7068,17800,1),
(1,6,N'2025-01-16',32.1697,32.7561,31.6697,32.2561,18000,1),
(1,6,N'2025-01-17',32.7419,33.5303,32.2419,33.0303,18200,1),
(1,6,N'2025-01-20',33.5652,34.2905,33.0652,33.7905,18400,1),
(1,6,N'2025-01-21',34.3474,34.8474,33.8024,34.3024,18600,1),
(1,6,N'2025-01-22',34.6927,35.1927,33.9188,34.4188,18800,1),
(1,6,N'2025-01-23',34.3813,34.8813,33.6303,34.1303,19000,1),
(1,6,N'2025-01-24',33.5666,34.0693,33.0666,33.5693,19200,1),
(1,6,N'2025-01-27',32.7092,33.4631,32.2092,32.9631,19400,1),
(1,6,N'2025-01-28',32.2832,33.0549,31.7832,32.5549,19600,1),
(1,6,N'2025-01-29',32.4791,33.0188,31.9791,32.5188,19800,1),
(1,6,N'2025-01-30',33.1276,33.6276,32.3988,32.8988,20000,1),
(1,6,N'2025-01-31',33.8805,34.3805,33.0936,33.5936,20200,1),
(1,6,N'2025-02-03',34.4733,34.9733,33.892,34.392,20400,1),
(1,6,N'2025-02-04',34.8473,35.5464,34.3473,35.0464,20600,1),
(1,6,N'2025-02-05',35.0634,35.8598,34.5634,35.3598,20800,1),
(1,6,N'2025-02-06',35.1328,35.754,34.6328,35.254,21000,1),
(1,6,N'2025-02-07',34.9629,35.4629,34.2975,34.7975,21200,1),
(1,6,N'2025-02-10',34.4812,34.9812,33.6812,34.1812,21400,1),
(1,6,N'2025-02-11',33.8105,34.3105,33.1518,33.6518,21600,1),
(1,6,N'2025-02-12',33.2972,33.9257,32.7972,33.4257,21800,1),
(1,6,N'2025-02-13',33.3158,34.1133,32.8158,33.6133,22000,1),
(1,6,N'2025-02-14',33.9874,34.6805,33.4874,34.1805,22200,1),
(1,6,N'2025-02-17',35.0495,35.5495,34.4606,34.9606,22400,1),
(1,6,N'2025-02-18',36.0017,36.5017,35.2126,35.7126,22600,1),
(1,6,N'2025-02-19',36.4286,36.9286,35.7051,36.2051,22800,1),
(1,7,N'2025-01-02',34.9855,35.4855,34.2884,34.7884,17000,1),
(1,7,N'2025-01-03',35.5483,36.0483,34.7515,35.2515,17200,1),
(1,7,N'2025-01-06',35.4325,35.9325,34.8089,35.3089,17400,1),
(1,7,N'2025-01-07',34.8087,35.4719,34.3087,34.9719,17600,1),
(1,7,N'2025-01-08',34.0897,34.8897,33.5897,34.3897,17800,1),
(1,7,N'2025-01-09',33.6362,34.2972,33.1362,33.7972,18000,1),
(1,7,N'2025-01-10',33.5588,34.0588,32.9327,33.4327,18200,1),
(1,7,N'2025-01-13',33.7522,34.2522,32.955,33.455,18400,1),
(1,7,N'2025-01-14',34.0829,34.5829,33.3878,33.8878,18600,1),
(1,7,N'2025-01-15',34.5249,35.1113,34.0249,34.6113,18800,1),
(1,7,N'2025-01-16',35.1158,35.9042,34.6158,35.4042,19000,1),
(1,7,N'2025-01-17',35.7957,36.521,35.2957,36.021,19200,1),
(1,7,N'2025-01-20',36.3226,36.8226,35.7776,36.2776,19400,1),
(1,7,N'2025-01-21',36.3898,36.8898,35.6159,36.1159,19600,1),
(1,7,N'2025-01-22',35.8747,36.3747,35.1237,35.6237,19800,1),
(1,7,N'2025-01-23',35.0018,35.5045,34.5018,35.0045,20000,1),
(1,7,N'2025-01-24',34.2521,35.006,33.7521,34.506,20200,1),
(1,7,N'2025-01-27',34.062,34.8337,33.562,34.3337,20400,1),
(1,7,N'2025-01-28',34.5397,35.0794,34.0397,34.5794,20600,1),
(1,7,N'2025-01-29',35.4173,35.9173,34.6885,35.1885,20800,1),
(1,7,N'2025-01-30',36.2668,36.7668,35.4799,35.9799,21000,1),
(1,7,N'2025-01-31',36.7897,37.2897,36.2084,36.7084,21200,1),
(1,7,N'2025-02-03',36.9519,37.651,36.4519,37.151,21400,1),
(1,7,N'2025-02-04',36.8882,37.6846,36.3882,37.1846,21600,1),
(1,7,N'2025-02-05',36.7076,37.3288,36.2076,36.8288,21800,1),
(1,7,N'2025-02-06',36.4048,36.9048,35.7394,36.2394,22000,1),
(1,7,N'2025-02-07',35.9537,36.4537,35.1537,35.6537,22200,1),
(1,7,N'2025-02-10',35.4664,35.9664,34.8077,35.3077,22400,1),
(1,7,N'2025-02-11',35.2253,35.8538,34.7253,35.3538,22600,1),
(1,7,N'2025-02-12',35.5098,36.3073,35.0098,35.8073,22800,1),
(1,7,N'2025-02-13',36.3481,37.0412,35.8481,36.5412,23000,1),
(1,7,N'2025-02-14',37.4194,37.9194,36.8305,37.3305,23200,1),
(1,7,N'2025-02-17',38.2202,38.7202,37.4311,37.9311,23400,1),
(1,7,N'2025-02-18',38.3879,38.8879,37.6644,38.1644,23600,1),
(1,7,N'2025-02-19',37.9329,38.4805,37.4329,37.9805,23800,1),
(1,8,N'2025-01-02',37.484,37.984,36.6872,37.1872,18000,1),
(1,8,N'2025-01-03',37.0949,37.5949,36.4713,36.9713,18200,1),
(1,8,N'2025-01-06',36.2843,36.9475,35.7843,36.4475,18400,1),
(1,8,N'2025-01-07',35.5302,36.3302,35.0302,35.8302,18600,1),
(1,8,N'2025-01-08',35.2056,35.8666,34.7056,35.3666,18800,1),
(1,8,N'2025-01-09',35.3761,35.8761,34.75,35.25,19000,1),
(1,8,N'2025-01-10',35.8498,36.3498,35.0526,35.5526,19200,1),
(1,8,N'2025-01-13',36.3952,36.8952,35.7001,36.2001,19400,1),
(1,8,N'2025-01-14',36.9114,37.4978,36.4114,36.9978,19600,1),
(1,8,N'2025-01-15',37.4101,38.1985,36.9101,37.6985,19800,1),
(1,8,N'2025-01-16',37.8634,38.5887,37.3634,38.0887,20000,1),
(1,8,N'2025-01-17',38.1087,38.6087,37.5637,38.0637,20200,1),
(1,8,N'2025-01-20',37.9376,38.4376,37.1637,37.6637,20400,1),
(1,8,N'2025-01-21',37.3107,37.8107,36.5597,37.0597,20600,1),
(1,8,N'2025-01-22',36.4916,36.9943,35.9916,36.4943,20800,1),
(1,8,N'2025-01-23',35.9424,36.6963,35.4424,36.1963,21000,1),
(1,8,N'2025-01-24',36.0297,36.8014,35.5297,36.3014,21200,1),
(1,8,N'2025-01-27',36.7645,37.3042,36.2645,36.8042,21400,1),
(1,8,N'2025-01-28',37.7894,38.2894,37.0606,37.5606,21600,1),
(1,8,N'2025-01-29',38.6246,39.1246,37.8377,38.3377,21800,1),
(1,8,N'2025-01-30',38.9768,39.4768,38.3955,38.8955,22000,1),
(1,8,N'2025-01-31',38.8716,39.5707,38.3716,39.0707,22200,1),
(1,8,N'2025-02-03',38.537,39.3334,38.037,38.8334,22400,1),
(1,8,N'2025-02-04',38.1768,38.798,37.6768,38.298,22600,1),
(1,8,N'2025-02-05',37.8483,38.3483,37.1829,37.6829,22800,1),
(1,8,N'2025-02-06',37.5345,38.0345,36.7345,37.2345,23000,1),
(1,8,N'2025-02-07',37.2996,37.7996,36.6409,37.1409,23200,1),
(1,8,N'2025-02-10',37.3376,37.9661,36.8376,37.4661,23400,1),
(1,8,N'2025-02-11',37.8305,38.628,37.3305,38.128,23600,1),
(1,8,N'2025-02-12',38.7338,39.4269,38.2338,38.9269,23800,1),
(1,8,N'2025-02-13',39.704,40.204,39.1151,39.6151,24000,1),
(1,8,N'2025-02-14',40.2727,40.7727,39.4836,39.9836,24200,1),
(1,8,N'2025-02-17',40.1586,40.6586,39.4351,39.9351,24400,1),
(1,8,N'2025-02-18',39.4705,40.0181,38.9705,39.5181,24600,1),
(1,8,N'2025-02-19',38.6346,39.4096,38.1346,38.9096,24800,1),
(2,1,N'2025-01-02',23262.2000,23762.2000,22509.8000,23009.8000,11000,2),
(2,1,N'2025-01-03',23562.3000,24062.3000,22789.5000,23289.5000,11200,2),
(2,1,N'2025-01-06',23192.5000,23692.5000,22650.2000,23150.2000,11400,2),
(2,1,N'2025-01-07',22445.000,23172.000,21945.000,22672.000,11600,2),
(2,1,N'2025-01-08',21765.7000,22553.4000,21265.7000,22053.4000,11800,2),
(2,1,N'2025-01-09',21458.000,22041.8000,20958.000,21541.8000,12000,2),
(2,1,N'2025-01-10',21544.7000,22044.7000,20847.6000,21347.6000,12200,2),
(2,1,N'2025-01-13',21866.7000,22366.7000,21069.9000,21569.9000,12400,2),
(2,1,N'2025-01-14',22286.1000,22786.1000,21662.5000,22162.5000,12600,2),
(2,1,N'2025-01-15',22786.7000,23449.9000,22286.7000,22949.9000,12800,2),
(2,1,N'2025-01-16',23388.4000,24188.4000,22888.4000,23688.4000,13000,2),
(2,1,N'2025-01-17',23990.5000,24651.5000,23490.5000,24151.5000,13200,2),
(2,1,N'2025-01-20',24335.000,24835.000,23708.9000,24208.9000,13400,2),
(2,1,N'2025-01-21',24169.1000,24669.1000,23371.9000,23871.9000,13600,2),
(2,1,N'2025-01-22',23484.8000,23984.8000,22789.7000,23289.7000,13800,2),
(2,1,N'2025-01-23',22610.8000,23197.2000,22110.8000,22697.2000,14000,2),
(2,1,N'2025-01-24',22044.3000,22832.7000,21544.3000,22332.7000,14200,2),
(2,1,N'2025-01-27',22129.7000,22855.000,21629.7000,22355.000,14400,2),
(2,1,N'2025-01-28',22832.8000,23332.8000,22287.8000,22787.8000,14600,2),
(2,1,N'2025-01-29',23785.2000,24285.2000,23011.3000,23511.3000,14800,2)
) v([DatasetId],[StockId],[TradeDate],[OpenPrice],[HighPrice],[LowPrice],[ClosePrice],[Volume],[BatchId]) ON d.[DatasetId]=v.[DatasetId] AND d.[StockId]=v.[StockId] AND d.[TradeDate]=v.[TradeDate] WHERE EXISTS(SELECT d.[DatasetId],d.[StockId],d.[TradeDate],d.[OpenPrice],d.[HighPrice],d.[LowPrice],d.[ClosePrice],d.[Volume],d.[BatchId] EXCEPT SELECT v.[DatasetId],v.[StockId],v.[TradeDate],v.[OpenPrice],v.[HighPrice],v.[LowPrice],v.[ClosePrice],v.[Volume],v.[BatchId])) THROW 51100,N'Import conflict: DailyPrice',1;
 INSERT dbo.[DailyPrice]([DatasetId],[StockId],[TradeDate],[OpenPrice],[HighPrice],[LowPrice],[ClosePrice],[Volume],[BatchId]) SELECT v.[DatasetId],v.[StockId],v.[TradeDate],v.[OpenPrice],v.[HighPrice],v.[LowPrice],v.[ClosePrice],v.[Volume],v.[BatchId] FROM (VALUES
(1,5,N'2025-01-16',29.8951,30.3951,29.2,29.7,17000,1),
(1,5,N'2025-01-17',29.9162,30.5026,29.4162,30.0026,17200,1),
(1,5,N'2025-01-20',30.3617,31.1501,29.8617,30.6501,17400,1),
(1,5,N'2025-01-21',31.2225,31.9478,30.7225,31.4478,17600,1),
(1,5,N'2025-01-22',32.1935,32.6935,31.6485,32.1485,17800,1),
(1,5,N'2025-01-23',32.8126,33.3126,32.0387,32.5387,18000,1),
(1,5,N'2025-01-24',32.7647,33.2647,32.0137,32.5137,18200,1),
(1,5,N'2025-01-27',32.111,32.6137,31.611,32.1137,18400,1),
(1,5,N'2025-01-28',31.2558,32.0097,30.7558,31.5097,18600,1),
(1,5,N'2025-01-29',30.6726,31.4443,30.1726,30.9443,18800,1),
(1,5,N'2025-01-30',30.6066,31.1463,30.1066,30.6463,19000,1),
(1,5,N'2025-01-31',30.9802,31.4802,30.2514,30.7514,19200,1),
(1,5,N'2025-02-03',31.5411,32.0411,30.7542,31.2542,19400,1),
(1,5,N'2025-02-04',32.0919,32.5919,31.5106,32.0106,19600,1),
(1,5,N'2025-02-05',32.5886,33.2877,32.0886,32.7877,19800,1),
(1,5,N'2025-02-06',33.0491,33.8455,32.5491,33.3455,20000,1),
(1,5,N'2025-02-07',33.3995,34.0207,32.8995,33.5207,20200,1),
(1,5,N'2025-02-10',33.4488,33.9488,32.7834,33.2834,20400,1),
(1,5,N'2025-02-11',33.048,33.548,32.248,32.748,20600,1),
(1,5,N'2025-02-12',32.2916,32.7916,31.6329,32.1329,20800,1),
(1,5,N'2025-02-13',31.556,32.1845,31.056,31.6845,21000,1),
(1,5,N'2025-02-14',31.2934,32.0909,30.7934,31.5909,21200,1),
(1,5,N'2025-02-17',31.723,32.4161,31.223,31.9161,21400,1),
(1,5,N'2025-02-18',32.6669,33.1669,32.078,32.578,21600,1),
(1,5,N'2025-02-19',33.666,34.166,32.8769,33.3769,21800,1),
(1,6,N'2025-01-02',31.5809,32.1647,31.0809,31.6647,16000,1),
(1,6,N'2025-01-03',32.6609,33.1609,31.9638,32.4638,16200,1),
(1,6,N'2025-01-06',33.4292,33.9292,32.6324,33.1324,16400,1),
(1,6,N'2025-01-07',33.5919,34.0919,32.9683,33.4683,16600,1),
(1,6,N'2025-01-08',33.2223,33.8855,32.7223,33.3855,16800,1),
(1,6,N'2025-01-09',32.6445,33.4445,32.1445,32.9445,17000,1),
(1,6,N'2025-01-10',32.1698,32.8308,31.6698,32.3308,17200,1),
(1,6,N'2025-01-13',31.9163,32.4163,31.2902,31.7902,17400,1),
(1,6,N'2025-01-14',31.8401,32.3401,31.0429,31.5429,17600,1),
(1,6,N'2025-01-15',31.9019,32.4019,31.2068,31.7068,17800,1),
(1,6,N'2025-01-16',32.1697,32.7561,31.6697,32.2561,18000,1),
(1,6,N'2025-01-17',32.7419,33.5303,32.2419,33.0303,18200,1),
(1,6,N'2025-01-20',33.5652,34.2905,33.0652,33.7905,18400,1),
(1,6,N'2025-01-21',34.3474,34.8474,33.8024,34.3024,18600,1),
(1,6,N'2025-01-22',34.6927,35.1927,33.9188,34.4188,18800,1),
(1,6,N'2025-01-23',34.3813,34.8813,33.6303,34.1303,19000,1),
(1,6,N'2025-01-24',33.5666,34.0693,33.0666,33.5693,19200,1),
(1,6,N'2025-01-27',32.7092,33.4631,32.2092,32.9631,19400,1),
(1,6,N'2025-01-28',32.2832,33.0549,31.7832,32.5549,19600,1),
(1,6,N'2025-01-29',32.4791,33.0188,31.9791,32.5188,19800,1),
(1,6,N'2025-01-30',33.1276,33.6276,32.3988,32.8988,20000,1),
(1,6,N'2025-01-31',33.8805,34.3805,33.0936,33.5936,20200,1),
(1,6,N'2025-02-03',34.4733,34.9733,33.892,34.392,20400,1),
(1,6,N'2025-02-04',34.8473,35.5464,34.3473,35.0464,20600,1),
(1,6,N'2025-02-05',35.0634,35.8598,34.5634,35.3598,20800,1),
(1,6,N'2025-02-06',35.1328,35.754,34.6328,35.254,21000,1),
(1,6,N'2025-02-07',34.9629,35.4629,34.2975,34.7975,21200,1),
(1,6,N'2025-02-10',34.4812,34.9812,33.6812,34.1812,21400,1),
(1,6,N'2025-02-11',33.8105,34.3105,33.1518,33.6518,21600,1),
(1,6,N'2025-02-12',33.2972,33.9257,32.7972,33.4257,21800,1),
(1,6,N'2025-02-13',33.3158,34.1133,32.8158,33.6133,22000,1),
(1,6,N'2025-02-14',33.9874,34.6805,33.4874,34.1805,22200,1),
(1,6,N'2025-02-17',35.0495,35.5495,34.4606,34.9606,22400,1),
(1,6,N'2025-02-18',36.0017,36.5017,35.2126,35.7126,22600,1),
(1,6,N'2025-02-19',36.4286,36.9286,35.7051,36.2051,22800,1),
(1,7,N'2025-01-02',34.9855,35.4855,34.2884,34.7884,17000,1),
(1,7,N'2025-01-03',35.5483,36.0483,34.7515,35.2515,17200,1),
(1,7,N'2025-01-06',35.4325,35.9325,34.8089,35.3089,17400,1),
(1,7,N'2025-01-07',34.8087,35.4719,34.3087,34.9719,17600,1),
(1,7,N'2025-01-08',34.0897,34.8897,33.5897,34.3897,17800,1),
(1,7,N'2025-01-09',33.6362,34.2972,33.1362,33.7972,18000,1),
(1,7,N'2025-01-10',33.5588,34.0588,32.9327,33.4327,18200,1),
(1,7,N'2025-01-13',33.7522,34.2522,32.955,33.455,18400,1),
(1,7,N'2025-01-14',34.0829,34.5829,33.3878,33.8878,18600,1),
(1,7,N'2025-01-15',34.5249,35.1113,34.0249,34.6113,18800,1),
(1,7,N'2025-01-16',35.1158,35.9042,34.6158,35.4042,19000,1),
(1,7,N'2025-01-17',35.7957,36.521,35.2957,36.021,19200,1),
(1,7,N'2025-01-20',36.3226,36.8226,35.7776,36.2776,19400,1),
(1,7,N'2025-01-21',36.3898,36.8898,35.6159,36.1159,19600,1),
(1,7,N'2025-01-22',35.8747,36.3747,35.1237,35.6237,19800,1),
(1,7,N'2025-01-23',35.0018,35.5045,34.5018,35.0045,20000,1),
(1,7,N'2025-01-24',34.2521,35.006,33.7521,34.506,20200,1),
(1,7,N'2025-01-27',34.062,34.8337,33.562,34.3337,20400,1),
(1,7,N'2025-01-28',34.5397,35.0794,34.0397,34.5794,20600,1),
(1,7,N'2025-01-29',35.4173,35.9173,34.6885,35.1885,20800,1),
(1,7,N'2025-01-30',36.2668,36.7668,35.4799,35.9799,21000,1),
(1,7,N'2025-01-31',36.7897,37.2897,36.2084,36.7084,21200,1),
(1,7,N'2025-02-03',36.9519,37.651,36.4519,37.151,21400,1),
(1,7,N'2025-02-04',36.8882,37.6846,36.3882,37.1846,21600,1),
(1,7,N'2025-02-05',36.7076,37.3288,36.2076,36.8288,21800,1),
(1,7,N'2025-02-06',36.4048,36.9048,35.7394,36.2394,22000,1),
(1,7,N'2025-02-07',35.9537,36.4537,35.1537,35.6537,22200,1),
(1,7,N'2025-02-10',35.4664,35.9664,34.8077,35.3077,22400,1),
(1,7,N'2025-02-11',35.2253,35.8538,34.7253,35.3538,22600,1),
(1,7,N'2025-02-12',35.5098,36.3073,35.0098,35.8073,22800,1),
(1,7,N'2025-02-13',36.3481,37.0412,35.8481,36.5412,23000,1),
(1,7,N'2025-02-14',37.4194,37.9194,36.8305,37.3305,23200,1),
(1,7,N'2025-02-17',38.2202,38.7202,37.4311,37.9311,23400,1),
(1,7,N'2025-02-18',38.3879,38.8879,37.6644,38.1644,23600,1),
(1,7,N'2025-02-19',37.9329,38.4805,37.4329,37.9805,23800,1),
(1,8,N'2025-01-02',37.484,37.984,36.6872,37.1872,18000,1),
(1,8,N'2025-01-03',37.0949,37.5949,36.4713,36.9713,18200,1),
(1,8,N'2025-01-06',36.2843,36.9475,35.7843,36.4475,18400,1),
(1,8,N'2025-01-07',35.5302,36.3302,35.0302,35.8302,18600,1),
(1,8,N'2025-01-08',35.2056,35.8666,34.7056,35.3666,18800,1),
(1,8,N'2025-01-09',35.3761,35.8761,34.75,35.25,19000,1),
(1,8,N'2025-01-10',35.8498,36.3498,35.0526,35.5526,19200,1),
(1,8,N'2025-01-13',36.3952,36.8952,35.7001,36.2001,19400,1),
(1,8,N'2025-01-14',36.9114,37.4978,36.4114,36.9978,19600,1),
(1,8,N'2025-01-15',37.4101,38.1985,36.9101,37.6985,19800,1),
(1,8,N'2025-01-16',37.8634,38.5887,37.3634,38.0887,20000,1),
(1,8,N'2025-01-17',38.1087,38.6087,37.5637,38.0637,20200,1),
(1,8,N'2025-01-20',37.9376,38.4376,37.1637,37.6637,20400,1),
(1,8,N'2025-01-21',37.3107,37.8107,36.5597,37.0597,20600,1),
(1,8,N'2025-01-22',36.4916,36.9943,35.9916,36.4943,20800,1),
(1,8,N'2025-01-23',35.9424,36.6963,35.4424,36.1963,21000,1),
(1,8,N'2025-01-24',36.0297,36.8014,35.5297,36.3014,21200,1),
(1,8,N'2025-01-27',36.7645,37.3042,36.2645,36.8042,21400,1),
(1,8,N'2025-01-28',37.7894,38.2894,37.0606,37.5606,21600,1),
(1,8,N'2025-01-29',38.6246,39.1246,37.8377,38.3377,21800,1),
(1,8,N'2025-01-30',38.9768,39.4768,38.3955,38.8955,22000,1),
(1,8,N'2025-01-31',38.8716,39.5707,38.3716,39.0707,22200,1),
(1,8,N'2025-02-03',38.537,39.3334,38.037,38.8334,22400,1),
(1,8,N'2025-02-04',38.1768,38.798,37.6768,38.298,22600,1),
(1,8,N'2025-02-05',37.8483,38.3483,37.1829,37.6829,22800,1),
(1,8,N'2025-02-06',37.5345,38.0345,36.7345,37.2345,23000,1),
(1,8,N'2025-02-07',37.2996,37.7996,36.6409,37.1409,23200,1),
(1,8,N'2025-02-10',37.3376,37.9661,36.8376,37.4661,23400,1),
(1,8,N'2025-02-11',37.8305,38.628,37.3305,38.128,23600,1),
(1,8,N'2025-02-12',38.7338,39.4269,38.2338,38.9269,23800,1),
(1,8,N'2025-02-13',39.704,40.204,39.1151,39.6151,24000,1),
(1,8,N'2025-02-14',40.2727,40.7727,39.4836,39.9836,24200,1),
(1,8,N'2025-02-17',40.1586,40.6586,39.4351,39.9351,24400,1),
(1,8,N'2025-02-18',39.4705,40.0181,38.9705,39.5181,24600,1),
(1,8,N'2025-02-19',38.6346,39.4096,38.1346,38.9096,24800,1),
(2,1,N'2025-01-02',23262.2000,23762.2000,22509.8000,23009.8000,11000,2),
(2,1,N'2025-01-03',23562.3000,24062.3000,22789.5000,23289.5000,11200,2),
(2,1,N'2025-01-06',23192.5000,23692.5000,22650.2000,23150.2000,11400,2),
(2,1,N'2025-01-07',22445.000,23172.000,21945.000,22672.000,11600,2),
(2,1,N'2025-01-08',21765.7000,22553.4000,21265.7000,22053.4000,11800,2),
(2,1,N'2025-01-09',21458.000,22041.8000,20958.000,21541.8000,12000,2),
(2,1,N'2025-01-10',21544.7000,22044.7000,20847.6000,21347.6000,12200,2),
(2,1,N'2025-01-13',21866.7000,22366.7000,21069.9000,21569.9000,12400,2),
(2,1,N'2025-01-14',22286.1000,22786.1000,21662.5000,22162.5000,12600,2),
(2,1,N'2025-01-15',22786.7000,23449.9000,22286.7000,22949.9000,12800,2),
(2,1,N'2025-01-16',23388.4000,24188.4000,22888.4000,23688.4000,13000,2),
(2,1,N'2025-01-17',23990.5000,24651.5000,23490.5000,24151.5000,13200,2),
(2,1,N'2025-01-20',24335.000,24835.000,23708.9000,24208.9000,13400,2),
(2,1,N'2025-01-21',24169.1000,24669.1000,23371.9000,23871.9000,13600,2),
(2,1,N'2025-01-22',23484.8000,23984.8000,22789.7000,23289.7000,13800,2),
(2,1,N'2025-01-23',22610.8000,23197.2000,22110.8000,22697.2000,14000,2),
(2,1,N'2025-01-24',22044.3000,22832.7000,21544.3000,22332.7000,14200,2),
(2,1,N'2025-01-27',22129.7000,22855.000,21629.7000,22355.000,14400,2),
(2,1,N'2025-01-28',22832.8000,23332.8000,22287.8000,22787.8000,14600,2),
(2,1,N'2025-01-29',23785.2000,24285.2000,23011.3000,23511.3000,14800,2)
) v([DatasetId],[StockId],[TradeDate],[OpenPrice],[HighPrice],[LowPrice],[ClosePrice],[Volume],[BatchId]) WHERE NOT EXISTS(SELECT 1 FROM dbo.[DailyPrice] d WITH(UPDLOCK,HOLDLOCK) WHERE d.[DatasetId]=v.[DatasetId] AND d.[StockId]=v.[StockId] AND d.[TradeDate]=v.[TradeDate]);
 SET @Added=@Added+@@ROWCOUNT;
 IF EXISTS(SELECT 1 FROM dbo.[DailyPrice] d JOIN (VALUES
(2,1,N'2025-01-30',24555.2000,25055.2000,23804.2000,24304.2000,15000,2),
(2,1,N'2025-01-31',24918.3000,25421.000,24418.3000,24921.000,15200,2),
(2,1,N'2025-02-03',24923.7000,25677.6000,24423.7000,25177.6000,15400,2),
(2,1,N'2025-02-04',24744.2000,25515.9000,24244.2000,25015.9000,15600,2),
(2,1,N'2025-02-05',24484.000,25023.7000,23984.000,24523.7000,15800,2),
(2,1,N'2025-02-06',24133.3000,24633.3000,23404.5000,23904.5000,16000,2),
(2,1,N'2025-02-07',23692.9000,24192.9000,22906.000,23406.000,16200,2),
(2,1,N'2025-02-10',23315.000,23815.000,22733.7000,23233.7000,16400,2),
(2,1,N'2025-02-11',23280.3000,23979.4000,22780.3000,23479.4000,16600,2),
(2,1,N'2025-02-12',23792.1000,24588.5000,23292.1000,24088.5000,16800,2),
(2,1,N'2025-02-13',24758.7000,25379.9000,24258.7000,24879.9000,17000,2),
(2,1,N'2025-02-14',25773.8000,26273.8000,25108.4000,25608.4000,17200,2),
(2,1,N'2025-02-17',26351.000,26851.000,25551.000,26051.000,17400,2),
(2,1,N'2025-02-18',26243.3000,26743.3000,25584.6000,26084.6000,17600,2),
(2,1,N'2025-02-19',25600.3000,26228.8000,25100.3000,25728.8000,17800,2),
(2,2,N'2025-01-02',25364.000,25864.000,24591.2000,25091.2000,12000,2),
(2,2,N'2025-01-03',24750.9000,25250.9000,24208.6000,24708.6000,12200,2),
(2,2,N'2025-01-06',23883.000,24610.00,23383.000,24110.00,12400,2),
(2,2,N'2025-01-07',23248.1000,24035.8000,22748.1000,23535.8000,12600,2),
(2,2,N'2025-01-08',23134.3000,23718.1000,22634.3000,23218.1000,12800,2),
(2,2,N'2025-01-09',23496.4000,23996.4000,22799.3000,23299.3000,13000,2),
(2,2,N'2025-01-10',24079.3000,24579.3000,23282.5000,23782.5000,13200,2),
(2,2,N'2025-01-13',24653.9000,25153.9000,24030.3000,24530.3000,13400,2),
(2,2,N'2025-01-14',25149.7000,25812.9000,24649.7000,25312.9000,13600,2),
(2,2,N'2025-01-15',25588.4000,26388.4000,25088.4000,25888.4000,13800,2),
(2,2,N'2025-01-16',25926.2000,26587.2000,25426.2000,26087.2000,14000,2),
(2,2,N'2025-01-17',25997.4000,26497.4000,25371.3000,25871.3000,14200,2),
(2,2,N'2025-01-20',25644.7000,26144.7000,24847.5000,25347.5000,14400,2),
(2,2,N'2025-01-21',24925.3000,25425.3000,24230.2000,24730.2000,14600,2),
(2,2,N'2025-01-23',23861.6000,24650.00,23361.6000,24150.00,15000,2),
(2,2,N'2025-01-24',24227.3000,24952.6000,23727.3000,24452.6000,15200,2),
(2,2,N'2025-01-27',25145.1000,25645.1000,24600.1000,25100.1000,15400,2),
(2,2,N'2025-01-28',26171.7000,26671.7000,25397.8000,25897.8000,15600,2),
(2,2,N'2025-01-29',26849.5000,27349.5000,26098.5000,26598.5000,15800,2),
(2,2,N'2025-01-30',26986.000,27488.7000,26486.000,26988.7000,16000,2),
(2,2,N'2025-01-31',26709.8000,27463.7000,26209.8000,26963.7000,16200,2),
(2,2,N'2025-02-03',26292.000,27063.7000,25792.000,26563.7000,16400,2),
(2,2,N'2025-02-04',25920.00,26459.7000,25420.00,25959.7000,16600,2),
(2,2,N'2025-02-05',25623.1000,26123.1000,24894.3000,25394.3000,16800,2),
(2,2,N'2025-02-06',25383.2000,25883.2000,24596.3000,25096.3000,17000,2),
(2,2,N'2025-02-07',25282.7000,25782.7000,24701.4000,25201.4000,17200,2),
(2,2,N'2025-02-10',25505.1000,26204.2000,25005.1000,25704.2000,17400,2),
(2,2,N'2025-02-11',26164.2000,26960.6000,25664.2000,26460.6000,17600,2),
(2,2,N'2025-02-12',27116.5000,27737.7000,26616.5000,27237.7000,17800,2),
(2,2,N'2025-02-13',27960.9000,28460.9000,27295.5000,27795.5000,18000,2),
(2,2,N'2025-02-14',28270.7000,28770.7000,27470.7000,27970.7000,18200,2),
(2,2,N'2025-02-17',27892.1000,28392.1000,27233.4000,27733.4000,18400,2),
(2,2,N'2025-02-18',27069.5000,27698.000,26569.5000,27198.000,18600,2),
(2,2,N'2025-02-19',26285.4000,27082.9000,25785.4000,26582.9000,18800,2),
(2,3,N'2025-01-02',26211.6000,26711.6000,25669.3000,26169.3000,13000,2),
(2,3,N'2025-01-03',25332.000,26059.000,24832.000,25559.000,13200,2),
(2,3,N'2025-01-06',24846.4000,25634.1000,24346.4000,25134.1000,13400,2),
(2,3,N'2025-01-07',24990.8000,25574.6000,24490.8000,25074.6000,13600,2),
(2,3,N'2025-01-08',25629.8000,26129.8000,24932.7000,25432.7000,13800,2),
(2,3,N'2025-01-09',26411.5000,26911.5000,25614.7000,26114.7000,14000,2),
(2,3,N'2025-01-10',27037.4000,27537.4000,26413.8000,26913.8000,14200,2),
(2,3,N'2025-01-13',27419.2000,28082.4000,26919.2000,27582.4000,14400,2),
(2,3,N'2025-01-14',27618.3000,28418.3000,27118.3000,27918.3000,14600,2),
(2,3,N'2025-01-15',27674.5000,28335.5000,27174.5000,27835.5000,14800,2),
(2,3,N'2025-01-16',27520.6000,28020.6000,26894.5000,27394.5000,15000,2),
(2,3,N'2025-01-17',27078.000,27578.000,26280.8000,26780.8000,15200,2),
(2,3,N'2025-01-20',26435.3000,26935.3000,25740.2000,26240.2000,15400,2),
(2,3,N'2025-01-21',25906.5000,26492.9000,25406.5000,25992.9000,15600,2),
(2,3,N'2025-01-22',25868.4000,26656.8000,25368.4000,26156.8000,15800,2),
(2,3,N'2025-01-23',26480.8000,27206.1000,25980.8000,26706.1000,16000,2),
(2,3,N'2025-01-24',27525.3000,28025.3000,26980.3000,27480.3000,16200,2),
(2,3,N'2025-01-27',28514.4000,29014.4000,27740.5000,28240.5000,16400,2),
(2,3,N'2025-01-28',29003.4000,29503.4000,28252.4000,28752.4000,16600,2),
(2,3,N'2025-01-29',28866.1000,29368.8000,28366.1000,28868.8000,16800,2),
(2,3,N'2025-01-30',28326.4000,29080.3000,27826.4000,28580.3000,17000,2),
(2,3,N'2025-01-31',27747.6000,28519.3000,27247.6000,28019.3000,17200,2),
(2,3,N'2025-02-03',27373.4000,27913.1000,26873.4000,27413.1000,17400,2),
(2,3,N'2025-02-04',27233.7000,27733.7000,26504.9000,27004.9000,17600,2),
(2,3,N'2025-02-05',27255.7000,27755.7000,26468.8000,26968.8000,17800,2),
(2,3,N'2025-02-06',27430.1000,27930.1000,26848.8000,27348.8000,18000,2),
(2,3,N'2025-02-07',27844.5000,28543.6000,27344.5000,28043.6000,18200,2),
(2,3,N'2025-02-10',28545.6000,29342.000,28045.6000,28842.000,18400,2),
(2,3,N'2025-02-11',29375.2000,29996.4000,28875.2000,29496.4000,18600,2),
(2,3,N'2025-02-12',29975.2000,30475.2000,29309.8000,29809.8000,18800,2),
(2,3,N'2025-02-13',30004.000,30504.000,29204.000,29704.000,19000,2),
(2,3,N'2025-02-14',29406.2000,29906.2000,28747.5000,29247.5000,19200,2),
(2,3,N'2025-02-17',28502.7000,29131.2000,28002.7000,28631.2000,19400,2),
(2,3,N'2025-02-18',27804.3000,28601.8000,27304.3000,28101.8000,19600,2),
(2,3,N'2025-02-19',27682.6000,28375.7000,27182.6000,27875.7000,19800,2),
(2,4,N'2025-01-02',26864.8000,27591.8000,26364.8000,27091.8000,14000,2),
(2,4,N'2025-01-03',26609.9000,27397.6000,26109.9000,26897.6000,14200,2),
(2,4,N'2025-01-06',27036.1000,27619.9000,26536.1000,27119.9000,14400,2),
(2,4,N'2025-01-07',27909.6000,28409.6000,27212.5000,27712.5000,14600,2),
(2,4,N'2025-01-08',28796.7000,29296.7000,27999.9000,28499.9000,14800,2),
(2,4,N'2025-01-09',29362.000,29862.000,28738.4000,29238.4000,15000,2),
(2,4,N'2025-01-10',29538.3000,30201.5000,29038.3000,29701.5000,15200,2),
(2,4,N'2025-01-13',29458.9000,30258.9000,28958.9000,29758.9000,15400,2),
(2,4,N'2025-01-14',29260.9000,29921.9000,28760.9000,29421.9000,15600,2),
(2,4,N'2025-01-15',28965.8000,29465.8000,28339.7000,28839.7000,15800,2),
(2,4,N'2025-01-16',28544.4000,29044.4000,27747.2000,28247.2000,16000,2),
(2,4,N'2025-01-17',28077.8000,28577.8000,27382.7000,27882.7000,16200,2),
(2,4,N'2025-01-20',27818.6000,28405.000,27318.6000,27905.000,16400,2),
(2,4,N'2025-01-21',28049.4000,28837.8000,27549.4000,28337.8000,16600,2),
(2,4,N'2025-01-22',28836.000,29561.3000,28336.000,29061.3000,16800,2),
(2,4,N'2025-01-23',29899.2000,30399.2000,29354.2000,29854.2000,17000,2),
(2,4,N'2025-01-24',30744.9000,31244.9000,29971.000,30471.000,17200,2),
(2,4,N'2025-01-27',30978.6000,31478.6000,30227.6000,30727.6000,17400,2),
(2,4,N'2025-01-28',30563.2000,31065.9000,30063.2000,30565.9000,17600,2),
(2,4,N'2025-01-29',29819.8000,30573.7000,29319.8000,30073.7000,17800,2),
(2,4,N'2025-01-30',29182.8000,29954.5000,28682.8000,29454.5000,18000,2),
(2,4,N'2025-01-31',28916.3000,29456.000,28416.3000,28956.000,18200,2),
(2,4,N'2025-02-03',29012.5000,29512.5000,28283.7000,28783.7000,18400,2),
(2,4,N'2025-02-04',29316.3000,29816.3000,28529.4000,29029.4000,18600,2),
(2,4,N'2025-02-06',30230.8000,30929.9000,29730.8000,30429.9000,19000,2),
(2,4,N'2025-02-07',30862.000,31658.4000,30362.000,31158.4000,19200,2),
(2,4,N'2025-02-10',31479.8000,32101.000,30979.8000,31601.000,19400,2),
(2,4,N'2025-02-11',31800.0,32300.0,31134.6000,31634.6000,19600,2),
(2,4,N'2025-02-12',31578.8000,32078.8000,30778.8000,31278.8000,19800,2),
(2,4,N'2025-02-13',30848.1000,31348.1000,30189.4000,30689.4000,20000,2),
(2,4,N'2025-02-14',29975.2000,30603.7000,29475.2000,30103.7000,20200,2),
(2,4,N'2025-02-17',29460.2000,30257.7000,28960.2000,29757.7000,20400,2),
(2,4,N'2025-02-18',29610.7000,30303.8000,29110.7000,29803.8000,20600,2),
(2,4,N'2025-02-19',30346.2000,30846.2000,29757.3000,30257.3000,20800,2),
(2,5,N'2025-01-02',28561.6000,29349.3000,28061.6000,28849.3000,15000,2),
(2,5,N'2025-01-03',29248.7000,29832.5000,28748.7000,29332.5000,15200,2),
(2,5,N'2025-01-06',30277.4000,30777.4000,29580.3000,30080.3000,15400,2),
(2,5,N'2025-01-07',31159.7000,31659.7000,30362.9000,30862.9000,15600,2),
(2,5,N'2025-01-08',31562.000,32062.000,30938.4000,31438.4000,15800,2),
(2,5,N'2025-01-09',31474.000,32137.2000,30974.000,31637.2000,16000,2),
(2,5,N'2025-01-10',31121.3000,31921.3000,30621.3000,31421.3000,16200,2),
(2,5,N'2025-01-13',30736.5000,31397.5000,30236.5000,30897.5000,16400,2),
(2,5,N'2025-01-14',30406.3000,30906.3000,29780.2000,30280.2000,16600,2),
(2,5,N'2025-01-15',30113.8000,30613.8000,29316.6000,29816.6000,16800,2),
(2,5,N'2025-01-16',29895.1000,30395.1000,29200.0,29700.0,17000,2),
(2,5,N'2025-01-17',29916.2000,30502.6000,29416.2000,30002.6000,17200,2),
(2,5,N'2025-01-20',30361.7000,31150.1000,29861.7000,30650.1000,17400,2),
(2,5,N'2025-01-21',31222.5000,31947.8000,30722.5000,31447.8000,17600,2),
(2,5,N'2025-01-22',32193.5000,32693.5000,31648.5000,32148.5000,17800,2),
(2,5,N'2025-01-23',32812.6000,33312.6000,32038.7000,32538.7000,18000,2),
(2,5,N'2025-01-24',32764.7000,33264.7000,32013.7000,32513.7000,18200,2),
(2,5,N'2025-01-27',32111.000,32613.7000,31611.000,32113.7000,18400,2),
(2,5,N'2025-01-28',31255.8000,32009.7000,30755.8000,31509.7000,18600,2),
(2,5,N'2025-01-29',30672.6000,31444.3000,30172.6000,30944.3000,18800,2),
(2,5,N'2025-01-30',30606.6000,31146.3000,30106.6000,30646.3000,19000,2),
(2,5,N'2025-01-31',30980.2000,31480.2000,30251.4000,30751.4000,19200,2),
(2,5,N'2025-02-03',31541.1000,32041.1000,30754.2000,31254.2000,19400,2),
(2,5,N'2025-02-04',32091.9000,32591.9000,31510.6000,32010.6000,19600,2),
(2,5,N'2025-02-05',32588.6000,33287.7000,32088.6000,32787.7000,19800,2),
(2,5,N'2025-02-06',33049.1000,33845.5000,32549.1000,33345.5000,20000,2),
(2,5,N'2025-02-07',33399.5000,34020.7000,32899.5000,33520.7000,20200,2),
(2,5,N'2025-02-10',33448.8000,33948.8000,32783.4000,33283.4000,20400,2),
(2,5,N'2025-02-11',33048.000,33548.000,32248.000,32748.000,20600,2),
(2,5,N'2025-02-12',32291.6000,32791.6000,31632.9000,32132.9000,20800,2),
(2,5,N'2025-02-13',31556.000,32184.5000,31056.000,31684.5000,21000,2),
(2,5,N'2025-02-14',31293.4000,32090.9000,30793.4000,31590.9000,21200,2)
) v([DatasetId],[StockId],[TradeDate],[OpenPrice],[HighPrice],[LowPrice],[ClosePrice],[Volume],[BatchId]) ON d.[DatasetId]=v.[DatasetId] AND d.[StockId]=v.[StockId] AND d.[TradeDate]=v.[TradeDate] WHERE EXISTS(SELECT d.[DatasetId],d.[StockId],d.[TradeDate],d.[OpenPrice],d.[HighPrice],d.[LowPrice],d.[ClosePrice],d.[Volume],d.[BatchId] EXCEPT SELECT v.[DatasetId],v.[StockId],v.[TradeDate],v.[OpenPrice],v.[HighPrice],v.[LowPrice],v.[ClosePrice],v.[Volume],v.[BatchId])) THROW 51100,N'Import conflict: DailyPrice',1;
 INSERT dbo.[DailyPrice]([DatasetId],[StockId],[TradeDate],[OpenPrice],[HighPrice],[LowPrice],[ClosePrice],[Volume],[BatchId]) SELECT v.[DatasetId],v.[StockId],v.[TradeDate],v.[OpenPrice],v.[HighPrice],v.[LowPrice],v.[ClosePrice],v.[Volume],v.[BatchId] FROM (VALUES
(2,1,N'2025-01-30',24555.2000,25055.2000,23804.2000,24304.2000,15000,2),
(2,1,N'2025-01-31',24918.3000,25421.000,24418.3000,24921.000,15200,2),
(2,1,N'2025-02-03',24923.7000,25677.6000,24423.7000,25177.6000,15400,2),
(2,1,N'2025-02-04',24744.2000,25515.9000,24244.2000,25015.9000,15600,2),
(2,1,N'2025-02-05',24484.000,25023.7000,23984.000,24523.7000,15800,2),
(2,1,N'2025-02-06',24133.3000,24633.3000,23404.5000,23904.5000,16000,2),
(2,1,N'2025-02-07',23692.9000,24192.9000,22906.000,23406.000,16200,2),
(2,1,N'2025-02-10',23315.000,23815.000,22733.7000,23233.7000,16400,2),
(2,1,N'2025-02-11',23280.3000,23979.4000,22780.3000,23479.4000,16600,2),
(2,1,N'2025-02-12',23792.1000,24588.5000,23292.1000,24088.5000,16800,2),
(2,1,N'2025-02-13',24758.7000,25379.9000,24258.7000,24879.9000,17000,2),
(2,1,N'2025-02-14',25773.8000,26273.8000,25108.4000,25608.4000,17200,2),
(2,1,N'2025-02-17',26351.000,26851.000,25551.000,26051.000,17400,2),
(2,1,N'2025-02-18',26243.3000,26743.3000,25584.6000,26084.6000,17600,2),
(2,1,N'2025-02-19',25600.3000,26228.8000,25100.3000,25728.8000,17800,2),
(2,2,N'2025-01-02',25364.000,25864.000,24591.2000,25091.2000,12000,2),
(2,2,N'2025-01-03',24750.9000,25250.9000,24208.6000,24708.6000,12200,2),
(2,2,N'2025-01-06',23883.000,24610.00,23383.000,24110.00,12400,2),
(2,2,N'2025-01-07',23248.1000,24035.8000,22748.1000,23535.8000,12600,2),
(2,2,N'2025-01-08',23134.3000,23718.1000,22634.3000,23218.1000,12800,2),
(2,2,N'2025-01-09',23496.4000,23996.4000,22799.3000,23299.3000,13000,2),
(2,2,N'2025-01-10',24079.3000,24579.3000,23282.5000,23782.5000,13200,2),
(2,2,N'2025-01-13',24653.9000,25153.9000,24030.3000,24530.3000,13400,2),
(2,2,N'2025-01-14',25149.7000,25812.9000,24649.7000,25312.9000,13600,2),
(2,2,N'2025-01-15',25588.4000,26388.4000,25088.4000,25888.4000,13800,2),
(2,2,N'2025-01-16',25926.2000,26587.2000,25426.2000,26087.2000,14000,2),
(2,2,N'2025-01-17',25997.4000,26497.4000,25371.3000,25871.3000,14200,2),
(2,2,N'2025-01-20',25644.7000,26144.7000,24847.5000,25347.5000,14400,2),
(2,2,N'2025-01-21',24925.3000,25425.3000,24230.2000,24730.2000,14600,2),
(2,2,N'2025-01-23',23861.6000,24650.00,23361.6000,24150.00,15000,2),
(2,2,N'2025-01-24',24227.3000,24952.6000,23727.3000,24452.6000,15200,2),
(2,2,N'2025-01-27',25145.1000,25645.1000,24600.1000,25100.1000,15400,2),
(2,2,N'2025-01-28',26171.7000,26671.7000,25397.8000,25897.8000,15600,2),
(2,2,N'2025-01-29',26849.5000,27349.5000,26098.5000,26598.5000,15800,2),
(2,2,N'2025-01-30',26986.000,27488.7000,26486.000,26988.7000,16000,2),
(2,2,N'2025-01-31',26709.8000,27463.7000,26209.8000,26963.7000,16200,2),
(2,2,N'2025-02-03',26292.000,27063.7000,25792.000,26563.7000,16400,2),
(2,2,N'2025-02-04',25920.00,26459.7000,25420.00,25959.7000,16600,2),
(2,2,N'2025-02-05',25623.1000,26123.1000,24894.3000,25394.3000,16800,2),
(2,2,N'2025-02-06',25383.2000,25883.2000,24596.3000,25096.3000,17000,2),
(2,2,N'2025-02-07',25282.7000,25782.7000,24701.4000,25201.4000,17200,2),
(2,2,N'2025-02-10',25505.1000,26204.2000,25005.1000,25704.2000,17400,2),
(2,2,N'2025-02-11',26164.2000,26960.6000,25664.2000,26460.6000,17600,2),
(2,2,N'2025-02-12',27116.5000,27737.7000,26616.5000,27237.7000,17800,2),
(2,2,N'2025-02-13',27960.9000,28460.9000,27295.5000,27795.5000,18000,2),
(2,2,N'2025-02-14',28270.7000,28770.7000,27470.7000,27970.7000,18200,2),
(2,2,N'2025-02-17',27892.1000,28392.1000,27233.4000,27733.4000,18400,2),
(2,2,N'2025-02-18',27069.5000,27698.000,26569.5000,27198.000,18600,2),
(2,2,N'2025-02-19',26285.4000,27082.9000,25785.4000,26582.9000,18800,2),
(2,3,N'2025-01-02',26211.6000,26711.6000,25669.3000,26169.3000,13000,2),
(2,3,N'2025-01-03',25332.000,26059.000,24832.000,25559.000,13200,2),
(2,3,N'2025-01-06',24846.4000,25634.1000,24346.4000,25134.1000,13400,2),
(2,3,N'2025-01-07',24990.8000,25574.6000,24490.8000,25074.6000,13600,2),
(2,3,N'2025-01-08',25629.8000,26129.8000,24932.7000,25432.7000,13800,2),
(2,3,N'2025-01-09',26411.5000,26911.5000,25614.7000,26114.7000,14000,2),
(2,3,N'2025-01-10',27037.4000,27537.4000,26413.8000,26913.8000,14200,2),
(2,3,N'2025-01-13',27419.2000,28082.4000,26919.2000,27582.4000,14400,2),
(2,3,N'2025-01-14',27618.3000,28418.3000,27118.3000,27918.3000,14600,2),
(2,3,N'2025-01-15',27674.5000,28335.5000,27174.5000,27835.5000,14800,2),
(2,3,N'2025-01-16',27520.6000,28020.6000,26894.5000,27394.5000,15000,2),
(2,3,N'2025-01-17',27078.000,27578.000,26280.8000,26780.8000,15200,2),
(2,3,N'2025-01-20',26435.3000,26935.3000,25740.2000,26240.2000,15400,2),
(2,3,N'2025-01-21',25906.5000,26492.9000,25406.5000,25992.9000,15600,2),
(2,3,N'2025-01-22',25868.4000,26656.8000,25368.4000,26156.8000,15800,2),
(2,3,N'2025-01-23',26480.8000,27206.1000,25980.8000,26706.1000,16000,2),
(2,3,N'2025-01-24',27525.3000,28025.3000,26980.3000,27480.3000,16200,2),
(2,3,N'2025-01-27',28514.4000,29014.4000,27740.5000,28240.5000,16400,2),
(2,3,N'2025-01-28',29003.4000,29503.4000,28252.4000,28752.4000,16600,2),
(2,3,N'2025-01-29',28866.1000,29368.8000,28366.1000,28868.8000,16800,2),
(2,3,N'2025-01-30',28326.4000,29080.3000,27826.4000,28580.3000,17000,2),
(2,3,N'2025-01-31',27747.6000,28519.3000,27247.6000,28019.3000,17200,2),
(2,3,N'2025-02-03',27373.4000,27913.1000,26873.4000,27413.1000,17400,2),
(2,3,N'2025-02-04',27233.7000,27733.7000,26504.9000,27004.9000,17600,2),
(2,3,N'2025-02-05',27255.7000,27755.7000,26468.8000,26968.8000,17800,2),
(2,3,N'2025-02-06',27430.1000,27930.1000,26848.8000,27348.8000,18000,2),
(2,3,N'2025-02-07',27844.5000,28543.6000,27344.5000,28043.6000,18200,2),
(2,3,N'2025-02-10',28545.6000,29342.000,28045.6000,28842.000,18400,2),
(2,3,N'2025-02-11',29375.2000,29996.4000,28875.2000,29496.4000,18600,2),
(2,3,N'2025-02-12',29975.2000,30475.2000,29309.8000,29809.8000,18800,2),
(2,3,N'2025-02-13',30004.000,30504.000,29204.000,29704.000,19000,2),
(2,3,N'2025-02-14',29406.2000,29906.2000,28747.5000,29247.5000,19200,2),
(2,3,N'2025-02-17',28502.7000,29131.2000,28002.7000,28631.2000,19400,2),
(2,3,N'2025-02-18',27804.3000,28601.8000,27304.3000,28101.8000,19600,2),
(2,3,N'2025-02-19',27682.6000,28375.7000,27182.6000,27875.7000,19800,2),
(2,4,N'2025-01-02',26864.8000,27591.8000,26364.8000,27091.8000,14000,2),
(2,4,N'2025-01-03',26609.9000,27397.6000,26109.9000,26897.6000,14200,2),
(2,4,N'2025-01-06',27036.1000,27619.9000,26536.1000,27119.9000,14400,2),
(2,4,N'2025-01-07',27909.6000,28409.6000,27212.5000,27712.5000,14600,2),
(2,4,N'2025-01-08',28796.7000,29296.7000,27999.9000,28499.9000,14800,2),
(2,4,N'2025-01-09',29362.000,29862.000,28738.4000,29238.4000,15000,2),
(2,4,N'2025-01-10',29538.3000,30201.5000,29038.3000,29701.5000,15200,2),
(2,4,N'2025-01-13',29458.9000,30258.9000,28958.9000,29758.9000,15400,2),
(2,4,N'2025-01-14',29260.9000,29921.9000,28760.9000,29421.9000,15600,2),
(2,4,N'2025-01-15',28965.8000,29465.8000,28339.7000,28839.7000,15800,2),
(2,4,N'2025-01-16',28544.4000,29044.4000,27747.2000,28247.2000,16000,2),
(2,4,N'2025-01-17',28077.8000,28577.8000,27382.7000,27882.7000,16200,2),
(2,4,N'2025-01-20',27818.6000,28405.000,27318.6000,27905.000,16400,2),
(2,4,N'2025-01-21',28049.4000,28837.8000,27549.4000,28337.8000,16600,2),
(2,4,N'2025-01-22',28836.000,29561.3000,28336.000,29061.3000,16800,2),
(2,4,N'2025-01-23',29899.2000,30399.2000,29354.2000,29854.2000,17000,2),
(2,4,N'2025-01-24',30744.9000,31244.9000,29971.000,30471.000,17200,2),
(2,4,N'2025-01-27',30978.6000,31478.6000,30227.6000,30727.6000,17400,2),
(2,4,N'2025-01-28',30563.2000,31065.9000,30063.2000,30565.9000,17600,2),
(2,4,N'2025-01-29',29819.8000,30573.7000,29319.8000,30073.7000,17800,2),
(2,4,N'2025-01-30',29182.8000,29954.5000,28682.8000,29454.5000,18000,2),
(2,4,N'2025-01-31',28916.3000,29456.000,28416.3000,28956.000,18200,2),
(2,4,N'2025-02-03',29012.5000,29512.5000,28283.7000,28783.7000,18400,2),
(2,4,N'2025-02-04',29316.3000,29816.3000,28529.4000,29029.4000,18600,2),
(2,4,N'2025-02-06',30230.8000,30929.9000,29730.8000,30429.9000,19000,2),
(2,4,N'2025-02-07',30862.000,31658.4000,30362.000,31158.4000,19200,2),
(2,4,N'2025-02-10',31479.8000,32101.000,30979.8000,31601.000,19400,2),
(2,4,N'2025-02-11',31800.0,32300.0,31134.6000,31634.6000,19600,2),
(2,4,N'2025-02-12',31578.8000,32078.8000,30778.8000,31278.8000,19800,2),
(2,4,N'2025-02-13',30848.1000,31348.1000,30189.4000,30689.4000,20000,2),
(2,4,N'2025-02-14',29975.2000,30603.7000,29475.2000,30103.7000,20200,2),
(2,4,N'2025-02-17',29460.2000,30257.7000,28960.2000,29757.7000,20400,2),
(2,4,N'2025-02-18',29610.7000,30303.8000,29110.7000,29803.8000,20600,2),
(2,4,N'2025-02-19',30346.2000,30846.2000,29757.3000,30257.3000,20800,2),
(2,5,N'2025-01-02',28561.6000,29349.3000,28061.6000,28849.3000,15000,2),
(2,5,N'2025-01-03',29248.7000,29832.5000,28748.7000,29332.5000,15200,2),
(2,5,N'2025-01-06',30277.4000,30777.4000,29580.3000,30080.3000,15400,2),
(2,5,N'2025-01-07',31159.7000,31659.7000,30362.9000,30862.9000,15600,2),
(2,5,N'2025-01-08',31562.000,32062.000,30938.4000,31438.4000,15800,2),
(2,5,N'2025-01-09',31474.000,32137.2000,30974.000,31637.2000,16000,2),
(2,5,N'2025-01-10',31121.3000,31921.3000,30621.3000,31421.3000,16200,2),
(2,5,N'2025-01-13',30736.5000,31397.5000,30236.5000,30897.5000,16400,2),
(2,5,N'2025-01-14',30406.3000,30906.3000,29780.2000,30280.2000,16600,2),
(2,5,N'2025-01-15',30113.8000,30613.8000,29316.6000,29816.6000,16800,2),
(2,5,N'2025-01-16',29895.1000,30395.1000,29200.0,29700.0,17000,2),
(2,5,N'2025-01-17',29916.2000,30502.6000,29416.2000,30002.6000,17200,2),
(2,5,N'2025-01-20',30361.7000,31150.1000,29861.7000,30650.1000,17400,2),
(2,5,N'2025-01-21',31222.5000,31947.8000,30722.5000,31447.8000,17600,2),
(2,5,N'2025-01-22',32193.5000,32693.5000,31648.5000,32148.5000,17800,2),
(2,5,N'2025-01-23',32812.6000,33312.6000,32038.7000,32538.7000,18000,2),
(2,5,N'2025-01-24',32764.7000,33264.7000,32013.7000,32513.7000,18200,2),
(2,5,N'2025-01-27',32111.000,32613.7000,31611.000,32113.7000,18400,2),
(2,5,N'2025-01-28',31255.8000,32009.7000,30755.8000,31509.7000,18600,2),
(2,5,N'2025-01-29',30672.6000,31444.3000,30172.6000,30944.3000,18800,2),
(2,5,N'2025-01-30',30606.6000,31146.3000,30106.6000,30646.3000,19000,2),
(2,5,N'2025-01-31',30980.2000,31480.2000,30251.4000,30751.4000,19200,2),
(2,5,N'2025-02-03',31541.1000,32041.1000,30754.2000,31254.2000,19400,2),
(2,5,N'2025-02-04',32091.9000,32591.9000,31510.6000,32010.6000,19600,2),
(2,5,N'2025-02-05',32588.6000,33287.7000,32088.6000,32787.7000,19800,2),
(2,5,N'2025-02-06',33049.1000,33845.5000,32549.1000,33345.5000,20000,2),
(2,5,N'2025-02-07',33399.5000,34020.7000,32899.5000,33520.7000,20200,2),
(2,5,N'2025-02-10',33448.8000,33948.8000,32783.4000,33283.4000,20400,2),
(2,5,N'2025-02-11',33048.000,33548.000,32248.000,32748.000,20600,2),
(2,5,N'2025-02-12',32291.6000,32791.6000,31632.9000,32132.9000,20800,2),
(2,5,N'2025-02-13',31556.000,32184.5000,31056.000,31684.5000,21000,2),
(2,5,N'2025-02-14',31293.4000,32090.9000,30793.4000,31590.9000,21200,2)
) v([DatasetId],[StockId],[TradeDate],[OpenPrice],[HighPrice],[LowPrice],[ClosePrice],[Volume],[BatchId]) WHERE NOT EXISTS(SELECT 1 FROM dbo.[DailyPrice] d WITH(UPDLOCK,HOLDLOCK) WHERE d.[DatasetId]=v.[DatasetId] AND d.[StockId]=v.[StockId] AND d.[TradeDate]=v.[TradeDate]);
 SET @Added=@Added+@@ROWCOUNT;
 IF EXISTS(SELECT 1 FROM dbo.[DailyPrice] d JOIN (VALUES
(2,5,N'2025-02-17',31723.000,32416.1000,31223.000,31916.1000,21400,2),
(2,5,N'2025-02-18',32666.9000,33166.9000,32078.000,32578.000,21600,2),
(2,5,N'2025-02-19',33666.000,34166.000,32876.9000,33376.9000,21800,2),
(2,6,N'2025-01-02',31580.9000,32164.7000,31080.9000,31664.7000,16000,2),
(2,6,N'2025-01-03',32660.9000,33160.9000,31963.8000,32463.8000,16200,2),
(2,6,N'2025-01-06',33429.2000,33929.2000,32632.4000,33132.4000,16400,2),
(2,6,N'2025-01-07',33591.9000,34091.9000,32968.3000,33468.3000,16600,2),
(2,6,N'2025-01-08',33222.3000,33885.5000,32722.3000,33385.5000,16800,2),
(2,6,N'2025-01-09',32644.5000,33444.5000,32144.5000,32944.5000,17000,2),
(2,6,N'2025-01-10',32169.8000,32830.8000,31669.8000,32330.8000,17200,2),
(2,6,N'2025-01-13',31916.3000,32416.3000,31290.2000,31790.2000,17400,2),
(2,6,N'2025-01-14',31840.1000,32340.1000,31042.9000,31542.9000,17600,2),
(2,6,N'2025-01-15',31901.9000,32401.9000,31206.8000,31706.8000,17800,2),
(2,6,N'2025-01-16',32169.7000,32756.1000,31669.7000,32256.1000,18000,2),
(2,6,N'2025-01-17',32741.9000,33530.3000,32241.9000,33030.3000,18200,2),
(2,6,N'2025-01-20',33565.2000,34290.5000,33065.2000,33790.5000,18400,2),
(2,6,N'2025-01-21',34347.4000,34847.4000,33802.4000,34302.4000,18600,2),
(2,6,N'2025-01-22',34692.7000,35192.7000,33918.8000,34418.8000,18800,2),
(2,6,N'2025-01-23',34381.3000,34881.3000,33630.3000,34130.3000,19000,2),
(2,6,N'2025-01-24',33566.6000,34069.3000,33066.6000,33569.3000,19200,2),
(2,6,N'2025-01-27',32709.2000,33463.1000,32209.2000,32963.1000,19400,2),
(2,6,N'2025-01-28',32283.2000,33054.9000,31783.2000,32554.9000,19600,2),
(2,6,N'2025-01-29',32479.1000,33018.8000,31979.1000,32518.8000,19800,2),
(2,6,N'2025-01-30',33127.6000,33627.6000,32398.8000,32898.8000,20000,2),
(2,6,N'2025-01-31',33880.5000,34380.5000,33093.6000,33593.6000,20200,2),
(2,6,N'2025-02-03',34473.3000,34973.3000,33892.000,34392.000,20400,2),
(2,6,N'2025-02-04',34847.3000,35546.4000,34347.3000,35046.4000,20600,2),
(2,6,N'2025-02-05',35063.4000,35859.8000,34563.4000,35359.8000,20800,2),
(2,6,N'2025-02-06',35132.8000,35754.000,34632.8000,35254.000,21000,2),
(2,6,N'2025-02-07',34962.9000,35462.9000,34297.5000,34797.5000,21200,2),
(2,6,N'2025-02-10',34481.2000,34981.2000,33681.2000,34181.2000,21400,2),
(2,6,N'2025-02-11',33810.5000,34310.5000,33151.8000,33651.8000,21600,2),
(2,6,N'2025-02-13',33315.8000,34113.3000,32815.8000,33613.3000,22000,2),
(2,6,N'2025-02-14',33987.4000,34680.5000,33487.4000,34180.5000,22200,2),
(2,6,N'2025-02-17',35049.5000,35549.5000,34460.6000,34960.6000,22400,2),
(2,6,N'2025-02-18',36001.7000,36501.7000,35212.6000,35712.6000,22600,2),
(2,6,N'2025-02-19',36428.6000,36928.6000,35705.1000,36205.1000,22800,2),
(2,7,N'2025-01-02',34985.5000,35485.5000,34288.4000,34788.4000,17000,2),
(2,7,N'2025-01-03',35548.3000,36048.3000,34751.5000,35251.5000,17200,2),
(2,7,N'2025-01-06',35432.5000,35932.5000,34808.9000,35308.9000,17400,2),
(2,7,N'2025-01-07',34808.7000,35471.9000,34308.7000,34971.9000,17600,2),
(2,7,N'2025-01-08',34089.7000,34889.7000,33589.7000,34389.7000,17800,2),
(2,7,N'2025-01-09',33636.2000,34297.2000,33136.2000,33797.2000,18000,2),
(2,7,N'2025-01-10',33558.8000,34058.8000,32932.7000,33432.7000,18200,2),
(2,7,N'2025-01-13',33752.2000,34252.2000,32955.000,33455.000,18400,2),
(2,7,N'2025-01-14',34082.9000,34582.9000,33387.8000,33887.8000,18600,2),
(2,7,N'2025-01-15',34524.9000,35111.3000,34024.9000,34611.3000,18800,2),
(2,7,N'2025-01-16',35115.8000,35904.2000,34615.8000,35404.2000,19000,2),
(2,7,N'2025-01-17',35795.7000,36521.000,35295.7000,36021.000,19200,2),
(2,7,N'2025-01-20',36322.6000,36822.6000,35777.6000,36277.6000,19400,2),
(2,7,N'2025-01-21',36389.8000,36889.8000,35615.9000,36115.9000,19600,2),
(2,7,N'2025-01-22',35874.7000,36374.7000,35123.7000,35623.7000,19800,2),
(2,7,N'2025-01-23',35001.8000,35504.5000,34501.8000,35004.5000,20000,2),
(2,7,N'2025-01-24',34252.1000,35006.000,33752.1000,34506.000,20200,2),
(2,7,N'2025-01-27',34062.000,34833.7000,33562.000,34333.7000,20400,2),
(2,7,N'2025-01-28',34539.7000,35079.4000,34039.7000,34579.4000,20600,2),
(2,7,N'2025-01-29',35417.3000,35917.3000,34688.5000,35188.5000,20800,2),
(2,7,N'2025-01-30',36266.8000,36766.8000,35479.9000,35979.9000,21000,2),
(2,7,N'2025-01-31',36789.7000,37289.7000,36208.4000,36708.4000,21200,2),
(2,7,N'2025-02-03',36951.9000,37651.000,36451.9000,37151.000,21400,2),
(2,7,N'2025-02-04',36888.2000,37684.6000,36388.2000,37184.6000,21600,2),
(2,7,N'2025-02-05',36707.6000,37328.8000,36207.6000,36828.8000,21800,2),
(2,7,N'2025-02-06',36404.8000,36904.8000,35739.4000,36239.4000,22000,2),
(2,7,N'2025-02-07',35953.7000,36453.7000,35153.7000,35653.7000,22200,2),
(2,7,N'2025-02-10',35466.4000,35966.4000,34807.7000,35307.7000,22400,2),
(2,7,N'2025-02-11',35225.3000,35853.8000,34725.3000,35353.8000,22600,2),
(2,7,N'2025-02-12',35509.8000,36307.3000,35009.8000,35807.3000,22800,2),
(2,7,N'2025-02-13',36348.1000,37041.2000,35848.1000,36541.2000,23000,2),
(2,7,N'2025-02-14',37419.4000,37919.4000,36830.5000,37330.5000,23200,2),
(2,7,N'2025-02-17',38220.2000,38720.2000,37431.1000,37931.1000,23400,2),
(2,7,N'2025-02-18',38387.9000,38887.9000,37664.4000,38164.4000,23600,2),
(2,7,N'2025-02-19',37932.9000,38480.5000,37432.9000,37980.5000,23800,2),
(2,8,N'2025-02-03',38537.000,39333.4000,38037.000,38833.4000,22400,2),
(2,8,N'2025-02-04',38176.8000,38798.000,37676.8000,38298.000,22600,2),
(2,8,N'2025-02-05',37848.3000,38348.3000,37182.9000,37682.9000,22800,2),
(2,8,N'2025-02-06',37534.5000,38034.5000,36734.5000,37234.5000,23000,2),
(2,8,N'2025-02-07',37299.6000,37799.6000,36640.9000,37140.9000,23200,2),
(2,8,N'2025-02-11',37830.5000,38628.000,37330.5000,38128.000,23600,2),
(2,8,N'2025-02-12',38733.8000,39426.9000,38233.8000,38926.9000,23800,2),
(2,8,N'2025-02-13',39704.000,40204.000,39115.1000,39615.1000,24000,2),
(2,8,N'2025-02-14',40272.7000,40772.7000,39483.6000,39983.6000,24200,2),
(2,8,N'2025-02-17',40158.6000,40658.6000,39435.1000,39935.1000,24400,2),
(2,8,N'2025-02-18',39470.5000,40018.1000,38970.5000,39518.1000,24600,2),
(2,8,N'2025-02-19',38634.6000,39409.6000,38134.6000,38909.6000,24800,2)
) v([DatasetId],[StockId],[TradeDate],[OpenPrice],[HighPrice],[LowPrice],[ClosePrice],[Volume],[BatchId]) ON d.[DatasetId]=v.[DatasetId] AND d.[StockId]=v.[StockId] AND d.[TradeDate]=v.[TradeDate] WHERE EXISTS(SELECT d.[DatasetId],d.[StockId],d.[TradeDate],d.[OpenPrice],d.[HighPrice],d.[LowPrice],d.[ClosePrice],d.[Volume],d.[BatchId] EXCEPT SELECT v.[DatasetId],v.[StockId],v.[TradeDate],v.[OpenPrice],v.[HighPrice],v.[LowPrice],v.[ClosePrice],v.[Volume],v.[BatchId])) THROW 51100,N'Import conflict: DailyPrice',1;
 INSERT dbo.[DailyPrice]([DatasetId],[StockId],[TradeDate],[OpenPrice],[HighPrice],[LowPrice],[ClosePrice],[Volume],[BatchId]) SELECT v.[DatasetId],v.[StockId],v.[TradeDate],v.[OpenPrice],v.[HighPrice],v.[LowPrice],v.[ClosePrice],v.[Volume],v.[BatchId] FROM (VALUES
(2,5,N'2025-02-17',31723.000,32416.1000,31223.000,31916.1000,21400,2),
(2,5,N'2025-02-18',32666.9000,33166.9000,32078.000,32578.000,21600,2),
(2,5,N'2025-02-19',33666.000,34166.000,32876.9000,33376.9000,21800,2),
(2,6,N'2025-01-02',31580.9000,32164.7000,31080.9000,31664.7000,16000,2),
(2,6,N'2025-01-03',32660.9000,33160.9000,31963.8000,32463.8000,16200,2),
(2,6,N'2025-01-06',33429.2000,33929.2000,32632.4000,33132.4000,16400,2),
(2,6,N'2025-01-07',33591.9000,34091.9000,32968.3000,33468.3000,16600,2),
(2,6,N'2025-01-08',33222.3000,33885.5000,32722.3000,33385.5000,16800,2),
(2,6,N'2025-01-09',32644.5000,33444.5000,32144.5000,32944.5000,17000,2),
(2,6,N'2025-01-10',32169.8000,32830.8000,31669.8000,32330.8000,17200,2),
(2,6,N'2025-01-13',31916.3000,32416.3000,31290.2000,31790.2000,17400,2),
(2,6,N'2025-01-14',31840.1000,32340.1000,31042.9000,31542.9000,17600,2),
(2,6,N'2025-01-15',31901.9000,32401.9000,31206.8000,31706.8000,17800,2),
(2,6,N'2025-01-16',32169.7000,32756.1000,31669.7000,32256.1000,18000,2),
(2,6,N'2025-01-17',32741.9000,33530.3000,32241.9000,33030.3000,18200,2),
(2,6,N'2025-01-20',33565.2000,34290.5000,33065.2000,33790.5000,18400,2),
(2,6,N'2025-01-21',34347.4000,34847.4000,33802.4000,34302.4000,18600,2),
(2,6,N'2025-01-22',34692.7000,35192.7000,33918.8000,34418.8000,18800,2),
(2,6,N'2025-01-23',34381.3000,34881.3000,33630.3000,34130.3000,19000,2),
(2,6,N'2025-01-24',33566.6000,34069.3000,33066.6000,33569.3000,19200,2),
(2,6,N'2025-01-27',32709.2000,33463.1000,32209.2000,32963.1000,19400,2),
(2,6,N'2025-01-28',32283.2000,33054.9000,31783.2000,32554.9000,19600,2),
(2,6,N'2025-01-29',32479.1000,33018.8000,31979.1000,32518.8000,19800,2),
(2,6,N'2025-01-30',33127.6000,33627.6000,32398.8000,32898.8000,20000,2),
(2,6,N'2025-01-31',33880.5000,34380.5000,33093.6000,33593.6000,20200,2),
(2,6,N'2025-02-03',34473.3000,34973.3000,33892.000,34392.000,20400,2),
(2,6,N'2025-02-04',34847.3000,35546.4000,34347.3000,35046.4000,20600,2),
(2,6,N'2025-02-05',35063.4000,35859.8000,34563.4000,35359.8000,20800,2),
(2,6,N'2025-02-06',35132.8000,35754.000,34632.8000,35254.000,21000,2),
(2,6,N'2025-02-07',34962.9000,35462.9000,34297.5000,34797.5000,21200,2),
(2,6,N'2025-02-10',34481.2000,34981.2000,33681.2000,34181.2000,21400,2),
(2,6,N'2025-02-11',33810.5000,34310.5000,33151.8000,33651.8000,21600,2),
(2,6,N'2025-02-13',33315.8000,34113.3000,32815.8000,33613.3000,22000,2),
(2,6,N'2025-02-14',33987.4000,34680.5000,33487.4000,34180.5000,22200,2),
(2,6,N'2025-02-17',35049.5000,35549.5000,34460.6000,34960.6000,22400,2),
(2,6,N'2025-02-18',36001.7000,36501.7000,35212.6000,35712.6000,22600,2),
(2,6,N'2025-02-19',36428.6000,36928.6000,35705.1000,36205.1000,22800,2),
(2,7,N'2025-01-02',34985.5000,35485.5000,34288.4000,34788.4000,17000,2),
(2,7,N'2025-01-03',35548.3000,36048.3000,34751.5000,35251.5000,17200,2),
(2,7,N'2025-01-06',35432.5000,35932.5000,34808.9000,35308.9000,17400,2),
(2,7,N'2025-01-07',34808.7000,35471.9000,34308.7000,34971.9000,17600,2),
(2,7,N'2025-01-08',34089.7000,34889.7000,33589.7000,34389.7000,17800,2),
(2,7,N'2025-01-09',33636.2000,34297.2000,33136.2000,33797.2000,18000,2),
(2,7,N'2025-01-10',33558.8000,34058.8000,32932.7000,33432.7000,18200,2),
(2,7,N'2025-01-13',33752.2000,34252.2000,32955.000,33455.000,18400,2),
(2,7,N'2025-01-14',34082.9000,34582.9000,33387.8000,33887.8000,18600,2),
(2,7,N'2025-01-15',34524.9000,35111.3000,34024.9000,34611.3000,18800,2),
(2,7,N'2025-01-16',35115.8000,35904.2000,34615.8000,35404.2000,19000,2),
(2,7,N'2025-01-17',35795.7000,36521.000,35295.7000,36021.000,19200,2),
(2,7,N'2025-01-20',36322.6000,36822.6000,35777.6000,36277.6000,19400,2),
(2,7,N'2025-01-21',36389.8000,36889.8000,35615.9000,36115.9000,19600,2),
(2,7,N'2025-01-22',35874.7000,36374.7000,35123.7000,35623.7000,19800,2),
(2,7,N'2025-01-23',35001.8000,35504.5000,34501.8000,35004.5000,20000,2),
(2,7,N'2025-01-24',34252.1000,35006.000,33752.1000,34506.000,20200,2),
(2,7,N'2025-01-27',34062.000,34833.7000,33562.000,34333.7000,20400,2),
(2,7,N'2025-01-28',34539.7000,35079.4000,34039.7000,34579.4000,20600,2),
(2,7,N'2025-01-29',35417.3000,35917.3000,34688.5000,35188.5000,20800,2),
(2,7,N'2025-01-30',36266.8000,36766.8000,35479.9000,35979.9000,21000,2),
(2,7,N'2025-01-31',36789.7000,37289.7000,36208.4000,36708.4000,21200,2),
(2,7,N'2025-02-03',36951.9000,37651.000,36451.9000,37151.000,21400,2),
(2,7,N'2025-02-04',36888.2000,37684.6000,36388.2000,37184.6000,21600,2),
(2,7,N'2025-02-05',36707.6000,37328.8000,36207.6000,36828.8000,21800,2),
(2,7,N'2025-02-06',36404.8000,36904.8000,35739.4000,36239.4000,22000,2),
(2,7,N'2025-02-07',35953.7000,36453.7000,35153.7000,35653.7000,22200,2),
(2,7,N'2025-02-10',35466.4000,35966.4000,34807.7000,35307.7000,22400,2),
(2,7,N'2025-02-11',35225.3000,35853.8000,34725.3000,35353.8000,22600,2),
(2,7,N'2025-02-12',35509.8000,36307.3000,35009.8000,35807.3000,22800,2),
(2,7,N'2025-02-13',36348.1000,37041.2000,35848.1000,36541.2000,23000,2),
(2,7,N'2025-02-14',37419.4000,37919.4000,36830.5000,37330.5000,23200,2),
(2,7,N'2025-02-17',38220.2000,38720.2000,37431.1000,37931.1000,23400,2),
(2,7,N'2025-02-18',38387.9000,38887.9000,37664.4000,38164.4000,23600,2),
(2,7,N'2025-02-19',37932.9000,38480.5000,37432.9000,37980.5000,23800,2),
(2,8,N'2025-02-03',38537.000,39333.4000,38037.000,38833.4000,22400,2),
(2,8,N'2025-02-04',38176.8000,38798.000,37676.8000,38298.000,22600,2),
(2,8,N'2025-02-05',37848.3000,38348.3000,37182.9000,37682.9000,22800,2),
(2,8,N'2025-02-06',37534.5000,38034.5000,36734.5000,37234.5000,23000,2),
(2,8,N'2025-02-07',37299.6000,37799.6000,36640.9000,37140.9000,23200,2),
(2,8,N'2025-02-11',37830.5000,38628.000,37330.5000,38128.000,23600,2),
(2,8,N'2025-02-12',38733.8000,39426.9000,38233.8000,38926.9000,23800,2),
(2,8,N'2025-02-13',39704.000,40204.000,39115.1000,39615.1000,24000,2),
(2,8,N'2025-02-14',40272.7000,40772.7000,39483.6000,39983.6000,24200,2),
(2,8,N'2025-02-17',40158.6000,40658.6000,39435.1000,39935.1000,24400,2),
(2,8,N'2025-02-18',39470.5000,40018.1000,38970.5000,39518.1000,24600,2),
(2,8,N'2025-02-19',38634.6000,39409.6000,38134.6000,38909.6000,24800,2)
) v([DatasetId],[StockId],[TradeDate],[OpenPrice],[HighPrice],[LowPrice],[ClosePrice],[Volume],[BatchId]) WHERE NOT EXISTS(SELECT 1 FROM dbo.[DailyPrice] d WITH(UPDLOCK,HOLDLOCK) WHERE d.[DatasetId]=v.[DatasetId] AND d.[StockId]=v.[StockId] AND d.[TradeDate]=v.[TradeDate]);
 SET @Added=@Added+@@ROWCOUNT;
 PRINT N'DailyPrice: input 534 rows, inserted ' + CONVERT(nvarchar(20),@Added);
 SET @Added=0;
 IF EXISTS(SELECT 1 FROM dbo.[ForecastModel] d JOIN (VALUES
(1,N'demo_baseline',N'Baseline mô phỏng',N'Mô phỏng phục vụ kiểm thử'),
(2,N'demo_model_b',N'Mô hình B mô phỏng',N'Mô phỏng phục vụ kiểm thử')
) v([ModelId],[ModelCode],[ModelName],[MethodNote]) ON d.[ModelId]=v.[ModelId] WHERE EXISTS(SELECT d.[ModelId],d.[ModelCode],d.[ModelName],d.[MethodNote] EXCEPT SELECT v.[ModelId],v.[ModelCode],v.[ModelName],v.[MethodNote])) THROW 51100,N'Import conflict: ForecastModel',1;
 INSERT dbo.[ForecastModel]([ModelId],[ModelCode],[ModelName],[MethodNote]) SELECT v.[ModelId],v.[ModelCode],v.[ModelName],v.[MethodNote] FROM (VALUES
(1,N'demo_baseline',N'Baseline mô phỏng',N'Mô phỏng phục vụ kiểm thử'),
(2,N'demo_model_b',N'Mô hình B mô phỏng',N'Mô phỏng phục vụ kiểm thử')
) v([ModelId],[ModelCode],[ModelName],[MethodNote]) WHERE NOT EXISTS(SELECT 1 FROM dbo.[ForecastModel] d WITH(UPDLOCK,HOLDLOCK) WHERE d.[ModelId]=v.[ModelId]);
 SET @Added=@Added+@@ROWCOUNT;
 PRINT N'ForecastModel: input 2 rows, inserted ' + CONVERT(nvarchar(20),@Added);
 SET @Added=0;
 IF EXISTS(SELECT 1 FROM dbo.[TargetDefinition] d JOIN (VALUES
(1,N'CLOSE_UP_5',5,N'PROBABILITY_CLOSE_UP',N'CLOSE_TARGET_GT_CLOSE_ORIGIN_ELSE_ZERO')
) v([TargetId],[TargetCode],[HorizonSessions],[OutputType],[LabelRule]) ON d.[TargetId]=v.[TargetId] WHERE EXISTS(SELECT d.[TargetId],d.[TargetCode],d.[HorizonSessions],d.[OutputType],d.[LabelRule] EXCEPT SELECT v.[TargetId],v.[TargetCode],v.[HorizonSessions],v.[OutputType],v.[LabelRule])) THROW 51100,N'Import conflict: TargetDefinition',1;
 INSERT dbo.[TargetDefinition]([TargetId],[TargetCode],[HorizonSessions],[OutputType],[LabelRule]) SELECT v.[TargetId],v.[TargetCode],v.[HorizonSessions],v.[OutputType],v.[LabelRule] FROM (VALUES
(1,N'CLOSE_UP_5',5,N'PROBABILITY_CLOSE_UP',N'CLOSE_TARGET_GT_CLOSE_ORIGIN_ELSE_ZERO')
) v([TargetId],[TargetCode],[HorizonSessions],[OutputType],[LabelRule]) WHERE NOT EXISTS(SELECT 1 FROM dbo.[TargetDefinition] d WITH(UPDLOCK,HOLDLOCK) WHERE d.[TargetId]=v.[TargetId]);
 SET @Added=@Added+@@ROWCOUNT;
 PRINT N'TargetDefinition: input 1 rows, inserted ' + CONVERT(nvarchar(20),@Added);
 SET @Added=0;
 IF EXISTS(SELECT 1 FROM dbo.[ModelRun] d JOIN (VALUES
(1,N'DEMO_MODEL1_H5',1,1,1,N'2022-01-01',N'2023-12-31',N'2024-12-31',NULL,0.5,N'SYNTHETIC_TEST',N'generated deterministic synthetic fixture',NULL),
(2,N'DEMO_MODEL2_H5',2,1,1,N'2022-01-01',N'2023-12-31',N'2024-12-31',NULL,0.5,N'SYNTHETIC_TEST',N'generated deterministic synthetic fixture',NULL),
(3,N'DEMO_MODEL1_H5_ALT',1,2,1,N'2022-01-01',N'2023-12-31',N'2024-12-31',NULL,0.5,N'SYNTHETIC_TEST',N'generated deterministic synthetic fixture (V2)',NULL),
(4,N'DEMO_MODEL2_H5_ALT',2,2,1,N'2022-01-01',N'2023-12-31',N'2024-12-31',NULL,0.5,N'SYNTHETIC_TEST',N'generated deterministic synthetic fixture (V2)',NULL)
) v([RunId],[RunCode],[ModelId],[DatasetId],[TargetId],[TrainStart],[TrainEnd],[ValidationEnd],[SelectedC],[Threshold],[EvaluationClass],[SourceRun],[CompletedAt]) ON d.[RunId]=v.[RunId] WHERE EXISTS(SELECT d.[RunId],d.[RunCode],d.[ModelId],d.[DatasetId],d.[TargetId],d.[TrainStart],d.[TrainEnd],d.[ValidationEnd],d.[SelectedC],d.[Threshold],d.[EvaluationClass],d.[SourceRun],d.[CompletedAt] EXCEPT SELECT v.[RunId],v.[RunCode],v.[ModelId],v.[DatasetId],v.[TargetId],v.[TrainStart],v.[TrainEnd],v.[ValidationEnd],v.[SelectedC],v.[Threshold],v.[EvaluationClass],v.[SourceRun],v.[CompletedAt])) THROW 51100,N'Import conflict: ModelRun',1;
 INSERT dbo.[ModelRun]([RunId],[RunCode],[ModelId],[DatasetId],[TargetId],[TrainStart],[TrainEnd],[ValidationEnd],[SelectedC],[Threshold],[EvaluationClass],[SourceRun],[CompletedAt]) SELECT v.[RunId],v.[RunCode],v.[ModelId],v.[DatasetId],v.[TargetId],v.[TrainStart],v.[TrainEnd],v.[ValidationEnd],v.[SelectedC],v.[Threshold],v.[EvaluationClass],v.[SourceRun],v.[CompletedAt] FROM (VALUES
(1,N'DEMO_MODEL1_H5',1,1,1,N'2022-01-01',N'2023-12-31',N'2024-12-31',NULL,0.5,N'SYNTHETIC_TEST',N'generated deterministic synthetic fixture',NULL),
(2,N'DEMO_MODEL2_H5',2,1,1,N'2022-01-01',N'2023-12-31',N'2024-12-31',NULL,0.5,N'SYNTHETIC_TEST',N'generated deterministic synthetic fixture',NULL),
(3,N'DEMO_MODEL1_H5_ALT',1,2,1,N'2022-01-01',N'2023-12-31',N'2024-12-31',NULL,0.5,N'SYNTHETIC_TEST',N'generated deterministic synthetic fixture (V2)',NULL),
(4,N'DEMO_MODEL2_H5_ALT',2,2,1,N'2022-01-01',N'2023-12-31',N'2024-12-31',NULL,0.5,N'SYNTHETIC_TEST',N'generated deterministic synthetic fixture (V2)',NULL)
) v([RunId],[RunCode],[ModelId],[DatasetId],[TargetId],[TrainStart],[TrainEnd],[ValidationEnd],[SelectedC],[Threshold],[EvaluationClass],[SourceRun],[CompletedAt]) WHERE NOT EXISTS(SELECT 1 FROM dbo.[ModelRun] d WITH(UPDLOCK,HOLDLOCK) WHERE d.[RunId]=v.[RunId]);
 SET @Added=@Added+@@ROWCOUNT;
 PRINT N'ModelRun: input 4 rows, inserted ' + CONVERT(nvarchar(20),@Added);
 SET @Added=0;
 IF EXISTS(SELECT 1 FROM dbo.[ForecastOrigin] d JOIN (VALUES
(1,N'2025-01-02',N'2025-01-09'),
(1,N'2025-01-03',N'2025-01-10'),
(1,N'2025-01-06',N'2025-01-13'),
(1,N'2025-01-07',N'2025-01-14'),
(1,N'2025-01-08',N'2025-01-15'),
(1,N'2025-01-09',N'2025-01-16'),
(1,N'2025-01-10',N'2025-01-17'),
(1,N'2025-01-13',N'2025-01-20'),
(1,N'2025-01-14',N'2025-01-21'),
(1,N'2025-01-15',N'2025-01-22'),
(1,N'2025-01-16',N'2025-01-23'),
(1,N'2025-01-17',N'2025-01-24'),
(1,N'2025-01-20',N'2025-01-27'),
(1,N'2025-01-21',N'2025-01-28'),
(1,N'2025-01-22',N'2025-01-29'),
(1,N'2025-01-23',N'2025-01-30'),
(1,N'2025-02-17',N'2025-02-24'),
(2,N'2025-01-02',N'2025-01-09'),
(2,N'2025-01-03',N'2025-01-10'),
(2,N'2025-01-06',N'2025-01-13'),
(2,N'2025-01-07',N'2025-01-14'),
(2,N'2025-01-08',N'2025-01-15'),
(2,N'2025-01-09',N'2025-01-16'),
(2,N'2025-01-10',N'2025-01-17'),
(2,N'2025-01-13',N'2025-01-20'),
(2,N'2025-01-14',N'2025-01-21'),
(2,N'2025-01-15',N'2025-01-22'),
(2,N'2025-01-16',N'2025-01-23'),
(2,N'2025-01-17',N'2025-01-24'),
(2,N'2025-01-20',N'2025-01-27'),
(2,N'2025-01-21',N'2025-01-28'),
(2,N'2025-01-22',N'2025-01-29'),
(2,N'2025-01-23',N'2025-01-30'),
(2,N'2025-02-17',N'2025-02-24'),
(3,N'2025-01-02',N'2025-01-09'),
(3,N'2025-01-03',N'2025-01-10'),
(3,N'2025-01-06',N'2025-01-13'),
(3,N'2025-01-07',N'2025-01-14'),
(3,N'2025-01-08',N'2025-01-15'),
(3,N'2025-01-09',N'2025-01-16'),
(3,N'2025-01-10',N'2025-01-17'),
(3,N'2025-01-13',N'2025-01-20'),
(3,N'2025-01-14',N'2025-01-21'),
(3,N'2025-01-15',N'2025-01-22'),
(3,N'2025-01-16',N'2025-01-23'),
(3,N'2025-01-17',N'2025-01-24'),
(3,N'2025-01-20',N'2025-01-27'),
(3,N'2025-01-21',N'2025-01-28'),
(3,N'2025-01-22',N'2025-01-29'),
(3,N'2025-01-23',N'2025-01-30'),
(3,N'2025-02-17',N'2025-02-24'),
(4,N'2025-01-02',N'2025-01-09'),
(4,N'2025-01-03',N'2025-01-10'),
(4,N'2025-01-06',N'2025-01-13'),
(4,N'2025-01-07',N'2025-01-14'),
(4,N'2025-01-08',N'2025-01-15'),
(4,N'2025-01-09',N'2025-01-16'),
(4,N'2025-01-10',N'2025-01-17'),
(4,N'2025-01-13',N'2025-01-20'),
(4,N'2025-01-14',N'2025-01-21'),
(4,N'2025-01-15',N'2025-01-22'),
(4,N'2025-01-16',N'2025-01-23'),
(4,N'2025-01-17',N'2025-01-24'),
(4,N'2025-01-20',N'2025-01-27'),
(4,N'2025-01-21',N'2025-01-28'),
(4,N'2025-01-22',N'2025-01-29'),
(4,N'2025-01-23',N'2025-01-30'),
(4,N'2025-02-17',N'2025-02-24')
) v([RunId],[OriginDate],[TargetDate]) ON d.[RunId]=v.[RunId] AND d.[OriginDate]=v.[OriginDate] WHERE EXISTS(SELECT d.[RunId],d.[OriginDate],d.[TargetDate] EXCEPT SELECT v.[RunId],v.[OriginDate],v.[TargetDate])) THROW 51100,N'Import conflict: ForecastOrigin',1;
 INSERT dbo.[ForecastOrigin]([RunId],[OriginDate],[TargetDate]) SELECT v.[RunId],v.[OriginDate],v.[TargetDate] FROM (VALUES
(1,N'2025-01-02',N'2025-01-09'),
(1,N'2025-01-03',N'2025-01-10'),
(1,N'2025-01-06',N'2025-01-13'),
(1,N'2025-01-07',N'2025-01-14'),
(1,N'2025-01-08',N'2025-01-15'),
(1,N'2025-01-09',N'2025-01-16'),
(1,N'2025-01-10',N'2025-01-17'),
(1,N'2025-01-13',N'2025-01-20'),
(1,N'2025-01-14',N'2025-01-21'),
(1,N'2025-01-15',N'2025-01-22'),
(1,N'2025-01-16',N'2025-01-23'),
(1,N'2025-01-17',N'2025-01-24'),
(1,N'2025-01-20',N'2025-01-27'),
(1,N'2025-01-21',N'2025-01-28'),
(1,N'2025-01-22',N'2025-01-29'),
(1,N'2025-01-23',N'2025-01-30'),
(1,N'2025-02-17',N'2025-02-24'),
(2,N'2025-01-02',N'2025-01-09'),
(2,N'2025-01-03',N'2025-01-10'),
(2,N'2025-01-06',N'2025-01-13'),
(2,N'2025-01-07',N'2025-01-14'),
(2,N'2025-01-08',N'2025-01-15'),
(2,N'2025-01-09',N'2025-01-16'),
(2,N'2025-01-10',N'2025-01-17'),
(2,N'2025-01-13',N'2025-01-20'),
(2,N'2025-01-14',N'2025-01-21'),
(2,N'2025-01-15',N'2025-01-22'),
(2,N'2025-01-16',N'2025-01-23'),
(2,N'2025-01-17',N'2025-01-24'),
(2,N'2025-01-20',N'2025-01-27'),
(2,N'2025-01-21',N'2025-01-28'),
(2,N'2025-01-22',N'2025-01-29'),
(2,N'2025-01-23',N'2025-01-30'),
(2,N'2025-02-17',N'2025-02-24'),
(3,N'2025-01-02',N'2025-01-09'),
(3,N'2025-01-03',N'2025-01-10'),
(3,N'2025-01-06',N'2025-01-13'),
(3,N'2025-01-07',N'2025-01-14'),
(3,N'2025-01-08',N'2025-01-15'),
(3,N'2025-01-09',N'2025-01-16'),
(3,N'2025-01-10',N'2025-01-17'),
(3,N'2025-01-13',N'2025-01-20'),
(3,N'2025-01-14',N'2025-01-21'),
(3,N'2025-01-15',N'2025-01-22'),
(3,N'2025-01-16',N'2025-01-23'),
(3,N'2025-01-17',N'2025-01-24'),
(3,N'2025-01-20',N'2025-01-27'),
(3,N'2025-01-21',N'2025-01-28'),
(3,N'2025-01-22',N'2025-01-29'),
(3,N'2025-01-23',N'2025-01-30'),
(3,N'2025-02-17',N'2025-02-24'),
(4,N'2025-01-02',N'2025-01-09'),
(4,N'2025-01-03',N'2025-01-10'),
(4,N'2025-01-06',N'2025-01-13'),
(4,N'2025-01-07',N'2025-01-14'),
(4,N'2025-01-08',N'2025-01-15'),
(4,N'2025-01-09',N'2025-01-16'),
(4,N'2025-01-10',N'2025-01-17'),
(4,N'2025-01-13',N'2025-01-20'),
(4,N'2025-01-14',N'2025-01-21'),
(4,N'2025-01-15',N'2025-01-22'),
(4,N'2025-01-16',N'2025-01-23'),
(4,N'2025-01-17',N'2025-01-24'),
(4,N'2025-01-20',N'2025-01-27'),
(4,N'2025-01-21',N'2025-01-28'),
(4,N'2025-01-22',N'2025-01-29'),
(4,N'2025-01-23',N'2025-01-30'),
(4,N'2025-02-17',N'2025-02-24')
) v([RunId],[OriginDate],[TargetDate]) WHERE NOT EXISTS(SELECT 1 FROM dbo.[ForecastOrigin] d WITH(UPDLOCK,HOLDLOCK) WHERE d.[RunId]=v.[RunId] AND d.[OriginDate]=v.[OriginDate]);
 SET @Added=@Added+@@ROWCOUNT;
 PRINT N'ForecastOrigin: input 68 rows, inserted ' + CONVERT(nvarchar(20),@Added);
 SET @Added=0;
 IF EXISTS(SELECT 1 FROM dbo.[Prediction] d JOIN (VALUES
(1,1,N'2025-01-02',0.5),
(1,1,N'2025-01-03',0.5),
(1,1,N'2025-01-06',0.5),
(1,1,N'2025-01-07',0.5),
(1,1,N'2025-01-08',0.5),
(1,1,N'2025-01-09',0.5),
(1,1,N'2025-01-10',0.5),
(1,1,N'2025-01-13',0.5),
(1,1,N'2025-01-14',0.5),
(1,1,N'2025-01-15',0.5),
(1,1,N'2025-01-16',0.5),
(1,1,N'2025-01-17',0.5),
(1,1,N'2025-01-20',0.5),
(1,1,N'2025-01-21',0.5),
(1,1,N'2025-01-22',0.5),
(1,1,N'2025-01-23',0.5),
(2,1,N'2025-01-02',0.73561188),
(2,1,N'2025-01-03',0.7792986),
(2,1,N'2025-01-06',0.75460328),
(2,1,N'2025-01-07',0.6675722),
(2,1,N'2025-01-08',0.5395136),
(2,1,N'2025-01-09',0.4017807),
(2,1,N'2025-01-10',0.2880953),
(2,1,N'2025-01-13',0.22629157),
(2,1,N'2025-01-14',0.2315012),
(2,1,N'2025-01-15',0.30244871),
(2,1,N'2025-01-16',0.42176366),
(2,1,N'2025-01-17',0.5602336),
(2,1,N'2025-01-20',0.68395625),
(2,1,N'2025-01-21',0.76263999),
(2,1,N'2025-01-22',0.77702031),
(2,1,N'2025-01-23',0.72357639),
(1,2,N'2025-01-02',0.5),
(1,2,N'2025-01-03',0.5),
(1,2,N'2025-01-06',0.5),
(1,2,N'2025-01-07',0.5),
(1,2,N'2025-01-08',0.5),
(1,2,N'2025-01-09',0.5),
(1,2,N'2025-01-10',0.5),
(1,2,N'2025-01-13',0.5),
(1,2,N'2025-01-14',0.5),
(1,2,N'2025-01-15',0.5),
(1,2,N'2025-01-16',0.5),
(1,2,N'2025-01-17',0.5),
(1,2,N'2025-01-20',0.5),
(1,2,N'2025-01-21',0.5),
(1,2,N'2025-01-22',0.5),
(1,2,N'2025-01-23',0.5),
(2,2,N'2025-01-02',0.75460328),
(2,2,N'2025-01-03',0.6675722),
(2,2,N'2025-01-06',0.5395136),
(2,2,N'2025-01-07',0.4017807),
(2,2,N'2025-01-08',0.2880953),
(2,2,N'2025-01-09',0.22629157),
(2,2,N'2025-01-10',0.2315012),
(2,2,N'2025-01-13',0.30244871),
(2,2,N'2025-01-14',0.42176366),
(2,2,N'2025-01-15',0.5602336),
(2,2,N'2025-01-16',0.68395625),
(2,2,N'2025-01-17',0.76263999),
(2,2,N'2025-01-20',0.77702031),
(2,2,N'2025-01-21',0.72357639),
(2,2,N'2025-01-22',0.61539318),
(2,2,N'2025-01-23',0.47895769),
(1,3,N'2025-01-02',0.5),
(1,3,N'2025-01-03',0.5),
(1,3,N'2025-01-06',0.5),
(1,3,N'2025-01-07',0.5),
(1,3,N'2025-01-08',0.5),
(1,3,N'2025-01-09',0.5),
(1,3,N'2025-01-10',0.5),
(1,3,N'2025-01-13',0.5),
(1,3,N'2025-01-14',0.5),
(1,3,N'2025-01-15',0.5),
(1,3,N'2025-01-16',0.5),
(1,3,N'2025-01-17',0.5),
(1,3,N'2025-01-20',0.5),
(1,3,N'2025-01-21',0.5),
(1,3,N'2025-01-22',0.5),
(1,3,N'2025-01-23',0.5),
(2,3,N'2025-01-02',0.5395136),
(2,3,N'2025-01-03',0.4017807),
(2,3,N'2025-01-06',0.2880953),
(2,3,N'2025-01-07',0.22629157),
(2,3,N'2025-01-08',0.2315012),
(2,3,N'2025-01-09',0.30244871),
(2,3,N'2025-01-10',0.42176366),
(2,3,N'2025-01-13',0.5602336),
(2,3,N'2025-01-14',0.68395625),
(2,3,N'2025-01-15',0.76263999),
(2,3,N'2025-01-16',0.77702031),
(2,3,N'2025-01-17',0.72357639),
(2,3,N'2025-01-20',0.61539318),
(2,3,N'2025-01-21',0.47895769),
(2,3,N'2025-01-22',0.34767409),
(2,3,N'2025-01-23',0.25368519),
(1,4,N'2025-01-02',0.5),
(1,4,N'2025-01-03',0.5),
(1,4,N'2025-01-06',0.5),
(1,4,N'2025-01-07',0.5),
(1,4,N'2025-01-08',0.5),
(1,4,N'2025-01-09',0.5),
(1,4,N'2025-01-10',0.5),
(1,4,N'2025-01-13',0.5),
(1,4,N'2025-01-14',0.5),
(1,4,N'2025-01-15',0.5),
(1,4,N'2025-01-16',0.5),
(1,4,N'2025-01-17',0.5),
(1,4,N'2025-01-20',0.5),
(1,4,N'2025-01-21',0.5),
(1,4,N'2025-01-22',0.5),
(1,4,N'2025-01-23',0.5),
(2,4,N'2025-01-02',0.2880953),
(2,4,N'2025-01-03',0.22629157),
(2,4,N'2025-01-06',0.2315012),
(2,4,N'2025-01-07',0.30244871),
(2,4,N'2025-01-08',0.42176366),
(2,4,N'2025-01-09',0.5602336),
(2,4,N'2025-01-10',0.68395625),
(2,4,N'2025-01-13',0.76263999),
(2,4,N'2025-01-14',0.77702031),
(2,4,N'2025-01-15',0.72357639),
(2,4,N'2025-01-16',0.61539318),
(2,4,N'2025-01-17',0.47895769),
(2,4,N'2025-01-20',0.34767409),
(2,4,N'2025-01-21',0.25368519),
(2,4,N'2025-01-22',0.22000274),
(2,4,N'2025-01-23',0.25487339),
(1,5,N'2025-01-02',0.5),
(1,5,N'2025-01-03',0.5),
(1,5,N'2025-01-06',0.5),
(1,5,N'2025-01-07',0.5),
(1,5,N'2025-01-08',0.5),
(1,5,N'2025-01-09',0.5),
(1,5,N'2025-01-10',0.5),
(1,5,N'2025-01-13',0.5),
(1,5,N'2025-01-14',0.5),
(1,5,N'2025-01-15',0.5),
(1,5,N'2025-01-16',0.5),
(1,5,N'2025-01-17',0.5),
(1,5,N'2025-01-20',0.5),
(1,5,N'2025-01-21',0.5),
(1,5,N'2025-01-22',0.5),
(1,5,N'2025-01-23',0.5),
(2,5,N'2025-01-02',0.2315012),
(2,5,N'2025-01-03',0.30244871),
(2,5,N'2025-01-06',0.42176366),
(2,5,N'2025-01-07',0.5602336),
(2,5,N'2025-01-08',0.68395625),
(2,5,N'2025-01-09',0.76263999)
) v([RunId],[StockId],[OriginDate],[ProbabilityPositive]) ON d.[RunId]=v.[RunId] AND d.[StockId]=v.[StockId] AND d.[OriginDate]=v.[OriginDate] WHERE EXISTS(SELECT d.[RunId],d.[StockId],d.[OriginDate],d.[ProbabilityPositive] EXCEPT SELECT v.[RunId],v.[StockId],v.[OriginDate],v.[ProbabilityPositive])) THROW 51100,N'Import conflict: Prediction',1;
 INSERT dbo.[Prediction]([RunId],[StockId],[OriginDate],[ProbabilityPositive]) SELECT v.[RunId],v.[StockId],v.[OriginDate],v.[ProbabilityPositive] FROM (VALUES
(1,1,N'2025-01-02',0.5),
(1,1,N'2025-01-03',0.5),
(1,1,N'2025-01-06',0.5),
(1,1,N'2025-01-07',0.5),
(1,1,N'2025-01-08',0.5),
(1,1,N'2025-01-09',0.5),
(1,1,N'2025-01-10',0.5),
(1,1,N'2025-01-13',0.5),
(1,1,N'2025-01-14',0.5),
(1,1,N'2025-01-15',0.5),
(1,1,N'2025-01-16',0.5),
(1,1,N'2025-01-17',0.5),
(1,1,N'2025-01-20',0.5),
(1,1,N'2025-01-21',0.5),
(1,1,N'2025-01-22',0.5),
(1,1,N'2025-01-23',0.5),
(2,1,N'2025-01-02',0.73561188),
(2,1,N'2025-01-03',0.7792986),
(2,1,N'2025-01-06',0.75460328),
(2,1,N'2025-01-07',0.6675722),
(2,1,N'2025-01-08',0.5395136),
(2,1,N'2025-01-09',0.4017807),
(2,1,N'2025-01-10',0.2880953),
(2,1,N'2025-01-13',0.22629157),
(2,1,N'2025-01-14',0.2315012),
(2,1,N'2025-01-15',0.30244871),
(2,1,N'2025-01-16',0.42176366),
(2,1,N'2025-01-17',0.5602336),
(2,1,N'2025-01-20',0.68395625),
(2,1,N'2025-01-21',0.76263999),
(2,1,N'2025-01-22',0.77702031),
(2,1,N'2025-01-23',0.72357639),
(1,2,N'2025-01-02',0.5),
(1,2,N'2025-01-03',0.5),
(1,2,N'2025-01-06',0.5),
(1,2,N'2025-01-07',0.5),
(1,2,N'2025-01-08',0.5),
(1,2,N'2025-01-09',0.5),
(1,2,N'2025-01-10',0.5),
(1,2,N'2025-01-13',0.5),
(1,2,N'2025-01-14',0.5),
(1,2,N'2025-01-15',0.5),
(1,2,N'2025-01-16',0.5),
(1,2,N'2025-01-17',0.5),
(1,2,N'2025-01-20',0.5),
(1,2,N'2025-01-21',0.5),
(1,2,N'2025-01-22',0.5),
(1,2,N'2025-01-23',0.5),
(2,2,N'2025-01-02',0.75460328),
(2,2,N'2025-01-03',0.6675722),
(2,2,N'2025-01-06',0.5395136),
(2,2,N'2025-01-07',0.4017807),
(2,2,N'2025-01-08',0.2880953),
(2,2,N'2025-01-09',0.22629157),
(2,2,N'2025-01-10',0.2315012),
(2,2,N'2025-01-13',0.30244871),
(2,2,N'2025-01-14',0.42176366),
(2,2,N'2025-01-15',0.5602336),
(2,2,N'2025-01-16',0.68395625),
(2,2,N'2025-01-17',0.76263999),
(2,2,N'2025-01-20',0.77702031),
(2,2,N'2025-01-21',0.72357639),
(2,2,N'2025-01-22',0.61539318),
(2,2,N'2025-01-23',0.47895769),
(1,3,N'2025-01-02',0.5),
(1,3,N'2025-01-03',0.5),
(1,3,N'2025-01-06',0.5),
(1,3,N'2025-01-07',0.5),
(1,3,N'2025-01-08',0.5),
(1,3,N'2025-01-09',0.5),
(1,3,N'2025-01-10',0.5),
(1,3,N'2025-01-13',0.5),
(1,3,N'2025-01-14',0.5),
(1,3,N'2025-01-15',0.5),
(1,3,N'2025-01-16',0.5),
(1,3,N'2025-01-17',0.5),
(1,3,N'2025-01-20',0.5),
(1,3,N'2025-01-21',0.5),
(1,3,N'2025-01-22',0.5),
(1,3,N'2025-01-23',0.5),
(2,3,N'2025-01-02',0.5395136),
(2,3,N'2025-01-03',0.4017807),
(2,3,N'2025-01-06',0.2880953),
(2,3,N'2025-01-07',0.22629157),
(2,3,N'2025-01-08',0.2315012),
(2,3,N'2025-01-09',0.30244871),
(2,3,N'2025-01-10',0.42176366),
(2,3,N'2025-01-13',0.5602336),
(2,3,N'2025-01-14',0.68395625),
(2,3,N'2025-01-15',0.76263999),
(2,3,N'2025-01-16',0.77702031),
(2,3,N'2025-01-17',0.72357639),
(2,3,N'2025-01-20',0.61539318),
(2,3,N'2025-01-21',0.47895769),
(2,3,N'2025-01-22',0.34767409),
(2,3,N'2025-01-23',0.25368519),
(1,4,N'2025-01-02',0.5),
(1,4,N'2025-01-03',0.5),
(1,4,N'2025-01-06',0.5),
(1,4,N'2025-01-07',0.5),
(1,4,N'2025-01-08',0.5),
(1,4,N'2025-01-09',0.5),
(1,4,N'2025-01-10',0.5),
(1,4,N'2025-01-13',0.5),
(1,4,N'2025-01-14',0.5),
(1,4,N'2025-01-15',0.5),
(1,4,N'2025-01-16',0.5),
(1,4,N'2025-01-17',0.5),
(1,4,N'2025-01-20',0.5),
(1,4,N'2025-01-21',0.5),
(1,4,N'2025-01-22',0.5),
(1,4,N'2025-01-23',0.5),
(2,4,N'2025-01-02',0.2880953),
(2,4,N'2025-01-03',0.22629157),
(2,4,N'2025-01-06',0.2315012),
(2,4,N'2025-01-07',0.30244871),
(2,4,N'2025-01-08',0.42176366),
(2,4,N'2025-01-09',0.5602336),
(2,4,N'2025-01-10',0.68395625),
(2,4,N'2025-01-13',0.76263999),
(2,4,N'2025-01-14',0.77702031),
(2,4,N'2025-01-15',0.72357639),
(2,4,N'2025-01-16',0.61539318),
(2,4,N'2025-01-17',0.47895769),
(2,4,N'2025-01-20',0.34767409),
(2,4,N'2025-01-21',0.25368519),
(2,4,N'2025-01-22',0.22000274),
(2,4,N'2025-01-23',0.25487339),
(1,5,N'2025-01-02',0.5),
(1,5,N'2025-01-03',0.5),
(1,5,N'2025-01-06',0.5),
(1,5,N'2025-01-07',0.5),
(1,5,N'2025-01-08',0.5),
(1,5,N'2025-01-09',0.5),
(1,5,N'2025-01-10',0.5),
(1,5,N'2025-01-13',0.5),
(1,5,N'2025-01-14',0.5),
(1,5,N'2025-01-15',0.5),
(1,5,N'2025-01-16',0.5),
(1,5,N'2025-01-17',0.5),
(1,5,N'2025-01-20',0.5),
(1,5,N'2025-01-21',0.5),
(1,5,N'2025-01-22',0.5),
(1,5,N'2025-01-23',0.5),
(2,5,N'2025-01-02',0.2315012),
(2,5,N'2025-01-03',0.30244871),
(2,5,N'2025-01-06',0.42176366),
(2,5,N'2025-01-07',0.5602336),
(2,5,N'2025-01-08',0.68395625),
(2,5,N'2025-01-09',0.76263999)
) v([RunId],[StockId],[OriginDate],[ProbabilityPositive]) WHERE NOT EXISTS(SELECT 1 FROM dbo.[Prediction] d WITH(UPDLOCK,HOLDLOCK) WHERE d.[RunId]=v.[RunId] AND d.[StockId]=v.[StockId] AND d.[OriginDate]=v.[OriginDate]);
 SET @Added=@Added+@@ROWCOUNT;
 IF EXISTS(SELECT 1 FROM dbo.[Prediction] d JOIN (VALUES
(2,5,N'2025-01-10',0.77702031),
(2,5,N'2025-01-13',0.72357639),
(2,5,N'2025-01-14',0.61539318),
(2,5,N'2025-01-15',0.47895769),
(2,5,N'2025-01-16',0.34767409),
(2,5,N'2025-01-17',0.25368519),
(2,5,N'2025-01-20',0.22000274),
(2,5,N'2025-01-21',0.25487339),
(2,5,N'2025-01-22',0.34975958),
(2,5,N'2025-01-23',0.48142987),
(1,6,N'2025-01-02',0.5),
(1,6,N'2025-01-03',0.5),
(1,6,N'2025-01-06',0.5),
(1,6,N'2025-01-07',0.5),
(1,6,N'2025-01-08',0.5),
(1,6,N'2025-01-09',0.5),
(1,6,N'2025-01-10',0.5),
(1,6,N'2025-01-13',0.5),
(1,6,N'2025-01-14',0.5),
(1,6,N'2025-01-15',0.5),
(1,6,N'2025-01-16',0.5),
(1,6,N'2025-01-17',0.5),
(1,6,N'2025-01-20',0.5),
(1,6,N'2025-01-21',0.5),
(1,6,N'2025-01-22',0.5),
(1,6,N'2025-01-23',0.5),
(2,6,N'2025-01-02',0.42176366),
(2,6,N'2025-01-03',0.5602336),
(2,6,N'2025-01-06',0.68395625),
(2,6,N'2025-01-07',0.76263999),
(2,6,N'2025-01-08',0.77702031),
(2,6,N'2025-01-09',0.72357639),
(2,6,N'2025-01-10',0.61539318),
(2,6,N'2025-01-13',0.47895769),
(2,6,N'2025-01-14',0.34767409),
(2,6,N'2025-01-15',0.25368519),
(2,6,N'2025-01-16',0.22000274),
(2,6,N'2025-01-17',0.25487339),
(2,6,N'2025-01-20',0.34975958),
(2,6,N'2025-01-21',0.48142987),
(2,6,N'2025-01-22',0.61764677),
(2,6,N'2025-01-23',0.72505964),
(1,7,N'2025-01-02',0.5),
(1,7,N'2025-01-03',0.5),
(1,7,N'2025-01-06',0.5),
(1,7,N'2025-01-07',0.5),
(1,7,N'2025-01-08',0.5),
(1,7,N'2025-01-09',0.5),
(1,7,N'2025-01-10',0.5),
(1,7,N'2025-01-13',0.5),
(1,7,N'2025-01-14',0.5),
(1,7,N'2025-01-15',0.5),
(1,7,N'2025-01-16',0.5),
(1,7,N'2025-01-17',0.5),
(1,7,N'2025-01-20',0.5),
(1,7,N'2025-01-21',0.5),
(1,7,N'2025-01-22',0.5),
(1,7,N'2025-01-23',0.5),
(2,7,N'2025-01-02',0.68395625),
(2,7,N'2025-01-03',0.76263999),
(2,7,N'2025-01-06',0.77702031),
(2,7,N'2025-01-07',0.72357639),
(2,7,N'2025-01-08',0.61539318),
(2,7,N'2025-01-09',0.47895769),
(2,7,N'2025-01-10',0.34767409),
(2,7,N'2025-01-13',0.25368519),
(2,7,N'2025-01-14',0.22000274),
(2,7,N'2025-01-15',0.25487339),
(2,7,N'2025-01-16',0.34975958),
(2,7,N'2025-01-17',0.48142987),
(2,7,N'2025-01-20',0.61764677),
(2,7,N'2025-01-21',0.72505964),
(2,7,N'2025-01-22',0.77737006),
(2,7,N'2025-01-23',0.76177062),
(1,8,N'2025-01-02',0.5),
(1,8,N'2025-01-03',0.5),
(1,8,N'2025-01-06',0.5),
(1,8,N'2025-01-07',0.5),
(1,8,N'2025-01-08',0.5),
(1,8,N'2025-01-09',0.5),
(1,8,N'2025-01-10',0.5),
(1,8,N'2025-01-13',0.5),
(1,8,N'2025-01-14',0.5),
(1,8,N'2025-01-15',0.5),
(1,8,N'2025-01-16',0.5),
(1,8,N'2025-01-17',0.5),
(1,8,N'2025-01-20',0.5),
(1,8,N'2025-01-21',0.5),
(1,8,N'2025-01-22',0.5),
(1,8,N'2025-01-23',0.5),
(2,8,N'2025-01-02',0.77702031),
(2,8,N'2025-01-03',0.72357639),
(2,8,N'2025-01-06',0.61539318),
(2,8,N'2025-01-07',0.47895769),
(2,8,N'2025-01-08',0.34767409),
(2,8,N'2025-01-09',0.25368519),
(2,8,N'2025-01-10',0.22000274),
(2,8,N'2025-01-13',0.25487339),
(2,8,N'2025-01-14',0.34975958),
(2,8,N'2025-01-15',0.48142987),
(2,8,N'2025-01-16',0.61764677),
(2,8,N'2025-01-17',0.72505964),
(2,8,N'2025-01-20',0.77737006),
(2,8,N'2025-01-21',0.76177062),
(2,8,N'2025-01-22',0.6820806),
(2,8,N'2025-01-23',0.55781089),
(1,1,N'2025-02-17',0.55),
(2,1,N'2025-02-17',0.55),
(3,1,N'2025-01-02',0),
(3,2,N'2025-01-02',1),
(3,3,N'2025-01-02',0.5),
(3,4,N'2025-01-02',0.46689202),
(3,5,N'2025-01-02',0.54080777),
(3,6,N'2025-01-02',0.48836100),
(3,7,N'2025-01-02',0.91817257),
(3,1,N'2025-01-03',0.72256651),
(3,2,N'2025-01-03',0.46503583),
(3,3,N'2025-01-03',0.43036032),
(3,4,N'2025-01-03',0.06446964),
(3,5,N'2025-01-03',0.70362301),
(3,6,N'2025-01-03',0.56608797),
(3,7,N'2025-01-03',0.90541662),
(3,1,N'2025-01-06',0.36767824),
(3,2,N'2025-01-06',0.16942850),
(3,3,N'2025-01-06',0.48873612),
(3,4,N'2025-01-06',0.47768150),
(3,5,N'2025-01-06',0.77400590),
(3,6,N'2025-01-06',0.81765900),
(3,7,N'2025-01-06',0.59146502),
(3,1,N'2025-01-07',0.82014175),
(3,2,N'2025-01-07',0.88371717),
(3,3,N'2025-01-07',0.89375053),
(3,4,N'2025-01-07',0.26233162),
(3,5,N'2025-01-07',0.42117635),
(3,6,N'2025-01-07',0.10781996),
(3,7,N'2025-01-07',0.09365555),
(3,1,N'2025-01-08',0.47830239),
(3,2,N'2025-01-08',0.46604556),
(3,3,N'2025-01-08',0.93598669),
(3,4,N'2025-01-08',0.35870835),
(3,5,N'2025-01-08',0.20079514),
(3,6,N'2025-01-08',0.25751697),
(3,7,N'2025-01-08',0.41941776),
(3,1,N'2025-01-09',0.12059458),
(3,2,N'2025-01-09',0.20752303),
(3,3,N'2025-01-09',0.81293306),
(3,4,N'2025-01-09',0.17697828),
(3,5,N'2025-01-09',0.47709885),
(3,6,N'2025-01-09',0.86798720),
(3,7,N'2025-01-09',0.36533696)
) v([RunId],[StockId],[OriginDate],[ProbabilityPositive]) ON d.[RunId]=v.[RunId] AND d.[StockId]=v.[StockId] AND d.[OriginDate]=v.[OriginDate] WHERE EXISTS(SELECT d.[RunId],d.[StockId],d.[OriginDate],d.[ProbabilityPositive] EXCEPT SELECT v.[RunId],v.[StockId],v.[OriginDate],v.[ProbabilityPositive])) THROW 51100,N'Import conflict: Prediction',1;
 INSERT dbo.[Prediction]([RunId],[StockId],[OriginDate],[ProbabilityPositive]) SELECT v.[RunId],v.[StockId],v.[OriginDate],v.[ProbabilityPositive] FROM (VALUES
(2,5,N'2025-01-10',0.77702031),
(2,5,N'2025-01-13',0.72357639),
(2,5,N'2025-01-14',0.61539318),
(2,5,N'2025-01-15',0.47895769),
(2,5,N'2025-01-16',0.34767409),
(2,5,N'2025-01-17',0.25368519),
(2,5,N'2025-01-20',0.22000274),
(2,5,N'2025-01-21',0.25487339),
(2,5,N'2025-01-22',0.34975958),
(2,5,N'2025-01-23',0.48142987),
(1,6,N'2025-01-02',0.5),
(1,6,N'2025-01-03',0.5),
(1,6,N'2025-01-06',0.5),
(1,6,N'2025-01-07',0.5),
(1,6,N'2025-01-08',0.5),
(1,6,N'2025-01-09',0.5),
(1,6,N'2025-01-10',0.5),
(1,6,N'2025-01-13',0.5),
(1,6,N'2025-01-14',0.5),
(1,6,N'2025-01-15',0.5),
(1,6,N'2025-01-16',0.5),
(1,6,N'2025-01-17',0.5),
(1,6,N'2025-01-20',0.5),
(1,6,N'2025-01-21',0.5),
(1,6,N'2025-01-22',0.5),
(1,6,N'2025-01-23',0.5),
(2,6,N'2025-01-02',0.42176366),
(2,6,N'2025-01-03',0.5602336),
(2,6,N'2025-01-06',0.68395625),
(2,6,N'2025-01-07',0.76263999),
(2,6,N'2025-01-08',0.77702031),
(2,6,N'2025-01-09',0.72357639),
(2,6,N'2025-01-10',0.61539318),
(2,6,N'2025-01-13',0.47895769),
(2,6,N'2025-01-14',0.34767409),
(2,6,N'2025-01-15',0.25368519),
(2,6,N'2025-01-16',0.22000274),
(2,6,N'2025-01-17',0.25487339),
(2,6,N'2025-01-20',0.34975958),
(2,6,N'2025-01-21',0.48142987),
(2,6,N'2025-01-22',0.61764677),
(2,6,N'2025-01-23',0.72505964),
(1,7,N'2025-01-02',0.5),
(1,7,N'2025-01-03',0.5),
(1,7,N'2025-01-06',0.5),
(1,7,N'2025-01-07',0.5),
(1,7,N'2025-01-08',0.5),
(1,7,N'2025-01-09',0.5),
(1,7,N'2025-01-10',0.5),
(1,7,N'2025-01-13',0.5),
(1,7,N'2025-01-14',0.5),
(1,7,N'2025-01-15',0.5),
(1,7,N'2025-01-16',0.5),
(1,7,N'2025-01-17',0.5),
(1,7,N'2025-01-20',0.5),
(1,7,N'2025-01-21',0.5),
(1,7,N'2025-01-22',0.5),
(1,7,N'2025-01-23',0.5),
(2,7,N'2025-01-02',0.68395625),
(2,7,N'2025-01-03',0.76263999),
(2,7,N'2025-01-06',0.77702031),
(2,7,N'2025-01-07',0.72357639),
(2,7,N'2025-01-08',0.61539318),
(2,7,N'2025-01-09',0.47895769),
(2,7,N'2025-01-10',0.34767409),
(2,7,N'2025-01-13',0.25368519),
(2,7,N'2025-01-14',0.22000274),
(2,7,N'2025-01-15',0.25487339),
(2,7,N'2025-01-16',0.34975958),
(2,7,N'2025-01-17',0.48142987),
(2,7,N'2025-01-20',0.61764677),
(2,7,N'2025-01-21',0.72505964),
(2,7,N'2025-01-22',0.77737006),
(2,7,N'2025-01-23',0.76177062),
(1,8,N'2025-01-02',0.5),
(1,8,N'2025-01-03',0.5),
(1,8,N'2025-01-06',0.5),
(1,8,N'2025-01-07',0.5),
(1,8,N'2025-01-08',0.5),
(1,8,N'2025-01-09',0.5),
(1,8,N'2025-01-10',0.5),
(1,8,N'2025-01-13',0.5),
(1,8,N'2025-01-14',0.5),
(1,8,N'2025-01-15',0.5),
(1,8,N'2025-01-16',0.5),
(1,8,N'2025-01-17',0.5),
(1,8,N'2025-01-20',0.5),
(1,8,N'2025-01-21',0.5),
(1,8,N'2025-01-22',0.5),
(1,8,N'2025-01-23',0.5),
(2,8,N'2025-01-02',0.77702031),
(2,8,N'2025-01-03',0.72357639),
(2,8,N'2025-01-06',0.61539318),
(2,8,N'2025-01-07',0.47895769),
(2,8,N'2025-01-08',0.34767409),
(2,8,N'2025-01-09',0.25368519),
(2,8,N'2025-01-10',0.22000274),
(2,8,N'2025-01-13',0.25487339),
(2,8,N'2025-01-14',0.34975958),
(2,8,N'2025-01-15',0.48142987),
(2,8,N'2025-01-16',0.61764677),
(2,8,N'2025-01-17',0.72505964),
(2,8,N'2025-01-20',0.77737006),
(2,8,N'2025-01-21',0.76177062),
(2,8,N'2025-01-22',0.6820806),
(2,8,N'2025-01-23',0.55781089),
(1,1,N'2025-02-17',0.55),
(2,1,N'2025-02-17',0.55),
(3,1,N'2025-01-02',0),
(3,2,N'2025-01-02',1),
(3,3,N'2025-01-02',0.5),
(3,4,N'2025-01-02',0.46689202),
(3,5,N'2025-01-02',0.54080777),
(3,6,N'2025-01-02',0.48836100),
(3,7,N'2025-01-02',0.91817257),
(3,1,N'2025-01-03',0.72256651),
(3,2,N'2025-01-03',0.46503583),
(3,3,N'2025-01-03',0.43036032),
(3,4,N'2025-01-03',0.06446964),
(3,5,N'2025-01-03',0.70362301),
(3,6,N'2025-01-03',0.56608797),
(3,7,N'2025-01-03',0.90541662),
(3,1,N'2025-01-06',0.36767824),
(3,2,N'2025-01-06',0.16942850),
(3,3,N'2025-01-06',0.48873612),
(3,4,N'2025-01-06',0.47768150),
(3,5,N'2025-01-06',0.77400590),
(3,6,N'2025-01-06',0.81765900),
(3,7,N'2025-01-06',0.59146502),
(3,1,N'2025-01-07',0.82014175),
(3,2,N'2025-01-07',0.88371717),
(3,3,N'2025-01-07',0.89375053),
(3,4,N'2025-01-07',0.26233162),
(3,5,N'2025-01-07',0.42117635),
(3,6,N'2025-01-07',0.10781996),
(3,7,N'2025-01-07',0.09365555),
(3,1,N'2025-01-08',0.47830239),
(3,2,N'2025-01-08',0.46604556),
(3,3,N'2025-01-08',0.93598669),
(3,4,N'2025-01-08',0.35870835),
(3,5,N'2025-01-08',0.20079514),
(3,6,N'2025-01-08',0.25751697),
(3,7,N'2025-01-08',0.41941776),
(3,1,N'2025-01-09',0.12059458),
(3,2,N'2025-01-09',0.20752303),
(3,3,N'2025-01-09',0.81293306),
(3,4,N'2025-01-09',0.17697828),
(3,5,N'2025-01-09',0.47709885),
(3,6,N'2025-01-09',0.86798720),
(3,7,N'2025-01-09',0.36533696)
) v([RunId],[StockId],[OriginDate],[ProbabilityPositive]) WHERE NOT EXISTS(SELECT 1 FROM dbo.[Prediction] d WITH(UPDLOCK,HOLDLOCK) WHERE d.[RunId]=v.[RunId] AND d.[StockId]=v.[StockId] AND d.[OriginDate]=v.[OriginDate]);
 SET @Added=@Added+@@ROWCOUNT;
 IF EXISTS(SELECT 1 FROM dbo.[Prediction] d JOIN (VALUES
(3,1,N'2025-01-10',0.15407439),
(3,2,N'2025-01-10',0.83210619),
(3,3,N'2025-01-10',0.32155581),
(3,4,N'2025-01-10',0.30434665),
(3,5,N'2025-01-10',0.35416308),
(3,6,N'2025-01-10',0.37575416),
(3,7,N'2025-01-10',0.64873083),
(3,1,N'2025-01-13',0.93882885),
(3,2,N'2025-01-13',0.65381956),
(3,3,N'2025-01-13',0.12491921),
(3,4,N'2025-01-13',0.84547566),
(3,5,N'2025-01-13',0.21821498),
(3,6,N'2025-01-13',0.76353508),
(3,7,N'2025-01-13',0.74779715),
(3,1,N'2025-01-14',0.71087077),
(3,2,N'2025-01-14',0.20050918),
(3,3,N'2025-01-14',0.55988278),
(3,4,N'2025-01-14',0.19815971),
(3,5,N'2025-01-14',0.72803698),
(3,6,N'2025-01-14',0.17940831),
(3,7,N'2025-01-14',0.53497819),
(3,1,N'2025-01-15',0.81848793),
(3,2,N'2025-01-15',0.76951712),
(3,3,N'2025-01-15',0.13973578),
(3,4,N'2025-01-15',0.54916815),
(3,5,N'2025-01-15',0.68204730),
(3,6,N'2025-01-15',0.46282368),
(3,7,N'2025-01-15',0.15380113),
(3,1,N'2025-01-16',0.87274960),
(3,2,N'2025-01-16',0.36934470),
(3,3,N'2025-01-16',0.84199958),
(3,4,N'2025-01-16',0.27315988),
(3,5,N'2025-01-16',0.55146955),
(3,6,N'2025-01-16',0.15486696),
(3,7,N'2025-01-16',0.80405539),
(3,1,N'2025-01-17',0.29776361),
(3,2,N'2025-01-17',0.66471301),
(3,3,N'2025-01-17',0.83326885),
(3,4,N'2025-01-17',0.09291750),
(3,5,N'2025-01-17',0.15831062),
(3,6,N'2025-01-17',0.64327613),
(3,7,N'2025-01-17',0.21068652),
(3,1,N'2025-01-20',0.11093332),
(3,2,N'2025-01-20',0.54968119),
(3,3,N'2025-01-20',0.40514281),
(3,4,N'2025-01-20',0.48999040),
(3,6,N'2025-01-20',0.08135352),
(3,7,N'2025-01-20',0.27796789),
(3,1,N'2025-01-21',0.63803928),
(3,2,N'2025-01-21',0.17983936),
(3,3,N'2025-01-21',0.60492993),
(3,4,N'2025-01-21',0.30297737),
(3,6,N'2025-01-21',0.32382097),
(3,7,N'2025-01-21',0.41013884),
(3,1,N'2025-01-22',0.86466841),
(3,2,N'2025-01-22',0.45541290),
(3,3,N'2025-01-22',0.62783166),
(3,4,N'2025-01-22',0.66197420),
(3,6,N'2025-01-22',0.90657004),
(3,7,N'2025-01-22',0.22566165),
(3,1,N'2025-01-23',0.36113431),
(3,2,N'2025-01-23',0.81027222),
(3,3,N'2025-01-23',0.67867681),
(3,4,N'2025-01-23',0.54935622),
(3,6,N'2025-01-23',0.94008234),
(3,7,N'2025-01-23',0.86538244),
(3,1,N'2025-02-17',0.18072258),
(3,2,N'2025-02-17',0.92775562),
(3,3,N'2025-02-17',0.52532109),
(3,4,N'2025-02-17',0.92053610),
(3,5,N'2025-02-17',0.46819774),
(3,6,N'2025-02-17',0.89413612),
(3,8,N'2025-02-17',0.83438001),
(4,1,N'2025-01-02',0.22993679),
(4,2,N'2025-01-02',0.62834854),
(4,3,N'2025-01-02',0.12340946),
(4,4,N'2025-01-02',0.41890308),
(4,5,N'2025-01-02',0.29732992),
(4,6,N'2025-01-02',0.86869154),
(4,7,N'2025-01-02',0.29566846),
(4,1,N'2025-01-03',0.79779165),
(4,2,N'2025-01-03',0.64437041),
(4,3,N'2025-01-03',0.24336639),
(4,4,N'2025-01-03',0.90520934),
(4,6,N'2025-01-03',0.60981547),
(4,7,N'2025-01-03',0.12465216),
(4,1,N'2025-01-06',0.33618927),
(4,2,N'2025-01-06',0.15584891),
(4,3,N'2025-01-06',0.53399366),
(4,4,N'2025-01-06',0.48602325),
(4,5,N'2025-01-06',0.22966816),
(4,6,N'2025-01-06',0.13316022),
(4,7,N'2025-01-06',0.49069424),
(4,1,N'2025-01-07',0.80287565),
(4,2,N'2025-01-07',0.78936497),
(4,3,N'2025-01-07',0.50023234),
(4,4,N'2025-01-07',0.48301778),
(4,5,N'2025-01-07',0.16123554),
(4,6,N'2025-01-07',0.45883996),
(4,7,N'2025-01-07',0.71845928),
(4,1,N'2025-01-08',0.61534113),
(4,2,N'2025-01-08',0.61824983),
(4,3,N'2025-01-08',0.23276839),
(4,4,N'2025-01-08',0.64546962),
(4,5,N'2025-01-08',0.17065491),
(4,6,N'2025-01-08',0.55970661),
(4,7,N'2025-01-08',0.10437078),
(4,1,N'2025-01-09',0.53759069),
(4,3,N'2025-01-09',0.47649821),
(4,4,N'2025-01-09',0.63445985),
(4,5,N'2025-01-09',0.47140967),
(4,6,N'2025-01-09',0.56201516),
(4,1,N'2025-01-10',0.78083583),
(4,2,N'2025-01-10',0.53598533),
(4,3,N'2025-01-10',0.31746158),
(4,4,N'2025-01-10',0.44455831),
(4,5,N'2025-01-10',0.25686582),
(4,6,N'2025-01-10',0.21243508),
(4,1,N'2025-01-13',0.64536779),
(4,2,N'2025-01-13',0.60199158),
(4,3,N'2025-01-13',0.86503246),
(4,4,N'2025-01-13',0.50529098),
(4,5,N'2025-01-13',0.75195205),
(4,6,N'2025-01-13',0.24879187),
(4,7,N'2025-01-13',0.91823441),
(4,1,N'2025-01-14',0.49128067),
(4,2,N'2025-01-14',0.07204426),
(4,3,N'2025-01-14',0.15001521),
(4,4,N'2025-01-14',0.90716939),
(4,5,N'2025-01-14',0.44695437),
(4,6,N'2025-01-14',0.49570347),
(4,7,N'2025-01-14',0.70846112),
(4,1,N'2025-01-15',0.48882054),
(4,2,N'2025-01-15',0.37503707),
(4,3,N'2025-01-15',0.16438375),
(4,5,N'2025-01-15',0.91597837),
(4,6,N'2025-01-15',0.79552602),
(4,7,N'2025-01-15',0.26280673),
(4,1,N'2025-01-16',0.41680713),
(4,2,N'2025-01-16',0.41616406),
(4,3,N'2025-01-16',0.76231615),
(4,4,N'2025-01-16',0.77268134),
(4,5,N'2025-01-16',0.45149941),
(4,6,N'2025-01-16',0.72857722),
(4,7,N'2025-01-16',0.94746164),
(4,1,N'2025-01-17',0.90044072),
(4,2,N'2025-01-17',0.25775143),
(4,3,N'2025-01-17',0.37854809),
(4,4,N'2025-01-17',0.42460215),
(4,5,N'2025-01-17',0.49475311)
) v([RunId],[StockId],[OriginDate],[ProbabilityPositive]) ON d.[RunId]=v.[RunId] AND d.[StockId]=v.[StockId] AND d.[OriginDate]=v.[OriginDate] WHERE EXISTS(SELECT d.[RunId],d.[StockId],d.[OriginDate],d.[ProbabilityPositive] EXCEPT SELECT v.[RunId],v.[StockId],v.[OriginDate],v.[ProbabilityPositive])) THROW 51100,N'Import conflict: Prediction',1;
 INSERT dbo.[Prediction]([RunId],[StockId],[OriginDate],[ProbabilityPositive]) SELECT v.[RunId],v.[StockId],v.[OriginDate],v.[ProbabilityPositive] FROM (VALUES
(3,1,N'2025-01-10',0.15407439),
(3,2,N'2025-01-10',0.83210619),
(3,3,N'2025-01-10',0.32155581),
(3,4,N'2025-01-10',0.30434665),
(3,5,N'2025-01-10',0.35416308),
(3,6,N'2025-01-10',0.37575416),
(3,7,N'2025-01-10',0.64873083),
(3,1,N'2025-01-13',0.93882885),
(3,2,N'2025-01-13',0.65381956),
(3,3,N'2025-01-13',0.12491921),
(3,4,N'2025-01-13',0.84547566),
(3,5,N'2025-01-13',0.21821498),
(3,6,N'2025-01-13',0.76353508),
(3,7,N'2025-01-13',0.74779715),
(3,1,N'2025-01-14',0.71087077),
(3,2,N'2025-01-14',0.20050918),
(3,3,N'2025-01-14',0.55988278),
(3,4,N'2025-01-14',0.19815971),
(3,5,N'2025-01-14',0.72803698),
(3,6,N'2025-01-14',0.17940831),
(3,7,N'2025-01-14',0.53497819),
(3,1,N'2025-01-15',0.81848793),
(3,2,N'2025-01-15',0.76951712),
(3,3,N'2025-01-15',0.13973578),
(3,4,N'2025-01-15',0.54916815),
(3,5,N'2025-01-15',0.68204730),
(3,6,N'2025-01-15',0.46282368),
(3,7,N'2025-01-15',0.15380113),
(3,1,N'2025-01-16',0.87274960),
(3,2,N'2025-01-16',0.36934470),
(3,3,N'2025-01-16',0.84199958),
(3,4,N'2025-01-16',0.27315988),
(3,5,N'2025-01-16',0.55146955),
(3,6,N'2025-01-16',0.15486696),
(3,7,N'2025-01-16',0.80405539),
(3,1,N'2025-01-17',0.29776361),
(3,2,N'2025-01-17',0.66471301),
(3,3,N'2025-01-17',0.83326885),
(3,4,N'2025-01-17',0.09291750),
(3,5,N'2025-01-17',0.15831062),
(3,6,N'2025-01-17',0.64327613),
(3,7,N'2025-01-17',0.21068652),
(3,1,N'2025-01-20',0.11093332),
(3,2,N'2025-01-20',0.54968119),
(3,3,N'2025-01-20',0.40514281),
(3,4,N'2025-01-20',0.48999040),
(3,6,N'2025-01-20',0.08135352),
(3,7,N'2025-01-20',0.27796789),
(3,1,N'2025-01-21',0.63803928),
(3,2,N'2025-01-21',0.17983936),
(3,3,N'2025-01-21',0.60492993),
(3,4,N'2025-01-21',0.30297737),
(3,6,N'2025-01-21',0.32382097),
(3,7,N'2025-01-21',0.41013884),
(3,1,N'2025-01-22',0.86466841),
(3,2,N'2025-01-22',0.45541290),
(3,3,N'2025-01-22',0.62783166),
(3,4,N'2025-01-22',0.66197420),
(3,6,N'2025-01-22',0.90657004),
(3,7,N'2025-01-22',0.22566165),
(3,1,N'2025-01-23',0.36113431),
(3,2,N'2025-01-23',0.81027222),
(3,3,N'2025-01-23',0.67867681),
(3,4,N'2025-01-23',0.54935622),
(3,6,N'2025-01-23',0.94008234),
(3,7,N'2025-01-23',0.86538244),
(3,1,N'2025-02-17',0.18072258),
(3,2,N'2025-02-17',0.92775562),
(3,3,N'2025-02-17',0.52532109),
(3,4,N'2025-02-17',0.92053610),
(3,5,N'2025-02-17',0.46819774),
(3,6,N'2025-02-17',0.89413612),
(3,8,N'2025-02-17',0.83438001),
(4,1,N'2025-01-02',0.22993679),
(4,2,N'2025-01-02',0.62834854),
(4,3,N'2025-01-02',0.12340946),
(4,4,N'2025-01-02',0.41890308),
(4,5,N'2025-01-02',0.29732992),
(4,6,N'2025-01-02',0.86869154),
(4,7,N'2025-01-02',0.29566846),
(4,1,N'2025-01-03',0.79779165),
(4,2,N'2025-01-03',0.64437041),
(4,3,N'2025-01-03',0.24336639),
(4,4,N'2025-01-03',0.90520934),
(4,6,N'2025-01-03',0.60981547),
(4,7,N'2025-01-03',0.12465216),
(4,1,N'2025-01-06',0.33618927),
(4,2,N'2025-01-06',0.15584891),
(4,3,N'2025-01-06',0.53399366),
(4,4,N'2025-01-06',0.48602325),
(4,5,N'2025-01-06',0.22966816),
(4,6,N'2025-01-06',0.13316022),
(4,7,N'2025-01-06',0.49069424),
(4,1,N'2025-01-07',0.80287565),
(4,2,N'2025-01-07',0.78936497),
(4,3,N'2025-01-07',0.50023234),
(4,4,N'2025-01-07',0.48301778),
(4,5,N'2025-01-07',0.16123554),
(4,6,N'2025-01-07',0.45883996),
(4,7,N'2025-01-07',0.71845928),
(4,1,N'2025-01-08',0.61534113),
(4,2,N'2025-01-08',0.61824983),
(4,3,N'2025-01-08',0.23276839),
(4,4,N'2025-01-08',0.64546962),
(4,5,N'2025-01-08',0.17065491),
(4,6,N'2025-01-08',0.55970661),
(4,7,N'2025-01-08',0.10437078),
(4,1,N'2025-01-09',0.53759069),
(4,3,N'2025-01-09',0.47649821),
(4,4,N'2025-01-09',0.63445985),
(4,5,N'2025-01-09',0.47140967),
(4,6,N'2025-01-09',0.56201516),
(4,1,N'2025-01-10',0.78083583),
(4,2,N'2025-01-10',0.53598533),
(4,3,N'2025-01-10',0.31746158),
(4,4,N'2025-01-10',0.44455831),
(4,5,N'2025-01-10',0.25686582),
(4,6,N'2025-01-10',0.21243508),
(4,1,N'2025-01-13',0.64536779),
(4,2,N'2025-01-13',0.60199158),
(4,3,N'2025-01-13',0.86503246),
(4,4,N'2025-01-13',0.50529098),
(4,5,N'2025-01-13',0.75195205),
(4,6,N'2025-01-13',0.24879187),
(4,7,N'2025-01-13',0.91823441),
(4,1,N'2025-01-14',0.49128067),
(4,2,N'2025-01-14',0.07204426),
(4,3,N'2025-01-14',0.15001521),
(4,4,N'2025-01-14',0.90716939),
(4,5,N'2025-01-14',0.44695437),
(4,6,N'2025-01-14',0.49570347),
(4,7,N'2025-01-14',0.70846112),
(4,1,N'2025-01-15',0.48882054),
(4,2,N'2025-01-15',0.37503707),
(4,3,N'2025-01-15',0.16438375),
(4,5,N'2025-01-15',0.91597837),
(4,6,N'2025-01-15',0.79552602),
(4,7,N'2025-01-15',0.26280673),
(4,1,N'2025-01-16',0.41680713),
(4,2,N'2025-01-16',0.41616406),
(4,3,N'2025-01-16',0.76231615),
(4,4,N'2025-01-16',0.77268134),
(4,5,N'2025-01-16',0.45149941),
(4,6,N'2025-01-16',0.72857722),
(4,7,N'2025-01-16',0.94746164),
(4,1,N'2025-01-17',0.90044072),
(4,2,N'2025-01-17',0.25775143),
(4,3,N'2025-01-17',0.37854809),
(4,4,N'2025-01-17',0.42460215),
(4,5,N'2025-01-17',0.49475311)
) v([RunId],[StockId],[OriginDate],[ProbabilityPositive]) WHERE NOT EXISTS(SELECT 1 FROM dbo.[Prediction] d WITH(UPDLOCK,HOLDLOCK) WHERE d.[RunId]=v.[RunId] AND d.[StockId]=v.[StockId] AND d.[OriginDate]=v.[OriginDate]);
 SET @Added=@Added+@@ROWCOUNT;
 IF EXISTS(SELECT 1 FROM dbo.[Prediction] d JOIN (VALUES
(4,6,N'2025-01-17',0.47621954),
(4,7,N'2025-01-17',0.09868277),
(4,1,N'2025-01-20',0.92919991),
(4,2,N'2025-01-20',0.13634492),
(4,3,N'2025-01-20',0.24348989),
(4,6,N'2025-01-20',0.80965184),
(4,7,N'2025-01-20',0.76232257),
(4,1,N'2025-01-21',0.64276387),
(4,2,N'2025-01-21',0.21818317),
(4,3,N'2025-01-21',0.18002609),
(4,4,N'2025-01-21',0.91347094),
(4,6,N'2025-01-21',0.85063855),
(4,7,N'2025-01-21',0.24543972),
(4,1,N'2025-01-22',0.38976937),
(4,2,N'2025-01-22',0.50790418),
(4,3,N'2025-01-22',0.88128222),
(4,4,N'2025-01-22',0.80169546),
(4,6,N'2025-01-22',0.33131681),
(4,7,N'2025-01-22',0.82703314),
(4,1,N'2025-01-23',0.27778971),
(4,2,N'2025-01-23',0.49106731),
(4,3,N'2025-01-23',0.86345639),
(4,4,N'2025-01-23',0.24555459),
(4,6,N'2025-01-23',0.50654462),
(4,7,N'2025-01-23',0.39011345),
(4,1,N'2025-02-17',0.13617667),
(4,2,N'2025-02-17',0.77190713),
(4,3,N'2025-02-17',0.23385187),
(4,4,N'2025-02-17',0.55299296),
(4,5,N'2025-02-17',0.34379333),
(4,6,N'2025-02-17',0.61932046),
(4,8,N'2025-02-17',0.66138954)
) v([RunId],[StockId],[OriginDate],[ProbabilityPositive]) ON d.[RunId]=v.[RunId] AND d.[StockId]=v.[StockId] AND d.[OriginDate]=v.[OriginDate] WHERE EXISTS(SELECT d.[RunId],d.[StockId],d.[OriginDate],d.[ProbabilityPositive] EXCEPT SELECT v.[RunId],v.[StockId],v.[OriginDate],v.[ProbabilityPositive])) THROW 51100,N'Import conflict: Prediction',1;
 INSERT dbo.[Prediction]([RunId],[StockId],[OriginDate],[ProbabilityPositive]) SELECT v.[RunId],v.[StockId],v.[OriginDate],v.[ProbabilityPositive] FROM (VALUES
(4,6,N'2025-01-17',0.47621954),
(4,7,N'2025-01-17',0.09868277),
(4,1,N'2025-01-20',0.92919991),
(4,2,N'2025-01-20',0.13634492),
(4,3,N'2025-01-20',0.24348989),
(4,6,N'2025-01-20',0.80965184),
(4,7,N'2025-01-20',0.76232257),
(4,1,N'2025-01-21',0.64276387),
(4,2,N'2025-01-21',0.21818317),
(4,3,N'2025-01-21',0.18002609),
(4,4,N'2025-01-21',0.91347094),
(4,6,N'2025-01-21',0.85063855),
(4,7,N'2025-01-21',0.24543972),
(4,1,N'2025-01-22',0.38976937),
(4,2,N'2025-01-22',0.50790418),
(4,3,N'2025-01-22',0.88128222),
(4,4,N'2025-01-22',0.80169546),
(4,6,N'2025-01-22',0.33131681),
(4,7,N'2025-01-22',0.82703314),
(4,1,N'2025-01-23',0.27778971),
(4,2,N'2025-01-23',0.49106731),
(4,3,N'2025-01-23',0.86345639),
(4,4,N'2025-01-23',0.24555459),
(4,6,N'2025-01-23',0.50654462),
(4,7,N'2025-01-23',0.39011345),
(4,1,N'2025-02-17',0.13617667),
(4,2,N'2025-02-17',0.77190713),
(4,3,N'2025-02-17',0.23385187),
(4,4,N'2025-02-17',0.55299296),
(4,5,N'2025-02-17',0.34379333),
(4,6,N'2025-02-17',0.61932046),
(4,8,N'2025-02-17',0.66138954)
) v([RunId],[StockId],[OriginDate],[ProbabilityPositive]) WHERE NOT EXISTS(SELECT 1 FROM dbo.[Prediction] d WITH(UPDLOCK,HOLDLOCK) WHERE d.[RunId]=v.[RunId] AND d.[StockId]=v.[StockId] AND d.[OriginDate]=v.[OriginDate]);
 SET @Added=@Added+@@ROWCOUNT;
 PRINT N'Prediction: input 482 rows, inserted ' + CONVERT(nvarchar(20),@Added);
 UPDATE dbo.ImportBatch SET Status='CLOSED',FinishedAt=SYSUTCDATETIME() WHERE BatchId IN(1,2) AND Status='OPEN';
 COMMIT;
END TRY
BEGIN CATCH
 IF XACT_STATE()<>0 ROLLBACK;
 THROW;
END CATCH;
GO

-- FILE: 04_functions.sql
-- 04 - Functions. ONE shared evaluation definition (fn_PredictionEvaluation) feeds every metric in the system.
USE [MarketLabV2_Demo];
GO
-- Source-close return in percent. NULL for missing / non-positive prices (never 0).
-- decimal(38,8): exact for the whole decimal(19,6) price domain (V1's decimal(19,8) overflowed on extreme ratios, error 8115).
CREATE OR ALTER FUNCTION dbo.fn_CalculateReturn(@StartPrice decimal(19,6),@EndPrice decimal(19,6))
RETURNS decimal(38,8) AS
BEGIN
 RETURN CASE WHEN @StartPrice IS NULL OR @StartPrice<=0 OR @EndPrice IS NULL OR @EndPrice<=0 THEN NULL
 ELSE CONVERT(decimal(38,8),(@EndPrice-@StartPrice)/@StartPrice*100.0) END;
END;
GO
-- Three directions: negative, zero, positive. Zero matches only zero. (Illustrative; the label used by evaluation is binary, see below.)
CREATE OR ALTER FUNCTION dbo.fn_CheckPredictionDirection(@PredictedReturn decimal(38,8),@ActualReturn decimal(38,8))
RETURNS bit AS
BEGIN
 RETURN CASE WHEN @PredictedReturn IS NULL OR @ActualReturn IS NULL THEN NULL
 WHEN SIGN(@PredictedReturn)=SIGN(@ActualReturn) THEN 1 ELSE 0 END;
END;
GO
-- Members of an index on one historical date (point-in-time). No hidden "today": the date is a parameter.
CREATE OR ALTER FUNCTION dbo.fn_IndexMembersAsOf(@IndexId int,@AsOfDate date)
RETURNS TABLE AS RETURN
 SELECT m.IndexId,m.StockId,s.Ticker,m.ValidFrom,m.ValidTo,m.EvidenceNote
 FROM dbo.IndexMembership m JOIN dbo.Stock s ON s.StockId=m.StockId
 WHERE m.IndexId=@IndexId AND @AsOfDate BETWEEN m.ValidFrom AND m.ValidTo;
GO
-- THE evaluation definition. Every stored prediction appears exactly once with an explicit EvalStatus.
-- Status precedence (first that applies):
--   ASOF_MISSING         @AsOfDate is NULL (nothing can be proven mature)
--   NOT_OUT_OF_SAMPLE    OriginDate <= run ValidationEnd (should be impossible: trigger; kept as defence in depth)
--   IMMATURE             TargetDate > @AsOfDate (the outcome is not yet known at the evaluation date)
--   BEYOND_OBSERVED      TargetDate > dataset ObservedThrough (the data source has not observed that far)
--   MISSING_ORIGIN_PRICE no DailyPrice row for (dataset, stock, OriginDate)
--   MISSING_TARGET_PRICE no DailyPrice row for (dataset, stock, TargetDate)
--   ELIGIBLE             everything above satisfied -> labels and score contributions exist
-- ActualLabel = 1 iff Close(target) > Close(origin), else 0 (ties are 0, by TargetDefinition.LabelRule). It is NULL (not 0) when not ELIGIBLE.
-- PredictedLabel = 1 iff Probability >= Threshold. Log loss clips probabilities at 1e-12 so p=0 or p=1 is finite.
CREATE OR ALTER FUNCTION dbo.fn_PredictionEvaluation(@AsOfDate date)
RETURNS TABLE AS RETURN
 SELECT p.RunId,r.ModelId,r.DatasetId,r.TargetId,p.StockId,p.OriginDate,f.TargetDate,t.HorizonSessions,
  p.ProbabilityPositive,r.Threshold,x.EvalStatus,
  CONVERT(bit,y.Y) AS ActualLabel,
  CONVERT(bit,CASE WHEN y.Y IS NOT NULL THEN CASE WHEN p.ProbabilityPositive>=r.Threshold THEN 1 ELSE 0 END END) AS PredictedLabel,
  CASE WHEN y.Y IS NOT NULL THEN dbo.fn_CalculateReturn(a.ClosePrice,z.ClosePrice) END AS ActualSourceCloseReturnPct,
  CASE WHEN y.Y IS NOT NULL THEN POWER(CONVERT(float,p.ProbabilityPositive)-y.Y,2) END AS BrierContribution,
  CASE WHEN y.Y IS NOT NULL THEN -LOG(CASE WHEN y.Y=1
        THEN CASE WHEN p.ProbabilityPositive<0.000000000001 THEN 0.000000000001 ELSE CONVERT(float,p.ProbabilityPositive) END
        ELSE CASE WHEN p.ProbabilityPositive>0.999999999999 THEN 0.000000000001 ELSE 1.0-CONVERT(float,p.ProbabilityPositive) END END) END AS LogLossContribution
 FROM dbo.Prediction p
 JOIN dbo.ModelRun r ON r.RunId=p.RunId
 JOIN dbo.ForecastOrigin f ON f.RunId=p.RunId AND f.OriginDate=p.OriginDate
 JOIN dbo.TargetDefinition t ON t.TargetId=r.TargetId
 JOIN dbo.Dataset d ON d.DatasetId=r.DatasetId
 LEFT JOIN dbo.DailyPrice a ON a.DatasetId=r.DatasetId AND a.StockId=p.StockId AND a.TradeDate=p.OriginDate
 LEFT JOIN dbo.DailyPrice z ON z.DatasetId=r.DatasetId AND z.StockId=p.StockId AND z.TradeDate=f.TargetDate
 CROSS APPLY (SELECT CASE
   WHEN @AsOfDate IS NULL THEN 'ASOF_MISSING'
   WHEN p.OriginDate<=r.ValidationEnd THEN 'NOT_OUT_OF_SAMPLE'
   WHEN f.TargetDate>@AsOfDate THEN 'IMMATURE'
   WHEN f.TargetDate>d.ObservedThrough THEN 'BEYOND_OBSERVED'
   WHEN a.StockId IS NULL THEN 'MISSING_ORIGIN_PRICE'
   WHEN z.StockId IS NULL THEN 'MISSING_TARGET_PRICE'
   ELSE 'ELIGIBLE' END AS EvalStatus) x
 CROSS APPLY (SELECT CASE WHEN x.EvalStatus='ELIGIBLE' THEN CASE WHEN z.ClosePrice>a.ClosePrice THEN 1 ELSE 0 END END AS Y) y;
GO
-- Backward-compatible name: only the evaluable rows (same columns as V1 plus the two score contributions).
CREATE OR ALTER FUNCTION dbo.fn_EligiblePredictions(@AsOfDate date)
RETURNS TABLE AS RETURN
 SELECT e.RunId,e.ModelId,e.DatasetId,e.TargetId,e.StockId,e.OriginDate,e.TargetDate,e.HorizonSessions,e.ProbabilityPositive,e.Threshold,
  e.ActualLabel,e.PredictedLabel,e.ActualSourceCloseReturnPct,e.BrierContribution,e.LogLossContribution
 FROM dbo.fn_PredictionEvaluation(@AsOfDate) e WHERE e.EvalStatus='ELIGIBLE';
GO
-- Per-run scorecard WITH accounting. One row per run even when nothing is evaluable (metrics are then NULL, never 0).
-- @FromDate/@ToDate filter OriginDate; NULL means unbounded.
CREATE OR ALTER FUNCTION dbo.fn_ModelPerformance(@AsOfDate date,@FromDate date,@ToDate date)
RETURNS TABLE AS RETURN
 SELECT r.RunId,r.RunCode,r.ModelId,r.DatasetId,r.TargetId,t.HorizonSessions,@AsOfDate AS EvaluationAsOf,
  COUNT_BIG(e.RunId) AS StoredRows,
  SUM(CASE WHEN e.EvalStatus='ELIGIBLE' THEN 1 ELSE 0 END) AS EvaluatedRows,
  SUM(CASE WHEN e.EvalStatus<>'ELIGIBLE' THEN 1 ELSE 0 END) AS ExcludedRows,
  SUM(CASE WHEN e.EvalStatus='IMMATURE' THEN 1 ELSE 0 END) AS ImmatureRows,
  SUM(CASE WHEN e.EvalStatus='BEYOND_OBSERVED' THEN 1 ELSE 0 END) AS BeyondObservedRows,
  SUM(CASE WHEN e.EvalStatus='MISSING_ORIGIN_PRICE' THEN 1 ELSE 0 END) AS MissingOriginPriceRows,
  SUM(CASE WHEN e.EvalStatus='MISSING_TARGET_PRICE' THEN 1 ELSE 0 END) AS MissingTargetPriceRows,
  CONVERT(decimal(9,6),1.0*SUM(CASE WHEN e.EvalStatus='ELIGIBLE' THEN 1 ELSE 0 END)/NULLIF(COUNT_BIG(e.RunId),0)) AS EvaluationCoverage,
  AVG(CASE WHEN e.EvalStatus='ELIGIBLE' THEN CONVERT(decimal(19,10),CASE WHEN e.PredictedLabel=e.ActualLabel THEN 1.0 ELSE 0.0 END) END) AS Accuracy,
  AVG(e.BrierContribution) AS BrierScore,
  AVG(e.LogLossContribution) AS NaturalLogLoss
 FROM dbo.ModelRun r JOIN dbo.TargetDefinition t ON t.TargetId=r.TargetId
 LEFT JOIN dbo.fn_PredictionEvaluation(@AsOfDate) e ON e.RunId=r.RunId
  AND (@FromDate IS NULL OR e.OriginDate>=@FromDate) AND (@ToDate IS NULL OR e.OriginDate<=@ToDate)
 GROUP BY r.RunId,r.RunCode,r.ModelId,r.DatasetId,r.TargetId,t.HorizonSessions;
GO

-- FILE: 05_views.sql
-- 05 - Views. No view reads the system clock: anything date-dependent is a function with an explicit @AsOfDate.
USE [MarketLabV2_Demo];
GO
-- Latest observation PER DATASET and stock (never mixes datasets / price units).
CREATE OR ALTER VIEW dbo.vw_LatestStockPrice AS
 WITH Ranked AS(SELECT p.*,ROW_NUMBER() OVER(PARTITION BY DatasetId,StockId ORDER BY TradeDate DESC) AS rn FROM dbo.DailyPrice p)
 SELECT p.DatasetId,s.StockId,s.Ticker,p.TradeDate,p.ClosePrice,p.Volume,d.PriceUnit,d.PriceBasis
 FROM Ranked p JOIN dbo.Stock s ON s.StockId=p.StockId JOIN dbo.Dataset d ON d.DatasetId=p.DatasetId WHERE rn=1;
GO
-- Observation span per dataset and stock (what was actually loaded; says nothing about what was expected).
CREATE OR ALTER VIEW dbo.vw_StudyUniverse AS
 SELECT d.DatasetId,d.DatasetCode,d.DataKind,s.StockId,s.Ticker,s.CompanyName,s.IndustryId,
 MIN(p.TradeDate) AS FirstObservedDate,MAX(p.TradeDate) AS LastObservedDate,COUNT_BIG(*) AS PriceRows
 FROM dbo.DailyPrice p JOIN dbo.Stock s ON s.StockId=p.StockId JOIN dbo.Dataset d ON d.DatasetId=p.DatasetId
 GROUP BY d.DatasetId,d.DatasetCode,d.DataKind,s.StockId,s.Ticker,s.CompanyName,s.IndustryId;
GO
-- A bounded snapshot only. Not a current or historical VN30 membership claim.
-- The synthetic demonstration has no VN30 index, so ZERO ROWS here is the correct, expected result (not an error).
CREATE OR ALTER VIEW dbo.vw_VN30SnapshotJune2026 AS
 SELECT s.StockId,s.Ticker,m.ValidFrom,m.ValidTo,m.EvidenceNote
 FROM dbo.IndexMembership m JOIN dbo.Stock s ON s.StockId=m.StockId JOIN dbo.StockIndex x ON x.IndexId=m.IndexId
 WHERE x.IndexCode='VN30' AND CONVERT(date,'20260630') BETWEEN m.ValidFrom AND m.ValidTo;
GO
-- Deterministic scorecard: maturity is bounded by each dataset's ObservedThrough, not by the system date.
-- (fn_PredictionEvaluation already excludes target dates beyond ObservedThrough, so AsOf = 9999-12-31 means "everything observed".)
CREATE OR ALTER VIEW dbo.vw_ModelPerformance AS
 SELECT p.RunId,p.RunCode,p.ModelId,p.DatasetId,p.TargetId,p.HorizonSessions,d.ObservedThrough AS EvaluationAsOf,
  p.StoredRows,p.EvaluatedRows,p.ExcludedRows,p.ImmatureRows,p.BeyondObservedRows,p.MissingOriginPriceRows,p.MissingTargetPriceRows,
  p.EvaluationCoverage,p.Accuracy,p.BrierScore,p.NaturalLogLoss
 FROM dbo.fn_ModelPerformance(CONVERT(date,'99991231'),NULL,NULL) p JOIN dbo.Dataset d ON d.DatasetId=p.DatasetId;
GO
-- Expected versus observed price rows per dataset and stock.
-- ExpectationBasis UNIVERSE_INDEX : expected = dataset trading days (<= ObservedThrough) on which the stock is a member of the dataset's
--                                   point-in-time universe index. MissingSessions are genuine gaps; ObservedOutsideWindow rows exist
--                                   but fall outside the stock's membership window (informational, not an error).
-- ExpectationBasis OBSERVED_SPAN  : no universe declared; expected = dataset trading days between the stock's first and last observation.
CREATE OR ALTER VIEW dbo.vw_DatasetCoverage AS
 WITH UniExpected AS(
  SELECT d.DatasetId,m.StockId,td.TradeDate FROM dbo.Dataset d
  JOIN dbo.TradingDay td ON td.DatasetId=d.DatasetId AND td.TradeDate<=d.ObservedThrough
  JOIN dbo.IndexMembership m ON m.IndexId=d.UniverseIndexId AND td.TradeDate BETWEEN m.ValidFrom AND m.ValidTo
  WHERE d.UniverseIndexId IS NOT NULL),
 SpanExpected AS(
  SELECT u.DatasetId,u.StockId,td.TradeDate FROM dbo.vw_StudyUniverse u JOIN dbo.Dataset d ON d.DatasetId=u.DatasetId
  JOIN dbo.TradingDay td ON td.DatasetId=u.DatasetId AND td.TradeDate BETWEEN u.FirstObservedDate AND u.LastObservedDate
  WHERE d.UniverseIndexId IS NULL),
 Expected AS(SELECT DatasetId,StockId,TradeDate,CONVERT(varchar(14),'UNIVERSE_INDEX') AS Basis FROM UniExpected
             UNION ALL SELECT DatasetId,StockId,TradeDate,'OBSERVED_SPAN' FROM SpanExpected)
 SELECT COALESCE(e.DatasetId,o.DatasetId) AS DatasetId,COALESCE(e.StockId,o.StockId) AS StockId,MAX(e.Basis) AS ExpectationBasis,
  COUNT_BIG(e.TradeDate) AS ExpectedSessions,
  SUM(CASE WHEN e.TradeDate IS NOT NULL AND o.TradeDate IS NOT NULL THEN 1 ELSE 0 END) AS ObservedExpected,
  SUM(CASE WHEN e.TradeDate IS NOT NULL AND o.TradeDate IS NULL THEN 1 ELSE 0 END) AS MissingSessions,
  SUM(CASE WHEN e.TradeDate IS NULL AND o.TradeDate IS NOT NULL THEN 1 ELSE 0 END) AS ObservedOutsideWindow,
  CONVERT(decimal(9,6),1.0*SUM(CASE WHEN e.TradeDate IS NOT NULL AND o.TradeDate IS NOT NULL THEN 1 ELSE 0 END)/NULLIF(COUNT_BIG(e.TradeDate),0)) AS CoverageRatio
 FROM Expected e
 FULL JOIN (SELECT DatasetId,StockId,TradeDate FROM dbo.DailyPrice) o ON o.DatasetId=e.DatasetId AND o.StockId=e.StockId AND o.TradeDate=e.TradeDate
 GROUP BY COALESCE(e.DatasetId,o.DatasetId),COALESCE(e.StockId,o.StockId);
GO
-- Ledger versus data reconciliation: what each batch declared versus what DailyPrice actually holds for it.
CREATE OR ALTER VIEW dbo.vw_ImportBatchSummary AS
 SELECT b.BatchId,b.DatasetId,d.DatasetCode,b.SourceKind,b.SourceLabel,b.SourceSha256,b.Status,b.RowsReceived,b.RowsAccepted,b.RowsAlreadyPresent,b.RowsRejected,
  b.StartedAt,b.FinishedAt,b.FailureReason,
  (SELECT COUNT_BIG(*) FROM dbo.DailyPrice p WHERE p.DatasetId=b.DatasetId AND p.BatchId=b.BatchId) AS RowsInDailyPrice,
  CONVERT(bit,CASE WHEN b.RowsAccepted=(SELECT COUNT_BIG(*) FROM dbo.DailyPrice p WHERE p.DatasetId=b.DatasetId AND p.BatchId=b.BatchId) THEN 1 ELSE 0 END) AS LedgerMatchesData
 FROM dbo.ImportBatch b JOIN dbo.Dataset d ON d.DatasetId=b.DatasetId;
GO

-- FILE: 06_stored_procedures.sql
-- 06 - Stored procedures. TRANSACTION CONTRACT (each write procedure repeats it in its header):
--   * Called with no open transaction  -> the procedure owns BEGIN/COMMIT; any failure rolls back everything it did.
--   * Called inside a caller transaction -> it SAVEs a savepoint. A failure raised by the procedure itself (validation, conflict, key
--     violation) rolls back to the savepoint and the caller's transaction stays usable (XACT_STATE()=1, earlier caller work kept).
--     A failure raised from a TRIGGER (or any error while the CALLER has SET XACT_ABORT ON) cannot be recovered: inside the caller's
--     TRY...CATCH it leaves XACT_STATE()=-1 (the caller MUST ROLLBACK); without TRY...CATCH the engine already rolled back the WHOLE
--     transaction, earlier caller work included. The procedures therefore re-check every trigger rule BEFORE their first write, so
--     rule violations surface as clean, recoverable errors.
--   * SET XACT_ABORT is OFF on purpose: XACT_ABORT ON dooms the transaction on ANY error and makes savepoints useless (measured on
--     SQL Server 17.0, see v2/docs/TRANSACTIONS_CONCURRENCY.md and tests PROC-12, PROC-14, PROC-17..PROC-20).
USE [MarketLabV2_Demo];
GO
-- Insert one OHLCV observation. Idempotent for an identical repeat, error for a conflicting repeat.
-- Correcting an existing value needs @AllowUpdate=1 AND a @Reason; the old and new values are written to PriceCorrectionLog.
-- @BatchId NULL = attach to the dataset's standing MANUAL_ENTRY batch (created on first use).
CREATE OR ALTER PROCEDURE dbo.usp_InsertDailyPrice
 @DatasetId int,@StockId int,@TradeDate date,@OpenPrice decimal(19,6),@HighPrice decimal(19,6),
 @LowPrice decimal(19,6),@ClosePrice decimal(19,6),@Volume bigint,@AllowUpdate bit=0,@BatchId int=NULL,@Reason nvarchar(400)=NULL
AS
BEGIN
 SET NOCOUNT ON; SET XACT_ABORT OFF;
 IF @DatasetId IS NULL OR @StockId IS NULL OR @TradeDate IS NULL OR @OpenPrice IS NULL OR @HighPrice IS NULL OR @LowPrice IS NULL OR @ClosePrice IS NULL OR @Volume IS NULL
 OR @OpenPrice<=0 OR @ClosePrice<=0 OR @LowPrice<=0 OR @HighPrice<@OpenPrice OR @HighPrice<@ClosePrice OR @HighPrice<@LowPrice
 OR @LowPrice>@OpenPrice OR @LowPrice>@ClosePrice OR @Volume<0
  THROW 51010,N'OHLCV khong hop le.',1;
 IF NOT EXISTS(SELECT 1 FROM dbo.Dataset WHERE DatasetId=@DatasetId) OR NOT EXISTS(SELECT 1 FROM dbo.Stock WHERE StockId=@StockId)
  THROW 51014,N'Dataset hoac ma co phieu khong ton tai.',1;
 -- Re-check of tr_DailyPrice_Scope so the failure is recoverable (not a doomed transaction).
 IF EXISTS(SELECT 1 FROM dbo.Stock s JOIN dbo.Dataset d ON d.DatasetId=@DatasetId
  WHERE s.StockId=@StockId AND (s.MarketId<>d.MarketId OR s.IsSynthetic<>CASE WHEN d.DataKind='SYNTHETIC' THEN 1 ELSE 0 END))
  THROW 51001,N'Gia khong cung thi truong/loai du lieu.',1;
 IF NOT EXISTS(SELECT 1 FROM dbo.TradingDay WHERE DatasetId=@DatasetId AND TradeDate=@TradeDate)
  THROW 51011,N'Ngay khong thuoc lich phien cua dataset.',1;
 IF @TradeDate>(SELECT ObservedThrough FROM dbo.Dataset WHERE DatasetId=@DatasetId)
  THROW 51001,N'Ngay vuot ngay quan sat cua dataset.',1;
 DECLARE @Own bit=CASE WHEN @@TRANCOUNT=0 THEN 1 ELSE 0 END;
 BEGIN TRY
  IF @Own=1 BEGIN TRANSACTION; ELSE SAVE TRANSACTION PriceSave;
  IF @BatchId IS NULL
  BEGIN
   SELECT @BatchId=BatchId FROM dbo.ImportBatch WITH(UPDLOCK,HOLDLOCK) WHERE DatasetId=@DatasetId AND SourceKind='MANUAL_ENTRY' AND Status='OPEN';
   IF @BatchId IS NULL
   BEGIN
    INSERT dbo.ImportBatch(DatasetId,SourceKind,SourceLabel) VALUES(@DatasetId,'MANUAL_ENTRY',N'Nhap tay qua usp_InsertDailyPrice');
    SET @BatchId=SCOPE_IDENTITY();
   END;
  END
  ELSE IF NOT EXISTS(SELECT 1 FROM dbo.ImportBatch WITH(UPDLOCK) WHERE DatasetId=@DatasetId AND BatchId=@BatchId AND Status='OPEN')
   THROW 51044,N'Lo nhap khong ton tai, khac dataset hoac khong con OPEN.',1;
  IF EXISTS(SELECT 1 FROM dbo.DailyPrice WITH(UPDLOCK,HOLDLOCK) WHERE DatasetId=@DatasetId AND StockId=@StockId AND TradeDate=@TradeDate)
  BEGIN
   IF EXISTS(SELECT @OpenPrice,@HighPrice,@LowPrice,@ClosePrice,@Volume EXCEPT
    SELECT OpenPrice,HighPrice,LowPrice,ClosePrice,Volume FROM dbo.DailyPrice WHERE DatasetId=@DatasetId AND StockId=@StockId AND TradeDate=@TradeDate)
   BEGIN
    IF ISNULL(@AllowUpdate,0)=0 THROW 51012,N'Khoa gia da ton tai voi gia tri khac. Can @AllowUpdate=1 va @Reason.',1;
    IF NULLIF(LTRIM(RTRIM(@Reason)),N'') IS NULL THROW 51055,N'Hieu chinh gia can ly do (@Reason).',1;
    INSERT dbo.PriceCorrectionLog(DatasetId,StockId,TradeDate,OldOpen,OldHigh,OldLow,OldClose,OldVolume,NewOpen,NewHigh,NewLow,NewClose,NewVolume,Reason)
     SELECT DatasetId,StockId,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume,@OpenPrice,@HighPrice,@LowPrice,@ClosePrice,@Volume,LTRIM(RTRIM(@Reason))
     FROM dbo.DailyPrice WHERE DatasetId=@DatasetId AND StockId=@StockId AND TradeDate=@TradeDate;
    UPDATE dbo.DailyPrice SET OpenPrice=@OpenPrice,HighPrice=@HighPrice,LowPrice=@LowPrice,ClosePrice=@ClosePrice,Volume=@Volume
     WHERE DatasetId=@DatasetId AND StockId=@StockId AND TradeDate=@TradeDate;
   END
   ELSE UPDATE dbo.ImportBatch SET RowsReceived=RowsReceived+1,RowsAlreadyPresent=RowsAlreadyPresent+1 WHERE BatchId=@BatchId AND SourceKind='MANUAL_ENTRY';
  END
  ELSE
  BEGIN
   INSERT dbo.DailyPrice(DatasetId,StockId,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume,BatchId)
    VALUES(@DatasetId,@StockId,@TradeDate,@OpenPrice,@HighPrice,@LowPrice,@ClosePrice,@Volume,@BatchId);
   UPDATE dbo.ImportBatch SET RowsReceived=RowsReceived+1,RowsAccepted=RowsAccepted+1 WHERE BatchId=@BatchId AND SourceKind='MANUAL_ENTRY';
  END;
  IF @Own=1 COMMIT;
 END TRY
 BEGIN CATCH
  IF @Own=1 BEGIN IF XACT_STATE()<>0 ROLLBACK; END
  ELSE IF XACT_STATE()=1 ROLLBACK TRANSACTION PriceSave;
  THROW;
 END CATCH;
END;
GO
-- Add one forecast. @TargetDate is part of the V1 signature; V2 VERIFIES it against the calendar (origin + HorizonSessions sessions)
-- and the stored ForecastOrigin instead of trusting it. Identical repeat = no-op; different probability / target = error.
-- A failure never leaves a ForecastOrigin behind: every rule is checked before the first write.
CREATE OR ALTER PROCEDURE dbo.usp_AddPrediction
 @RunId int,@StockId int,@OriginDate date,@TargetDate date,@ProbabilityPositive decimal(19,16)
AS
BEGIN
 SET NOCOUNT ON; SET XACT_ABORT OFF;
 IF @RunId IS NULL OR @StockId IS NULL OR @OriginDate IS NULL OR @TargetDate IS NULL OR @TargetDate<=@OriginDate OR @ProbabilityPositive IS NULL OR @ProbabilityPositive NOT BETWEEN 0 AND 1
  THROW 51013,N'Ngay hoac xac suat du bao khong hop le.',1;
 IF NOT EXISTS(SELECT 1 FROM dbo.ModelRun WHERE RunId=@RunId) OR NOT EXISTS(SELECT 1 FROM dbo.Stock WHERE StockId=@StockId)
  THROW 51014,N'Ma co phieu hoac model run khong ton tai.',1;
 DECLARE @DatasetId int,@Horizon int,@ValidationEnd date,@UniverseIndexId int;
 SELECT @DatasetId=r.DatasetId,@Horizon=t.HorizonSessions,@ValidationEnd=r.ValidationEnd,@UniverseIndexId=d.UniverseIndexId
 FROM dbo.ModelRun r JOIN dbo.TargetDefinition t ON t.TargetId=r.TargetId JOIN dbo.Dataset d ON d.DatasetId=r.DatasetId WHERE r.RunId=@RunId;
 -- Re-check of tr_Prediction_Eligibility / tr_ForecastOrigin_Eligibility (recoverable errors, no doomed transaction).
 IF EXISTS(SELECT 1 FROM dbo.Stock s JOIN dbo.Dataset d ON d.DatasetId=@DatasetId
  WHERE s.StockId=@StockId AND (s.MarketId<>d.MarketId OR s.IsSynthetic<>CASE WHEN d.DataKind='SYNTHETIC' THEN 1 ELSE 0 END))
  THROW 51002,N'Du bao sai thi truong hoac loai du lieu.',1;
 -- Order matters for the caller: calendar / out-of-sample / horizon (51002) is the more fundamental rule and is reported BEFORE the universe rule (51041).
 DECLARE @Derived date=(SELECT TradeDate FROM(SELECT TradeDate,ROW_NUMBER() OVER(ORDER BY TradeDate) AS rn FROM dbo.TradingDay
   WHERE DatasetId=@DatasetId AND TradeDate>@OriginDate) q WHERE rn=@Horizon);
 IF @OriginDate<=@ValidationEnd OR NOT EXISTS(SELECT 1 FROM dbo.TradingDay WHERE DatasetId=@DatasetId AND TradeDate=@OriginDate)
  OR @Derived IS NULL OR @Derived<>@TargetDate
  THROW 51002,N'Du bao sai lich phien, horizon, pham vi hoac khong ngoai mau.',1;
 IF @UniverseIndexId IS NOT NULL AND NOT EXISTS(SELECT 1 FROM dbo.IndexMembership WHERE IndexId=@UniverseIndexId AND StockId=@StockId AND @OriginDate BETWEEN ValidFrom AND ValidTo)
  THROW 51041,N'Ma khong thuoc universe cua dataset tai ngay goc (point-in-time).',1;
 DECLARE @Own bit=CASE WHEN @@TRANCOUNT=0 THEN 1 ELSE 0 END;
 BEGIN TRY
  IF @Own=1 BEGIN TRANSACTION; ELSE SAVE TRANSACTION PredictionSave;
  IF EXISTS(SELECT 1 FROM dbo.ForecastOrigin WITH(UPDLOCK,HOLDLOCK) WHERE RunId=@RunId AND OriginDate=@OriginDate)
  BEGIN
   IF EXISTS(SELECT 1 FROM dbo.ForecastOrigin WHERE RunId=@RunId AND OriginDate=@OriginDate AND TargetDate<>@TargetDate)
    THROW 51015,N'Ngay muc tieu khac ngay da luu cua lan chay.',1;
  END
  ELSE INSERT dbo.ForecastOrigin(RunId,OriginDate,TargetDate) VALUES(@RunId,@OriginDate,@TargetDate);
  IF EXISTS(SELECT 1 FROM dbo.Prediction WITH(UPDLOCK,HOLDLOCK) WHERE RunId=@RunId AND StockId=@StockId AND OriginDate=@OriginDate)
  BEGIN
   IF EXISTS(SELECT @ProbabilityPositive EXCEPT SELECT ProbabilityPositive FROM dbo.Prediction WHERE RunId=@RunId AND StockId=@StockId AND OriginDate=@OriginDate)
    THROW 51015,N'Du bao trung khoa nhung khac gia tri.',1;
  END
  ELSE INSERT dbo.Prediction(RunId,StockId,OriginDate,ProbabilityPositive) VALUES(@RunId,@StockId,@OriginDate,@ProbabilityPositive);
  IF @Own=1 COMMIT;
 END TRY
 BEGIN CATCH
  IF @Own=1 BEGIN IF XACT_STATE()<>0 ROLLBACK; END
  ELSE IF XACT_STATE()=1 ROLLBACK TRANSACTION PredictionSave;
  THROW;
 END CATCH;
END;
GO
-- Read-only. One row per matching run, INCLUDING runs with zero evaluable forecasts (metrics NULL, EvaluatedRows 0).
-- An unknown model/dataset or a model with no run on that dataset/horizon is an ERROR, never a silent empty result.
CREATE OR ALTER PROCEDURE dbo.usp_GetModelPerformance
 @ModelCode varchar(70),@DatasetId int,@HorizonSessions int,@FromDate date,@ToDate date,@AsOfDate date
AS
BEGIN
 SET NOCOUNT ON;
 IF @FromDate IS NULL OR @ToDate IS NULL OR @AsOfDate IS NULL OR @FromDate>@ToDate OR @HorizonSessions IS NULL OR @HorizonSessions<=0
  THROW 51016,N'Bo loc ngay/horizon khong hop le.',1;
 IF NOT EXISTS(SELECT 1 FROM dbo.ForecastModel WHERE ModelCode=@ModelCode) OR NOT EXISTS(SELECT 1 FROM dbo.Dataset WHERE DatasetId=@DatasetId)
  THROW 51017,N'Model hoac dataset khong ton tai.',1;
 IF NOT EXISTS(SELECT 1 FROM dbo.ModelRun r JOIN dbo.ForecastModel m ON m.ModelId=r.ModelId JOIN dbo.TargetDefinition t ON t.TargetId=r.TargetId
  WHERE m.ModelCode=@ModelCode AND r.DatasetId=@DatasetId AND t.HorizonSessions=@HorizonSessions)
  THROW 51017,N'Khong co run nao khop model/dataset/horizon.',1;
 SELECT p.RunId,p.RunCode,m.ModelCode,p.DatasetId,p.HorizonSessions,p.EvaluationAsOf,p.StoredRows,p.EvaluatedRows,p.ExcludedRows,
  p.ImmatureRows,p.BeyondObservedRows,p.MissingOriginPriceRows,p.MissingTargetPriceRows,p.EvaluationCoverage,p.Accuracy,p.BrierScore,p.NaturalLogLoss
 FROM dbo.fn_ModelPerformance(@AsOfDate,@FromDate,@ToDate) p JOIN dbo.ForecastModel m ON m.ModelId=p.ModelId
 WHERE m.ModelCode=@ModelCode AND p.DatasetId=@DatasetId AND p.HorizonSessions=@HorizonSessions ORDER BY p.RunId;
END;
GO
-- Read-only. Fair paired comparison: every run is scored ONLY on the (stock, origin, target) observations that are
-- evaluable in ALL listed runs. @RunIds = comma list of 2..8 distinct positive integers (blanks around a number are allowed;
-- empty tokens, signs, decimals, duplicates are rejected with a precise message).
CREATE OR ALTER PROCEDURE dbo.usp_CompareModels
 @RunIds varchar(200),@FromDate date,@ToDate date,@AsOfDate date
AS
BEGIN
 SET NOCOUNT ON;
 IF @FromDate IS NULL OR @ToDate IS NULL OR @AsOfDate IS NULL OR @FromDate>@ToDate OR NULLIF(LTRIM(RTRIM(@RunIds)),'') IS NULL
  THROW 51018,N'Danh sach run hoac khoang ngay khong hop le.',1;
 DECLARE @Tok TABLE(Tok varchar(200) NOT NULL);
 INSERT @Tok SELECT LTRIM(RTRIM(value)) FROM STRING_SPLIT(@RunIds,',');
 IF EXISTS(SELECT 1 FROM @Tok WHERE Tok='') THROW 51018,N'Danh sach run co phan tu rong (dau phay thua).',1;
 IF EXISTS(SELECT 1 FROM @Tok WHERE Tok LIKE '%[^0-9]%' OR LEN(Tok)>9) THROW 51018,N'RunId phai la so nguyen duong (khong dau, khong thap phan).',1;
 IF EXISTS(SELECT 1 FROM @Tok GROUP BY CONVERT(int,Tok) HAVING COUNT(*)>1) THROW 51018,N'RunId bi lap trong danh sach.',1;
 DECLARE @Runs TABLE(RunId int PRIMARY KEY);
 INSERT @Runs SELECT CONVERT(int,Tok) FROM @Tok;
 DECLARE @N int=(SELECT COUNT(*) FROM @Runs);
 IF @N<2 OR @N>8 OR EXISTS(SELECT 1 FROM @Runs q LEFT JOIN dbo.ModelRun r ON r.RunId=q.RunId WHERE r.RunId IS NULL)
  THROW 51019,N'Can 2 den 8 run ton tai.',1;
 IF (SELECT COUNT(*) FROM(SELECT r.DatasetId,r.TargetId FROM dbo.ModelRun r JOIN @Runs q ON q.RunId=r.RunId GROUP BY r.DatasetId,r.TargetId) t)<>1
  THROW 51020,N'Khong so sanh khac dataset hoac dinh nghia bien muc tieu.',1;
 DECLARE @E TABLE(RunId int NOT NULL,StockId int NOT NULL,OriginDate date NOT NULL,TargetDate date NOT NULL,ModelId int NOT NULL,
  Pred bit NOT NULL,Act bit NOT NULL,Brier float NOT NULL,LogLoss float NOT NULL,PRIMARY KEY(RunId,StockId,OriginDate));
 INSERT @E SELECT e.RunId,e.StockId,e.OriginDate,e.TargetDate,e.ModelId,e.PredictedLabel,e.ActualLabel,e.BrierContribution,e.LogLossContribution
  FROM dbo.fn_PredictionEvaluation(@AsOfDate) e JOIN @Runs q ON q.RunId=e.RunId
  WHERE e.EvalStatus='ELIGIBLE' AND e.OriginDate BETWEEN @FromDate AND @ToDate;
 DECLARE @C TABLE(StockId int NOT NULL,OriginDate date NOT NULL,TargetDate date NOT NULL,PRIMARY KEY(StockId,OriginDate,TargetDate));
 INSERT @C SELECT StockId,OriginDate,TargetDate FROM @E GROUP BY StockId,OriginDate,TargetDate HAVING COUNT(*)=@N;
 IF NOT EXISTS(SELECT 1 FROM @C) THROW 51021,N'Khong co quan sat da truong thanh chung cho tat ca run.',1;
 SELECT r.RunId,r.RunCode,m.ModelCode,
  (SELECT COUNT_BIG(*) FROM @E o WHERE o.RunId=r.RunId) AS EvaluableOwn,
  COUNT_BIG(*) AS CommonObservations,@AsOfDate AS EvaluationAsOf,
  AVG(CONVERT(decimal(19,10),CASE WHEN e.Act=e.Pred THEN 1.0 ELSE 0.0 END)) AS Accuracy,
  AVG(e.Brier) AS BrierScore,AVG(e.LogLoss) AS NaturalLogLoss
 FROM @E e JOIN @C c ON c.StockId=e.StockId AND c.OriginDate=e.OriginDate AND c.TargetDate=e.TargetDate
 JOIN dbo.ModelRun r ON r.RunId=e.RunId JOIN dbo.ForecastModel m ON m.ModelId=e.ModelId
 GROUP BY r.RunId,r.RunCode,m.ModelCode ORDER BY r.RunId;
END;
GO
-- Import staged rows (stg.DailyPriceImport, key = @StageKey) into DailyPrice with a full ledger entry.
-- CONTRACT: must be called with NO open transaction (error 51050) so the ledger outlives a rolled-back load.
--   Success: data + ledger row (CLOSED) commit together.
--   Failure: data rolls back completely; a separate FAILED ledger row (and ImportReject rows) is committed afterwards.
--   @OnReject='ABORT' (default): any rejected row cancels the whole file.   'SKIP': load the valid rows, record the rejects.
--   Exact duplicate rows (in the file or already stored) count as RowsAlreadyPresent; conflicting values are rejected, never overwritten.
--   The same SHA-256 cannot be imported twice into one dataset (filtered unique index UX_ImportBatch_Source).
CREATE OR ALTER PROCEDURE dbo.usp_ImportDailyPrices
 @DatasetId int,@StageKey uniqueidentifier,@SourceLabel nvarchar(200),@SourceSha256 char(64),@OnReject varchar(5)='ABORT'
AS
BEGIN
 SET NOCOUNT ON; SET XACT_ABORT ON;
 IF @@TRANCOUNT<>0 THROW 51050,N'usp_ImportDailyPrices phai chay ngoai transaction (so cai can ben vung).',1;
 SET @SourceSha256=LOWER(@SourceSha256);
 IF @DatasetId IS NULL OR @StageKey IS NULL OR NULLIF(LTRIM(RTRIM(@SourceLabel)),N'') IS NULL OR @SourceSha256 IS NULL OR LEN(@SourceSha256)<>64
  OR @SourceSha256 LIKE '%[^0-9a-f]%' OR @OnReject IS NULL OR @OnReject NOT IN('ABORT','SKIP')
  THROW 51051,N'Tham so nhap khong hop le.',1;
 IF NOT EXISTS(SELECT 1 FROM dbo.Dataset WHERE DatasetId=@DatasetId) THROW 51014,N'Dataset khong ton tai.',1;
 DECLARE @Received int=(SELECT COUNT(*) FROM stg.DailyPriceImport WHERE StageKey=@StageKey);
 IF @Received=0 THROW 51051,N'Khong co dong staging cho StageKey nay.',1;
 DECLARE @MarketId int,@Observed date;
 SELECT @MarketId=MarketId,@Observed=ObservedThrough FROM dbo.Dataset WHERE DatasetId=@DatasetId;
 DECLARE @C TABLE(RowNumber int NOT NULL PRIMARY KEY,StockId int NULL,TradeDate date NULL,O decimal(38,12) NULL,H decimal(38,12) NULL,L decimal(38,12) NULL,
  C decimal(38,12) NULL,V bigint NULL,Reason varchar(24) NULL,Detail nvarchar(400) NULL,Disp varchar(7) NULL,Raw nvarchar(1000) NOT NULL);
 DECLARE @BatchId int,@Failure nvarchar(400)=NULL,@ErrNo int=51054,@Acc int=0,@Pres int=0,@Rej int=0,@Fid int;
 BEGIN TRY
  BEGIN TRANSACTION;
  INSERT dbo.ImportBatch(DatasetId,SourceKind,SourceLabel,SourceSha256,RowsReceived,Status)
   VALUES(@DatasetId,'CSV_STAGING',@SourceLabel,@SourceSha256,@Received,'OPEN');
  SET @BatchId=SCOPE_IDENTITY();
  -- 1) parse text -> typed values (TRY_CONVERT never throws); ticker is resolved INSIDE the dataset's market.
  INSERT @C(RowNumber,StockId,TradeDate,O,H,L,C,V,Raw)
  SELECT g.RowNumber,s.StockId,TRY_CONVERT(date,LTRIM(RTRIM(g.TradeDate)),23),
   TRY_CONVERT(decimal(38,12),LTRIM(RTRIM(g.OpenPrice))),TRY_CONVERT(decimal(38,12),LTRIM(RTRIM(g.HighPrice))),
   TRY_CONVERT(decimal(38,12),LTRIM(RTRIM(g.LowPrice))),TRY_CONVERT(decimal(38,12),LTRIM(RTRIM(g.ClosePrice))),TRY_CONVERT(bigint,LTRIM(RTRIM(g.Volume))),
   LEFT(CONCAT(g.Ticker,N'|',g.TradeDate,N'|',g.OpenPrice,N'|',g.HighPrice,N'|',g.LowPrice,N'|',g.ClosePrice,N'|',g.Volume),1000)
  FROM stg.DailyPriceImport g LEFT JOIN dbo.Stock s ON s.MarketId=@MarketId AND s.Ticker=LTRIM(RTRIM(g.Ticker))
  WHERE g.StageKey=@StageKey;
  -- 2) first applicable rejection reason per row
  UPDATE @C SET Reason='UNKNOWN_TICKER' WHERE Reason IS NULL AND StockId IS NULL;
  UPDATE @C SET Reason='BAD_DATE' WHERE Reason IS NULL AND TradeDate IS NULL;
  UPDATE @C SET Reason='BAD_NUMBER',Detail=N'Gia/khoi luong khong phai so, vuot mien gia tri, hoac co hon 6 chu so thap phan.'
   WHERE Reason IS NULL AND (O IS NULL OR H IS NULL OR L IS NULL OR C IS NULL OR V IS NULL
    OR ROUND(O,6)<>O OR ROUND(H,6)<>H OR ROUND(L,6)<>L OR ROUND(C,6)<>C
    OR ABS(O)>9999999999999.999999 OR ABS(H)>9999999999999.999999 OR ABS(L)>9999999999999.999999 OR ABS(C)>9999999999999.999999);
  UPDATE @C SET Reason='NEGATIVE_VOLUME' WHERE Reason IS NULL AND V<0;
  UPDATE @C SET Reason='OHLC_INVALID' WHERE Reason IS NULL AND (O<=0 OR H<=0 OR L<=0 OR C<=0 OR H<O OR H<C OR H<L OR L>O OR L>C);
  UPDATE c SET Reason='NOT_TRADING_DAY' FROM @C c WHERE c.Reason IS NULL AND NOT EXISTS(SELECT 1 FROM dbo.TradingDay td WHERE td.DatasetId=@DatasetId AND td.TradeDate=c.TradeDate);
  UPDATE @C SET Reason='BEYOND_OBSERVED' WHERE Reason IS NULL AND TradeDate>@Observed;
  -- 3) duplicates inside the file: conflicting values reject the whole key; identical copies are harmless repeats
  UPDATE c SET Reason='CONFLICT_IN_FILE',Detail=N'Cung khoa (ma,ngay) nhung gia tri khac nhau trong file.'
   FROM @C c JOIN (SELECT StockId,TradeDate FROM @C WHERE Reason IS NULL GROUP BY StockId,TradeDate
     HAVING COUNT(*)>1 AND (MIN(O)<>MAX(O) OR MIN(H)<>MAX(H) OR MIN(L)<>MAX(L) OR MIN(C)<>MAX(C) OR MIN(V)<>MAX(V))) k
   ON k.StockId=c.StockId AND k.TradeDate=c.TradeDate WHERE c.Reason IS NULL;
  UPDATE c SET Disp='PRESENT' FROM @C c WHERE c.Reason IS NULL AND c.RowNumber>
   (SELECT MIN(x.RowNumber) FROM @C x WHERE x.Reason IS NULL AND x.StockId=c.StockId AND x.TradeDate=c.TradeDate);
  -- 4) versus rows already stored (range locks held until commit: a concurrent import of the same keys waits, then sees our rows)
  UPDATE c SET Reason=CASE WHEN e.OpenPrice=c.O AND e.HighPrice=c.H AND e.LowPrice=c.L AND e.ClosePrice=c.C AND e.Volume=c.V THEN NULL ELSE 'CONFLICT_EXISTING' END,
   Detail=CASE WHEN e.OpenPrice=c.O AND e.HighPrice=c.H AND e.LowPrice=c.L AND e.ClosePrice=c.C AND e.Volume=c.V THEN NULL ELSE N'Khoa da ton tai voi gia tri khac; khong ghi de.' END,
   Disp=CASE WHEN e.OpenPrice=c.O AND e.HighPrice=c.H AND e.LowPrice=c.L AND e.ClosePrice=c.C AND e.Volume=c.V THEN 'PRESENT' END
   FROM @C c JOIN dbo.DailyPrice e WITH(UPDLOCK,HOLDLOCK) ON e.DatasetId=@DatasetId AND e.StockId=c.StockId AND e.TradeDate=c.TradeDate
   WHERE c.Reason IS NULL AND c.Disp IS NULL;
  UPDATE @C SET Disp='ACCEPT' WHERE Reason IS NULL AND Disp IS NULL;
  UPDATE @C SET Disp='REJECT' WHERE Reason IS NOT NULL;
  SELECT @Acc=COUNT(*) FROM @C WHERE Disp='ACCEPT';
  SELECT @Pres=COUNT(*) FROM @C WHERE Disp='PRESENT';
  SELECT @Rej=COUNT(*) FROM @C WHERE Disp='REJECT';
  IF @Rej>0 AND @OnReject='ABORT'
  BEGIN
   ROLLBACK;
   SET @ErrNo=51053; SET @Failure=CONCAT(N'Nhap bi huy (ABORT): ',@Rej,N' dong bi tu choi. Khong dong nao duoc ghi.');
  END
  ELSE
  BEGIN
   INSERT dbo.DailyPrice(DatasetId,StockId,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume,BatchId)
    SELECT @DatasetId,StockId,TradeDate,O,H,L,C,V,@BatchId FROM @C WHERE Disp='ACCEPT';
   INSERT dbo.ImportReject(BatchId,RowNumber,ReasonCode,ReasonDetail,RawRecord) SELECT @BatchId,RowNumber,Reason,Detail,Raw FROM @C WHERE Disp='REJECT';
   UPDATE dbo.ImportBatch SET RowsAccepted=@Acc,RowsAlreadyPresent=@Pres,RowsRejected=@Rej,Status='CLOSED',FinishedAt=SYSUTCDATETIME() WHERE BatchId=@BatchId;
   DELETE stg.DailyPriceImport WHERE StageKey=@StageKey;
   COMMIT;
  END;
 END TRY
 BEGIN CATCH
  IF XACT_STATE()<>0 ROLLBACK;
  IF ERROR_NUMBER() IN(2601,2627) AND ERROR_MESSAGE() LIKE N'%UX_ImportBatch_Source%'
   BEGIN SET @ErrNo=51052; SET @Failure=N'Nguon co cung SHA-256 da duoc nhap vao dataset nay.'; END
  ELSE IF ERROR_NUMBER() IN(2601,2627)
   BEGIN SET @ErrNo=51054; SET @Failure=N'Xung dot khoa dong thoi; thu lai.'; END
  ELSE SET @Failure=LEFT(CONCAT(N'Loi ',ERROR_NUMBER(),N': ',ERROR_MESSAGE()),400);
 END CATCH;
 IF @Failure IS NOT NULL
 BEGIN
  -- The load rolled back. Record the attempt durably (table variable @C survived the rollback).
  BEGIN TRY
   BEGIN TRANSACTION;
   INSERT dbo.ImportBatch(DatasetId,SourceKind,SourceLabel,SourceSha256,RowsReceived,RowsRejected,Status,FailureReason,FinishedAt)
    VALUES(@DatasetId,'CSV_STAGING',@SourceLabel,@SourceSha256,@Received,@Rej,'FAILED',@Failure,SYSUTCDATETIME());
   SET @Fid=SCOPE_IDENTITY();
   INSERT dbo.ImportReject(BatchId,RowNumber,ReasonCode,ReasonDetail,RawRecord) SELECT @Fid,RowNumber,Reason,Detail,Raw FROM @C WHERE Disp='REJECT';
   COMMIT;
  END TRY
  BEGIN CATCH
   IF XACT_STATE()<>0 ROLLBACK;
   SET @Failure=LEFT(CONCAT(@Failure,N' (khong ghi duoc so cai that bai: ',ERROR_MESSAGE(),N')'),400);
  END CATCH;
  THROW @ErrNo,@Failure,1;
 END;
END;
GO

-- FILE: 07_security.sql
-- 07 - Authorization model (database roles only; NO logins, NO passwords, NO server details are created here).
-- Principle: the business-rule layer is the set of procedures + triggers. Roles below stop ordinary users from bypassing it
-- with direct INSERT/UPDATE/DELETE. Procedures and views are owned by dbo, so ownership chaining lets them write/read the
-- tables on behalf of a caller who has no table permission.   db_owner / sysadmin (the DBA) can always bypass: that is by design.
--   ml_data_operator    loads data ONLY through usp_InsertDailyPrice / usp_AddPrediction / usp_ImportDailyPrices (+ the staging table)
--   ml_research_analyst reads approved views / functions and runs the read-only evaluation procedures; sees no base table
--   ml_examiner_readonly reads everything in dbo (tables, views, functions) and runs read-only procedures; cannot write anything
USE [MarketLabV2_Demo];
GO
IF DATABASE_PRINCIPAL_ID(N'ml_data_operator') IS NULL CREATE ROLE ml_data_operator;
IF DATABASE_PRINCIPAL_ID(N'ml_research_analyst') IS NULL CREATE ROLE ml_research_analyst;
IF DATABASE_PRINCIPAL_ID(N'ml_examiner_readonly') IS NULL CREATE ROLE ml_examiner_readonly;
GO
-- Operator
GRANT EXECUTE ON dbo.usp_InsertDailyPrice TO ml_data_operator;
GRANT EXECUTE ON dbo.usp_AddPrediction TO ml_data_operator;
GRANT EXECUTE ON dbo.usp_ImportDailyPrices TO ml_data_operator;
GRANT SELECT,INSERT,DELETE ON stg.DailyPriceImport TO ml_data_operator;     -- stage rows, then clear them
GRANT SELECT ON dbo.vw_ImportBatchSummary TO ml_data_operator;
GRANT SELECT ON dbo.vw_DatasetCoverage TO ml_data_operator;
DENY INSERT,UPDATE,DELETE ON SCHEMA::dbo TO ml_data_operator;  -- no direct table writes
GO
-- Analyst
GRANT SELECT ON dbo.vw_LatestStockPrice TO ml_research_analyst;
GRANT SELECT ON dbo.vw_StudyUniverse TO ml_research_analyst;
GRANT SELECT ON dbo.vw_VN30SnapshotJune2026 TO ml_research_analyst;
GRANT SELECT ON dbo.vw_ModelPerformance TO ml_research_analyst;
GRANT SELECT ON dbo.vw_DatasetCoverage TO ml_research_analyst;
GRANT SELECT ON dbo.fn_IndexMembersAsOf TO ml_research_analyst;
GRANT SELECT ON dbo.fn_PredictionEvaluation TO ml_research_analyst;
GRANT SELECT ON dbo.fn_EligiblePredictions TO ml_research_analyst;
GRANT SELECT ON dbo.fn_ModelPerformance TO ml_research_analyst;
GRANT EXECUTE ON dbo.fn_CalculateReturn TO ml_research_analyst;
GRANT EXECUTE ON dbo.fn_CheckPredictionDirection TO ml_research_analyst;
GRANT EXECUTE ON dbo.usp_GetModelPerformance TO ml_research_analyst;
GRANT EXECUTE ON dbo.usp_CompareModels TO ml_research_analyst;
DENY INSERT,UPDATE,DELETE ON SCHEMA::dbo TO ml_research_analyst;
GO
-- Examiner
GRANT SELECT ON SCHEMA::dbo TO ml_examiner_readonly;
GRANT EXECUTE ON dbo.fn_CalculateReturn TO ml_examiner_readonly;
GRANT EXECUTE ON dbo.fn_CheckPredictionDirection TO ml_examiner_readonly;
GRANT EXECUTE ON dbo.usp_GetModelPerformance TO ml_examiner_readonly;
GRANT EXECUTE ON dbo.usp_CompareModels TO ml_examiner_readonly;
DENY INSERT,UPDATE,DELETE,ALTER ON SCHEMA::dbo TO ml_examiner_readonly;
DENY EXECUTE ON dbo.usp_InsertDailyPrice TO ml_examiner_readonly;
DENY EXECUTE ON dbo.usp_AddPrediction TO ml_examiner_readonly;
DENY EXECUTE ON dbo.usp_ImportDailyPrices TO ml_examiner_readonly;
GO

-- FILE: 08_finalize.sql
-- 08 - Mark deployment complete ONLY if every constraint is enabled and trusted and no business trigger is disabled.
USE [MarketLabV2_Demo];
GO
IF EXISTS(SELECT 1 FROM sys.foreign_keys WHERE is_disabled=1 OR is_not_trusted=1)
   OR EXISTS(SELECT 1 FROM sys.check_constraints WHERE is_disabled=1 OR is_not_trusted=1)
   OR EXISTS(SELECT 1 FROM sys.triggers WHERE is_ms_shipped=0 AND is_disabled=1)
    RAISERROR(N'Trien khai chua hoan tat: co rang buoc/trigger bi tat hoac khong tin cay.',16,1);
ELSE
BEGIN
    EXEC sys.sp_updateextendedproperty @name=N'MarketLabDeployState',@value=N'COMPLETE';
    SELECT N'DEPLOY_COMPLETE' AS Result,DB_NAME() AS DatabaseName,CONVERT(nvarchar(50),(SELECT value FROM sys.extended_properties WHERE class=0 AND name=N'MarketLabSchema')) AS SchemaVersion;
END;
GO

SET NOEXEC OFF;
