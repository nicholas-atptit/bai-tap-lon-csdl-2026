-- ============================================================================
-- MarketLab V1 (schema 1.0, 13 tables)  ->  MarketLab V2 (schema 2.0).   GENERATED file: V1_to_V2.sql (see v2/scripts/build_v2.py)
-- BEFORE YOU RUN:  1) take a BACKUP of the V1 database;  2) edit the USE line below to the V1 database you want to upgrade.
-- Safe by construction:
--   * refuses any database that is not MarketLab schema 1.0 (and does nothing, silently, if it is already 2.0);
--   * keeps every existing row (nothing is deleted, LoadedAt is untouched); existing prices are attached to a LEGACY_MIGRATION batch;
--   * unknown facts stay unknown: AdjustmentBasis='UNKNOWN', UniverseIndexId=NULL, RightsStatus='WITHHELD_RIGHTS_UNESTABLISHED'
--     (synthetic datasets become 'SYNTHETIC_OWN');
--   * resumable: the schema version flips to 2.0 only at the very end; a failed run can simply be run again.
-- ============================================================================
USE [CHANGE_ME_V1_DATABASE];
GO
SET NOCOUNT ON; SET QUOTED_IDENTIFIER ON; SET ANSI_NULLS ON;
GO
DECLARE @v nvarchar(50)=(SELECT CONVERT(nvarchar(50),value) FROM sys.extended_properties WHERE class=0 AND name=N'MarketLabSchema');
DECLARE @s nvarchar(50)=(SELECT CONVERT(nvarchar(50),value) FROM sys.extended_properties WHERE class=0 AND name=N'MarketLabDeployState');
DECLARE @v1tables int=(SELECT COUNT(*) FROM sys.tables WHERE is_ms_shipped=0 AND name IN(N'Market',N'Industry',N'Stock',N'Dataset',N'TradingDay',N'DailyPrice',N'StockIndex',N'IndexMembership',N'ForecastModel',N'TargetDefinition',N'ModelRun',N'ForecastOrigin',N'Prediction'));
DECLARE @miss nvarchar(1800)=(SELECT STRING_AGG(CONVERT(nvarchar(max),x.n),N', ') FROM (VALUES (N'CK_DailyPrice_OHLC'),(N'CK_DailyPrice_Positive'),(N'CK_DailyPrice_Volume'),(N'CK_Dataset_Basis'),(N'CK_Dataset_Kind'),(N'CK_ForecastOrigin_Dates'),(N'CK_IndexMembership_Dates'),(N'CK_ModelRun_C'),(N'CK_ModelRun_Class'),(N'CK_ModelRun_Dates'),(N'CK_ModelRun_Threshold'),(N'CK_Prediction_Probability'),(N'CK_Target_Horizon'),(N'CK_Target_Output'),(N'CK_Target_Rule'),(N'FK_DailyPrice_Stock'),(N'FK_DailyPrice_TradingDay'),(N'FK_Dataset_Market'),(N'FK_ForecastOrigin_Run'),(N'FK_IndexMembership_Index'),(N'FK_IndexMembership_Stock'),(N'FK_ModelRun_Dataset'),(N'FK_ModelRun_Model'),(N'FK_ModelRun_Target'),(N'FK_Prediction_ForecastOrigin'),(N'FK_Prediction_Run'),(N'FK_Prediction_Stock'),(N'FK_StockIndex_Market'),(N'FK_Stock_Industry'),(N'FK_Stock_Market'),(N'FK_TradingDay_Dataset'),(N'PK_DailyPrice'),(N'PK_Dataset'),(N'PK_ForecastModel'),(N'PK_ForecastOrigin'),(N'PK_IndexMembership'),(N'PK_Industry'),(N'PK_Market'),(N'PK_ModelRun'),(N'PK_Prediction'),(N'PK_Stock'),(N'PK_StockIndex'),(N'PK_TargetDefinition'),(N'PK_TradingDay'),(N'UQ_Dataset_Code'),(N'UQ_ForecastModel_Code'),(N'UQ_Industry_Code'),(N'UQ_Market_Code'),(N'UQ_ModelRun_Code'),(N'UQ_StockIndex_Code'),(N'UQ_Stock_MarketTicker'),(N'UQ_TargetDefinition_Code'),(N'UQ_Target_Definition')) x(n) WHERE NOT EXISTS(SELECT 1 FROM sys.objects o WHERE o.name=x.n AND o.type IN('PK','UQ','F','C')));
IF @v=N'2.0' AND ISNULL(@s,N'COMPLETE')=N'COMPLETE'
BEGIN
    PRINT N'Database da la MarketLab 2.0: khong co gi can lam.';
    SET NOEXEC ON;
