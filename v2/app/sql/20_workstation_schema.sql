-- 20 - MarketLab Workstation: additive schema layer for the web application.
-- Installed AFTER the verified core (v2/sql/all_in_one.sql) and the V2 API layer (v2/app/sql/10_api_layer.sql).
-- Nothing in the core is rewritten: this layer only
--   * widens Dataset.DataKind / RightsStatus to represent a PUBLIC market-data mode (REAL_MARKET);
--   * allows ObservedThrough to advance monotonically for that mode only (an ongoing public feed)
--     and blocks model runs on it, so every research guarantee stays tied to curated datasets;
--   * adds the workstation tables in schema [app] (sync runs, settings, watchlist, import preview,
--     demonstration sandbox, worker heartbeat) and the catalogue tables behind the SQL library pages.
-- Re-runnable: constraints/triggers are dropped and re-created, tables are created only when missing.
USE [MarketLabV2_Demo];
GO
IF NOT EXISTS(SELECT 1 FROM sys.extended_properties WHERE class=0 AND name=N'MarketLabApiLayer')
    THROW 52901,N'Install the API layer (v2/app/sql/10_api_layer.sql) before the workstation layer.',1;
GO
IF SCHEMA_ID(N'app') IS NULL EXEC(N'CREATE SCHEMA app AUTHORIZATION dbo');
GO
SET NOCOUNT ON;
GO
------------------------------------------------------------------ 1. Data-mode vocabulary
-- SYNTHETIC   : generated demonstration data owned by the project (RightsStatus SYNTHETIC_OWN)
-- REAL_PRIVATE: genuine research data kept locally; redistribution rights not established
-- REAL_MARKET : public end-of-day observations retrieved from a market-data provider; rights remain with the provider
IF EXISTS(SELECT 1 FROM sys.check_constraints WHERE name=N'CK_Dataset_Kind' AND parent_object_id=OBJECT_ID(N'dbo.Dataset'))
    ALTER TABLE dbo.Dataset DROP CONSTRAINT CK_Dataset_Kind;
ALTER TABLE dbo.Dataset WITH CHECK ADD CONSTRAINT CK_Dataset_Kind CHECK(DataKind IN ('SYNTHETIC','REAL_PRIVATE','REAL_MARKET'));
GO
IF EXISTS(SELECT 1 FROM sys.check_constraints WHERE name=N'CK_Dataset_Rights' AND parent_object_id=OBJECT_ID(N'dbo.Dataset'))
    ALTER TABLE dbo.Dataset DROP CONSTRAINT CK_Dataset_Rights;
ALTER TABLE dbo.Dataset WITH CHECK ADD CONSTRAINT CK_Dataset_Rights CHECK(
       (DataKind='SYNTHETIC'    AND RightsStatus='SYNTHETIC_OWN')
    OR (DataKind='REAL_PRIVATE' AND RightsStatus IN ('WITHHELD_RIGHTS_UNESTABLISHED','AUTHORIZED_PRIVATE_USE'))
    OR (DataKind='REAL_MARKET'  AND RightsStatus='PUBLIC_ENDPOINT_RIGHTS_UNVERIFIED'));
GO
-- Dataset semantics stay frozen once data depends on them, EXCEPT that a REAL_MARKET dataset may advance
-- its observation horizon (that is what an ongoing public feed does). The horizon may never move backwards
-- and no research dataset (SYNTHETIC / REAL_PRIVATE) may change it at all. (Superset of the core trigger.)
CREATE OR ALTER TRIGGER dbo.tr_Dataset_Guard ON dbo.Dataset AFTER UPDATE AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(SELECT 1 FROM inserted i JOIN deleted o ON o.DatasetId=i.DatasetId
  WHERE (EXISTS(SELECT 1 FROM dbo.DailyPrice p WHERE p.DatasetId=i.DatasetId) OR EXISTS(SELECT 1 FROM dbo.ModelRun r WHERE r.DatasetId=i.DatasetId))
  AND EXISTS(SELECT i.DatasetCode,i.MarketId,i.DataKind,i.PriceBasis,i.PriceUnit,i.AdjustmentBasis
             EXCEPT SELECT o.DatasetCode,o.MarketId,o.DataKind,o.PriceBasis,o.PriceUnit,o.AdjustmentBasis))
  THROW 51007,N'Dataset semantics are immutable once prices or model runs depend on them; create a new dataset.',1;
 IF EXISTS(SELECT 1 FROM inserted i JOIN deleted o ON o.DatasetId=i.DatasetId
  WHERE EXISTS(SELECT 1 FROM dbo.ModelRun r WHERE r.DatasetId=i.DatasetId)
  AND EXISTS(SELECT i.UniverseIndexId EXCEPT SELECT o.UniverseIndexId))
  THROW 51007,N'The point-in-time universe of a dataset with model runs is immutable.',1;
 IF EXISTS(SELECT 1 FROM inserted i JOIN deleted o ON o.DatasetId=i.DatasetId
  WHERE (EXISTS(SELECT 1 FROM dbo.DailyPrice p WHERE p.DatasetId=i.DatasetId) OR EXISTS(SELECT 1 FROM dbo.ModelRun r WHERE r.DatasetId=i.DatasetId))
  AND i.DataKind<>'REAL_MARKET' AND i.ObservedThrough<>o.ObservedThrough)
  THROW 51007,N'ObservedThrough of a research dataset is immutable; create a new dataset.',1;
 IF EXISTS(SELECT 1 FROM inserted i JOIN deleted o ON o.DatasetId=i.DatasetId
  WHERE i.DataKind='REAL_MARKET' AND i.ObservedThrough<o.ObservedThrough)
  THROW 51007,N'ObservedThrough of a live market dataset may only move forward.',1;
END
GO
-- Model runs are the research feature: they may never be attached to a public market dataset.
CREATE OR ALTER TRIGGER dbo.tr_ModelRun_Guard ON dbo.ModelRun AFTER INSERT,UPDATE AS
BEGIN
 SET NOCOUNT ON;
 IF EXISTS(SELECT 1 FROM inserted i JOIN dbo.Dataset d ON d.DatasetId=i.DatasetId WHERE d.DataKind='REAL_MARKET')
  THROW 51005,N'Model runs are only allowed on research datasets (SYNTHETIC / REAL_PRIVATE).',1;
 IF EXISTS(SELECT 1 FROM inserted i JOIN dbo.Dataset d ON d.DatasetId=i.DatasetId
  WHERE (d.DataKind='SYNTHETIC' AND i.EvaluationClass<>'SYNTHETIC_TEST') OR (d.DataKind='REAL_PRIVATE' AND i.EvaluationClass<>'RETROSPECTIVE_OOS'))
  THROW 51005,N'Run class does not match the dataset kind.',1;
 IF EXISTS(SELECT 1 FROM inserted i JOIN deleted o ON o.RunId=i.RunId WHERE EXISTS(SELECT 1 FROM dbo.ForecastOrigin p WHERE p.RunId=i.RunId)
  AND EXISTS(SELECT i.RunCode,i.ModelId,i.DatasetId,i.TargetId,i.TrainStart,i.TrainEnd,i.ValidationEnd,i.SelectedC,i.Threshold,i.EvaluationClass,i.SourceRun,i.CompletedAt
             EXCEPT SELECT o.RunCode,o.ModelId,o.DatasetId,o.TargetId,o.TrainStart,o.TrainEnd,o.ValidationEnd,o.SelectedC,o.Threshold,o.EvaluationClass,o.SourceRun,o.CompletedAt))
  THROW 51006,N'A run with stored forecasts is immutable; create a new run.',1;