END
ELSE IF @@TRANCOUNT<>0
BEGIN
    RAISERROR(N'Dong transaction dang mo truoc khi migrate.',16,1);
    SET NOEXEC ON;
END
ELSE IF ISNULL(@v,N'')<>N'1.0' OR @v1tables<>13
BEGIN
    RAISERROR(N'Khong phai database MarketLab 1.0 day du 13 bang. Khong migrate.',16,1);
    SET NOEXEC ON;
END
ELSE IF EXISTS(SELECT 1 FROM sys.triggers WHERE is_ms_shipped=0 AND is_disabled=1)
BEGIN
    RAISERROR(N'Co trigger nghiep vu bi tat. Bat lai truoc khi migrate.',16,1);
    SET NOEXEC ON;
END
ELSE IF @miss IS NOT NULL
BEGIN
    RAISERROR(N'Schema 1.0 bi thay doi: thieu rang buoc goc: %s. Khong migrate.',16,1,@miss);
    SET NOEXEC ON;
END
ELSE
BEGIN
    IF NOT EXISTS(SELECT 1 FROM sys.extended_properties WHERE class=0 AND name=N'MarketLabDeployState')
        EXEC sys.sp_addextendedproperty @name=N'MarketLabDeployState',@value=N'MIGRATING';
    ELSE
        EXEC sys.sp_updateextendedproperty @name=N'MarketLabDeployState',@value=N'MIGRATING';
END;
GO
-- Step A1: widen existing tables that the new tables reference (one transaction).
SET XACT_ABORT ON;
BEGIN TRY
 BEGIN TRANSACTION;
 IF NOT EXISTS(SELECT 1 FROM sys.key_constraints WHERE name=N'UQ_StockIndex_IdMarket')
  ALTER TABLE dbo.StockIndex ADD CONSTRAINT UQ_StockIndex_IdMarket UNIQUE(IndexId,MarketId);
 IF COL_LENGTH(N'dbo.Dataset',N'RightsStatus') IS NULL
 BEGIN
  ALTER TABLE dbo.Dataset ADD
   AdjustmentBasis varchar(12) NOT NULL CONSTRAINT DF_Dataset_Adjustment DEFAULT('UNKNOWN'),
   RightsStatus varchar(40) NOT NULL CONSTRAINT DF_Dataset_Rights DEFAULT('WITHHELD_RIGHTS_UNESTABLISHED'),
   UniverseIndexId int NULL;
  EXEC(N'UPDATE dbo.Dataset SET RightsStatus=CASE WHEN DataKind=''SYNTHETIC'' THEN ''SYNTHETIC_OWN'' ELSE RightsStatus END;
   ALTER TABLE dbo.Dataset ADD CONSTRAINT CK_Dataset_Adjustment CHECK(AdjustmentBasis IN (''UNKNOWN'',''UNADJUSTED'',''ADJUSTED''));
   ALTER TABLE dbo.Dataset ADD CONSTRAINT CK_Dataset_Rights CHECK((DataKind=''SYNTHETIC'' AND RightsStatus=''SYNTHETIC_OWN'')
     OR (DataKind=''REAL_PRIVATE'' AND RightsStatus IN (''WITHHELD_RIGHTS_UNESTABLISHED'',''AUTHORIZED_PRIVATE_USE'')));
   ALTER TABLE dbo.Dataset ADD CONSTRAINT FK_Dataset_UniverseIndex FOREIGN KEY(UniverseIndexId,MarketId) REFERENCES dbo.StockIndex(IndexId,MarketId);');
 END;
 COMMIT;
END TRY
BEGIN CATCH
 IF XACT_STATE()<>0 ROLLBACK;
 THROW;
END CATCH;
GO

-- FILE: 01_create_tables.sql (only tables that do not exist yet are created)
-- 01 - Tables (16). Re-runnable: each CREATE is guarded. Layers are marked in comments.
USE [CHANGE_ME_V1_DATABASE];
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

-- Step A2: give every existing price row a provenance batch. One transaction; V1 triggers are still in place and validate the UPDATE.
USE [CHANGE_ME_V1_DATABASE];
GO
SET XACT_ABORT ON; SET QUOTED_IDENTIFIER ON;
BEGIN TRY
 BEGIN TRANSACTION;
 IF COL_LENGTH(N'dbo.DailyPrice',N'BatchId') IS NULL
 BEGIN
  ALTER TABLE dbo.DailyPrice ADD BatchId int NULL;
  EXEC(N'INSERT dbo.ImportBatch(DatasetId,SourceKind,SourceLabel,RowsReceived,RowsAccepted)
         SELECT DatasetId,''LEGACY_MIGRATION'',N''Migrated from MarketLab 1.0: no import evidence existed'',COUNT(*),COUNT(*) FROM dbo.DailyPrice GROUP BY DatasetId;
         UPDATE p SET BatchId=b.BatchId FROM dbo.DailyPrice p JOIN dbo.ImportBatch b ON b.DatasetId=p.DatasetId AND b.SourceKind=''LEGACY_MIGRATION'';');
  EXEC(N'IF EXISTS(SELECT 1 FROM dbo.DailyPrice WHERE BatchId IS NULL) THROW 51901,N''Migration: DailyPrice row without batch'',1;
         ALTER TABLE dbo.DailyPrice ALTER COLUMN BatchId int NOT NULL;
         ALTER TABLE dbo.DailyPrice ADD CONSTRAINT FK_DailyPrice_Batch FOREIGN KEY(DatasetId,BatchId) REFERENCES dbo.ImportBatch(DatasetId,BatchId);
         UPDATE dbo.ImportBatch SET Status=''CLOSED'',FinishedAt=SYSUTCDATETIME() WHERE SourceKind=''LEGACY_MIGRATION'' AND Status=''OPEN'';');
 END;
 COMMIT;
END TRY
BEGIN CATCH
 IF XACT_STATE()<>0 ROLLBACK;
 THROW;
END CATCH;
GO

-- FILE: 02_constraints_indexes.sql
-- 02 - Cross-table / temporal rules (triggers) and indexes.
-- Why triggers: CHECK constraints see only the current row, so they cannot express
-- "this price's stock belongs to the dataset's market" or "this target date is exactly N sessions after the origin".
-- Every trigger below is SET-BASED (works for 1 or many rows) and written with CREATE OR ALTER (re-runnable).
-- Error numbers 51001-51047 are listed in v2/docs/ERROR_CODES.md.
USE [CHANGE_ME_V1_DATABASE];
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

-- FILE: 04_functions.sql
-- 04 - Functions. ONE shared evaluation definition (fn_PredictionEvaluation) feeds every metric in the system.
USE [CHANGE_ME_V1_DATABASE];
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
USE [CHANGE_ME_V1_DATABASE];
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
USE [CHANGE_ME_V1_DATABASE];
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
USE [CHANGE_ME_V1_DATABASE];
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

-- Final step: flip the schema version ONLY if everything above succeeded and all constraints are trusted.
USE [CHANGE_ME_V1_DATABASE];
GO
IF EXISTS(SELECT 1 FROM sys.foreign_keys WHERE is_disabled=1 OR is_not_trusted=1)
   OR EXISTS(SELECT 1 FROM sys.check_constraints WHERE is_disabled=1 OR is_not_trusted=1)
   OR EXISTS(SELECT 1 FROM sys.triggers WHERE is_ms_shipped=0 AND is_disabled=1)
   OR OBJECT_ID(N'dbo.fn_PredictionEvaluation') IS NULL OR OBJECT_ID(N'dbo.usp_ImportDailyPrices') IS NULL
    RAISERROR(N'Migration chua hoan tat: rang buoc/trigger/doi tuong bi thieu hoac khong tin cay. Chay lai script.',16,1);
ELSE
BEGIN
    EXEC sys.sp_updateextendedproperty @name=N'MarketLabSchema',@value=N'2.0';
    EXEC sys.sp_updateextendedproperty @name=N'MarketLabDeployState',@value=N'COMPLETE';
    SELECT N'MIGRATION_COMPLETE' AS Result,DB_NAME() AS DatabaseName,N'2.0' AS SchemaVersion;
END;
GO
SET NOEXEC OFF;