END
GO
------------------------------------------------------------------ 2. Workstation tables
-- Tickers the synchronization worker may retrieve. Seeded from the provider's published VN30 list
-- (GET /v4/stocks?q=indexCode:VN30, retrieved 2026-12-19). A watchlist, NOT a membership claim.
IF OBJECT_ID(N'app.ProviderInstrument',N'U') IS NULL
CREATE TABLE app.ProviderInstrument(
    Ticker varchar(20) NOT NULL CONSTRAINT PK_ProviderInstrument PRIMARY KEY,
    InstrumentName nvarchar(200) NOT NULL,
    IsEnabled bit NOT NULL CONSTRAINT DF_ProviderInstrument_Enabled DEFAULT(1),
    AddedAt datetime2(0) NOT NULL CONSTRAINT DF_ProviderInstrument_AddedAt DEFAULT(SYSUTCDATETIME()),
    CONSTRAINT CK_ProviderInstrument_Ticker CHECK (Ticker LIKE '[A-Z0-9]%' AND LEN(Ticker) BETWEEN 2 AND 20)
);
GO
-- One configuration row per real-market dataset (automatic synchronization, interval, backfill start).
IF OBJECT_ID(N'app.SyncSettings',N'U') IS NULL
CREATE TABLE app.SyncSettings(
    DatasetId int NOT NULL CONSTRAINT PK_SyncSettings PRIMARY KEY CONSTRAINT FK_SyncSettings_Dataset REFERENCES dbo.Dataset(DatasetId),
    AutoEnabled bit NOT NULL CONSTRAINT DF_SyncSettings_Auto DEFAULT(1),
    IntervalMinutes int NOT NULL CONSTRAINT DF_SyncSettings_Interval DEFAULT(60),
    BackfillStartDate date NOT NULL CONSTRAINT DF_SyncSettings_Backfill DEFAULT '2024-01-01',
    UpdatedAt datetime2(0) NOT NULL CONSTRAINT DF_SyncSettings_UpdatedAt DEFAULT(SYSUTCDATETIME()),
    UpdatedBy sysname NOT NULL CONSTRAINT DF_SyncSettings_UpdatedBy DEFAULT(SUSER_SNAME()),
    CONSTRAINT CK_SyncSettings_Interval CHECK (IntervalMinutes BETWEEN 5 AND 1440)
);
GO
-- One row per synchronization attempt; linked to the row-level import ledger (ImportBatch) when data landed.
IF OBJECT_ID(N'app.SyncRun',N'U') IS NULL
CREATE TABLE app.SyncRun(
    SyncRunId int IDENTITY(1,1) NOT NULL CONSTRAINT PK_SyncRun PRIMARY KEY,
    DatasetId int NOT NULL CONSTRAINT FK_SyncRun_Dataset REFERENCES dbo.Dataset(DatasetId),
    Mode varchar(12) NOT NULL,
    Status varchar(12) NOT NULL,
    Provider varchar(60) NOT NULL CONSTRAINT DF_SyncRun_Provider DEFAULT('VNDIRECT'),
    RequestedFrom date NULL,
    RequestedTo date NULL,
    TickersRequested int NOT NULL CONSTRAINT DF_SyncRun_TickReq DEFAULT(0),
    TickersSucceeded int NOT NULL CONSTRAINT DF_SyncRun_TickOk DEFAULT(0),
    RowsFetched int NOT NULL CONSTRAINT DF_SyncRun_Fetched DEFAULT(0),
    RowsInserted int NOT NULL CONSTRAINT DF_SyncRun_Inserted DEFAULT(0),
    RowsAlreadyPresent int NOT NULL CONSTRAINT DF_SyncRun_Present DEFAULT(0),
    RowsRejected int NOT NULL CONSTRAINT DF_SyncRun_Rejected DEFAULT(0),
    BatchId int NULL,
    StartedAt datetime2(0) NOT NULL CONSTRAINT DF_SyncRun_Started DEFAULT(SYSUTCDATETIME()),
    FinishedAt datetime2(0) NULL,
    ErrorMessage nvarchar(1000) NULL,
    TriggeredBy sysname NOT NULL CONSTRAINT DF_SyncRun_By DEFAULT(SUSER_SNAME()),
    CONSTRAINT CK_SyncRun_Mode CHECK (Mode IN ('MANUAL','BACKFILL','SCHEDULED')),
    CONSTRAINT CK_SyncRun_Status CHECK (Status IN ('RUNNING','SUCCESS','PARTIAL','FAILED','SKIPPED')),
    CONSTRAINT CK_SyncRun_Counts CHECK (TickersRequested>=0 AND TickersSucceeded>=0 AND RowsFetched>=0 AND RowsInserted>=0 AND RowsAlreadyPresent>=0 AND RowsRejected>=0),
    CONSTRAINT CK_SyncRun_Finish CHECK ((Status='RUNNING' AND FinishedAt IS NULL) OR (Status<>'RUNNING' AND FinishedAt IS NOT NULL)),
    CONSTRAINT CK_SyncRun_Failure CHECK (Status<>'FAILED' OR ErrorMessage IS NOT NULL),
    CONSTRAINT FK_SyncRun_Batch FOREIGN KEY(DatasetId,BatchId) REFERENCES dbo.ImportBatch(DatasetId,BatchId)
);
GO
IF COL_LENGTH(N'app.SyncRun',N'Provider') IS NULL
    ALTER TABLE app.SyncRun ADD Provider varchar(60) NOT NULL CONSTRAINT DF_SyncRun_Provider DEFAULT('VNDIRECT');
GO
IF NOT EXISTS(SELECT 1 FROM sys.indexes WHERE object_id=OBJECT_ID(N'app.SyncRun') AND name=N'UX_SyncRun_Active')
    CREATE UNIQUE INDEX UX_SyncRun_Active ON app.SyncRun(DatasetId) WHERE Status='RUNNING';
IF NOT EXISTS(SELECT 1 FROM sys.indexes WHERE object_id=OBJECT_ID(N'app.SyncRun') AND name=N'IX_SyncRun_Recent')
    CREATE INDEX IX_SyncRun_Recent ON app.SyncRun(DatasetId,StartedAt DESC) INCLUDE(Status,Mode,RowsInserted,RowsRejected,BatchId);
GO
-- Metadata for the two-step import (preview then confirm). Rows stay in stg.DailyPriceImport until the
-- authoritative dbo.usp_ImportDailyPrices call; this table remembers the checksum and the uploaded file name.
IF OBJECT_ID(N'app.ImportPreview',N'U') IS NULL
CREATE TABLE app.ImportPreview(
    Token uniqueidentifier NOT NULL CONSTRAINT PK_ImportPreview PRIMARY KEY,
    DatasetId int NOT NULL CONSTRAINT FK_ImportPreview_Dataset REFERENCES dbo.Dataset(DatasetId),
    FileName nvarchar(200) NOT NULL,
    FileSha256 char(64) NOT NULL,
    RowCnt int NOT NULL,
    OnReject varchar(5) NOT NULL,
    CreatedAt datetime2(0) NOT NULL CONSTRAINT DF_ImportPreview_Created DEFAULT(SYSUTCDATETIME()),
    CreatedBy sysname NOT NULL CONSTRAINT DF_ImportPreview_By DEFAULT(SUSER_SNAME()),
    ExpiresAt datetime2(0) NOT NULL,
    CONSTRAINT CK_ImportPreview_Reject CHECK (OnReject IN ('ABORT','SKIP')),
    CONSTRAINT CK_ImportPreview_Rows CHECK (RowCnt>0),
    CONSTRAINT CK_ImportPreview_Sha CHECK (LEN(FileSha256)=64 AND FileSha256 NOT LIKE '%[^0-9a-f]%')
);
GO
-- Isolated sandbox for the COMMIT demonstration. The ROLLBACK demonstrations never leave a row anywhere.
IF OBJECT_ID(N'app.TransactionDemoLog',N'U') IS NULL
CREATE TABLE app.TransactionDemoLog(
    DemoId int IDENTITY(1,1) NOT NULL CONSTRAINT PK_TransactionDemoLog PRIMARY KEY,
    DemoKey varchar(40) NOT NULL,
    Note nvarchar(200) NOT NULL,
    CreatedAt datetime2(0) NOT NULL CONSTRAINT DF_TransactionDemoLog_Created DEFAULT(SYSUTCDATETIME()),
    CONSTRAINT CK_TransactionDemoLog_Key CHECK (LEN(DemoKey)>0)
);
GO
IF OBJECT_ID(N'app.WorkerHeartbeat',N'U') IS NULL
CREATE TABLE app.WorkerHeartbeat(
    WorkerName varchar(40) NOT NULL CONSTRAINT PK_WorkerHeartbeat PRIMARY KEY,
    LastSeenAt datetime2(0) NOT NULL,
    Status varchar(20) NOT NULL,
    Note nvarchar(400) NULL,
    CONSTRAINT CK_WorkerHeartbeat_Status CHECK (Status IN ('STARTING','IDLE','SYNCING','STOPPED','ERROR'))
);
GO
------------------------------------------------------------------ 3. Catalogue tables behind the SQL library, procedure, function and view pages
-- The SQL text of every library query is stored here (DBA-owned). The application never accepts SQL text
-- from a client: it sends a QueryId plus typed parameter values.
IF OBJECT_ID(N'app.QueryLibrary',N'U') IS NULL
CREATE TABLE app.QueryLibrary(
    QueryId varchar(10) NOT NULL CONSTRAINT PK_QueryLibrary PRIMARY KEY,
    Category varchar(40) NOT NULL,
    Title nvarchar(200) NOT NULL,
    Objective nvarchar(600) NOT NULL,
    Concepts nvarchar(300) NOT NULL,
    SqlText nvarchar(max) NOT NULL,
    ParamsJson nvarchar(max) NOT NULL,
    SourceRef varchar(40) NOT NULL,
    SortOrder int NOT NULL,
    CONSTRAINT UQ_QueryLibrary_Sort UNIQUE(SortOrder),
    CONSTRAINT CK_QueryLibrary_SelectOnly CHECK (LTRIM(SqlText) LIKE 'SELECT%' OR LTRIM(SqlText) LIKE 'WITH%')
);
GO
IF OBJECT_ID(N'app.ProcedureInfo',N'U') IS NULL
CREATE TABLE app.ProcedureInfo(
    ProcedureName sysname NOT NULL CONSTRAINT PK_ProcedureInfo PRIMARY KEY,
    Title nvarchar(160) NOT NULL,
    Purpose nvarchar(700) NOT NULL,
    ParametersNote nvarchar(500) NOT NULL,
    ResultNote nvarchar(500) NOT NULL,
    TransactionNote nvarchar(400) NOT NULL,
    ErrorNote nvarchar(500) NOT NULL,
    SortOrder int NOT NULL,
    CONSTRAINT UQ_ProcedureInfo_Sort UNIQUE(SortOrder)
);
GO
IF OBJECT_ID(N'app.FunctionInfo',N'U') IS NULL
CREATE TABLE app.FunctionInfo(
    FunctionName sysname NOT NULL CONSTRAINT PK_FunctionInfo PRIMARY KEY,
    Title nvarchar(160) NOT NULL,
    Purpose nvarchar(700) NOT NULL,
    ParametersNote nvarchar(500) NOT NULL,
    ResultNote nvarchar(400) NOT NULL,
    ExampleSql nvarchar(700) NOT NULL,
    SortOrder int NOT NULL,
    CONSTRAINT UQ_FunctionInfo_Sort UNIQUE(SortOrder)
);
GO
IF OBJECT_ID(N'app.ViewInfo',N'U') IS NULL
CREATE TABLE app.ViewInfo(
    ViewName sysname NOT NULL CONSTRAINT PK_ViewInfo PRIMARY KEY,
    Title nvarchar(160) NOT NULL,
    Purpose nvarchar(700) NOT NULL,
    SupportsDatasetFilter bit NOT NULL CONSTRAINT DF_ViewInfo_Dataset DEFAULT(0),
    SortOrder int NOT NULL,
    CONSTRAINT UQ_ViewInfo_Sort UNIQUE(SortOrder)
);
GO
------------------------------------------------------------------ 4. Read-only metadata visibility for the application reader
-- VIEW DEFINITION lets the reader SEE object metadata (names, columns, definitions). It grants no data access:
-- the reader still cannot SELECT a base table (checked by APP-06 and by the workstation suite).
GRANT VIEW DEFINITION TO ml_research_analyst;
GO
IF NOT EXISTS(SELECT 1 FROM sys.extended_properties WHERE class=0 AND name=N'MarketLabWorkstation')
    EXEC sys.sp_addextendedproperty @name=N'MarketLabWorkstation',@value=N'1.0';
ELSE
    EXEC sys.sp_updateextendedproperty @name=N'MarketLabWorkstation',@value=N'1.0';
GO
PRINT N'MarketLab workstation schema installed (schema app).';
GO
