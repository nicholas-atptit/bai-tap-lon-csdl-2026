/* MarketLab - V001: schemas and tables (SQL Server 2019+).
   dbo = business data, ops = operational records, stg = upload staging, app = application metadata.
   Every table is in 3NF; the reasoning per table is in docs/NORMALIZATION.md. */
SET NOCOUNT ON; SET XACT_ABORT ON;
GO
CREATE SCHEMA ops AUTHORIZATION dbo;
GO
CREATE SCHEMA stg AUTHORIZATION dbo;
GO
CREATE SCHEMA app AUTHORIZATION dbo;
GO
CREATE TABLE ops.SchemaVersion(
  ScriptName  varchar(100) NOT NULL CONSTRAINT PK_SchemaVersion PRIMARY KEY,
  Checksum    char(64)     NOT NULL,
  AppliedAt   datetime2(0) NOT NULL CONSTRAINT DF_SchemaVersion_AppliedAt DEFAULT SYSUTCDATETIME()
);
GO
CREATE TABLE dbo.Exchange(
  ExchangeId         int IDENTITY(1,1) NOT NULL CONSTRAINT PK_Exchange PRIMARY KEY,
  ExchangeCode       varchar(10)   NOT NULL CONSTRAINT UQ_Exchange_Code UNIQUE,
  ExchangeName       nvarchar(100) NOT NULL,
  CurrencyCode       char(3)       NOT NULL CONSTRAINT DF_Exchange_Currency DEFAULT 'VND',
  DailyPriceLimitPct decimal(4,2)  NOT NULL,
  CONSTRAINT CK_Exchange_Currency CHECK (CurrencyCode LIKE '[A-Z][A-Z][A-Z]'),
  CONSTRAINT CK_Exchange_Limit CHECK (DailyPriceLimitPct > 0 AND DailyPriceLimitPct <= 30)
);
GO
CREATE TABLE dbo.Industry(
  IndustryId       int IDENTITY(1,1) NOT NULL CONSTRAINT PK_Industry PRIMARY KEY,
  IcbCode          char(4)       NOT NULL CONSTRAINT UQ_Industry_IcbCode UNIQUE,
  NameEn           nvarchar(100) NOT NULL,
  NameVi           nvarchar(100) NOT NULL,
  ParentIndustryId int NULL CONSTRAINT FK_Industry_Parent REFERENCES dbo.Industry(IndustryId),
  CONSTRAINT CK_Industry_IcbCode CHECK (IcbCode LIKE '[0-9][0-9][0-9][0-9]'),
  CONSTRAINT CK_Industry_NotOwnParent CHECK (ParentIndustryId <> IndustryId)
);
GO
CREATE TABLE dbo.Instrument(
  InstrumentId  int IDENTITY(1,1) NOT NULL CONSTRAINT PK_Instrument PRIMARY KEY,
  ExchangeId    int           NOT NULL CONSTRAINT FK_Instrument_Exchange REFERENCES dbo.Exchange(ExchangeId),
  Ticker        varchar(10)   NOT NULL,
  CompanyNameVi nvarchar(200) NOT NULL,
  CompanyNameEn nvarchar(200) NULL,
  ShortName     nvarchar(100) NULL,
  Isin          char(12)      NULL,
  ListedDate    date          NULL,
  IndustryId    int           NULL CONSTRAINT FK_Instrument_Industry REFERENCES dbo.Industry(IndustryId),
  IsTracked     bit           NOT NULL CONSTRAINT DF_Instrument_IsTracked DEFAULT 1,
  CreatedAt     datetime2(0)  NOT NULL CONSTRAINT DF_Instrument_CreatedAt DEFAULT SYSUTCDATETIME(),
  CONSTRAINT UQ_Instrument_Ticker UNIQUE (ExchangeId, Ticker),
  CONSTRAINT CK_Instrument_Ticker CHECK (LEN(Ticker) >= 3 AND Ticker NOT LIKE '%[^A-Z0-9]%')
);
GO
CREATE TABLE dbo.DataSource(
  SourceId    int IDENTITY(1,1) NOT NULL CONSTRAINT PK_DataSource PRIMARY KEY,
  SourceCode  varchar(20)   NOT NULL CONSTRAINT UQ_DataSource_Code UNIQUE,
  SourceName  nvarchar(100) NOT NULL,
  SourceKind  varchar(20)   NOT NULL,
  Url         nvarchar(400) NULL,
  UsageNote   nvarchar(400) NOT NULL,
  CONSTRAINT CK_DataSource_Kind CHECK (SourceKind IN ('PROVIDER','DISCLOSURE','USER_UPLOAD'))
);
GO
CREATE TABLE dbo.Dataset(
  DatasetId       int IDENTITY(1,1) NOT NULL CONSTRAINT PK_Dataset PRIMARY KEY,
  DatasetCode     varchar(30)   NOT NULL CONSTRAINT UQ_Dataset_Code UNIQUE,
  SourceId        int           NOT NULL CONSTRAINT FK_Dataset_Source REFERENCES dbo.DataSource(SourceId),
  AdjustmentBasis varchar(12)   NOT NULL CONSTRAINT DF_Dataset_Adjustment DEFAULT 'UNKNOWN',
  PriceUnit       nvarchar(60)  NOT NULL,
  Description     nvarchar(400) NOT NULL,
  CreatedAt       datetime2(0)  NOT NULL CONSTRAINT DF_Dataset_CreatedAt DEFAULT SYSUTCDATETIME(),
  CONSTRAINT CK_Dataset_Adjustment CHECK (AdjustmentBasis IN ('ADJUSTED','UNADJUSTED','UNKNOWN'))
);
GO
CREATE TABLE dbo.MarketIndex(
  IndexId    int IDENTITY(1,1) NOT NULL CONSTRAINT PK_MarketIndex PRIMARY KEY,
  ExchangeId int           NOT NULL CONSTRAINT FK_MarketIndex_Exchange REFERENCES dbo.Exchange(ExchangeId),
  IndexCode  varchar(10)   NOT NULL CONSTRAINT UQ_MarketIndex_Code UNIQUE,
  IndexName  nvarchar(100) NOT NULL,
  SourceId   int           NOT NULL CONSTRAINT FK_MarketIndex_Source REFERENCES dbo.DataSource(SourceId)
);
GO
CREATE TABLE dbo.IndexSnapshot(
  SnapshotId   int IDENTITY(1,1) NOT NULL CONSTRAINT PK_IndexSnapshot PRIMARY KEY,
  IndexId      int           NOT NULL CONSTRAINT FK_IndexSnapshot_Index REFERENCES dbo.MarketIndex(IndexId),
  AsOfDate     date          NOT NULL,
  SourceId     int           NOT NULL CONSTRAINT FK_IndexSnapshot_Source REFERENCES dbo.DataSource(SourceId),
  EvidenceNote nvarchar(500) NOT NULL,
  RecordedAt   datetime2(0)  NOT NULL CONSTRAINT DF_IndexSnapshot_RecordedAt DEFAULT SYSUTCDATETIME(),
  CONSTRAINT UQ_IndexSnapshot UNIQUE (IndexId, AsOfDate, SourceId)
);
GO
CREATE TABLE dbo.IndexSnapshotMember(
  SnapshotId   int NOT NULL CONSTRAINT FK_SnapshotMember_Snapshot REFERENCES dbo.IndexSnapshot(SnapshotId),
  InstrumentId int NOT NULL CONSTRAINT FK_SnapshotMember_Instrument REFERENCES dbo.Instrument(InstrumentId),
  CONSTRAINT PK_IndexSnapshotMember PRIMARY KEY (SnapshotId, InstrumentId)
);
GO
CREATE TABLE dbo.TradingSession(
  ExchangeId int  NOT NULL CONSTRAINT FK_TradingSession_Exchange REFERENCES dbo.Exchange(ExchangeId),
  TradeDate  date NOT NULL,
  SourceId   int  NOT NULL CONSTRAINT FK_TradingSession_Source REFERENCES dbo.DataSource(SourceId),
  CONSTRAINT PK_TradingSession PRIMARY KEY (ExchangeId, TradeDate),
  -- 1900-01-01 was a Monday, so the remainder is 0..4 for Monday..Friday (independent of DATEFIRST).
  CONSTRAINT CK_TradingSession_Weekday CHECK (DATEDIFF(day, '19000101', TradeDate) % 7 < 5)
);
GO
CREATE TABLE dbo.IndexPrice(
  IndexId    int           NOT NULL CONSTRAINT FK_IndexPrice_Index REFERENCES dbo.MarketIndex(IndexId),
  TradeDate  date          NOT NULL,
  OpenValue  decimal(18,4) NOT NULL,
  HighValue  decimal(18,4) NOT NULL,
  LowValue   decimal(18,4) NOT NULL,
  CloseValue decimal(18,4) NOT NULL,
  Volume     bigint        NOT NULL,
  CONSTRAINT PK_IndexPrice PRIMARY KEY (IndexId, TradeDate),
  CONSTRAINT CK_IndexPrice_OHLC CHECK (LowValue > 0 AND HighValue >= OpenValue AND HighValue >= CloseValue
                                       AND LowValue <= OpenValue AND LowValue <= CloseValue),
  CONSTRAINT CK_IndexPrice_Volume CHECK (Volume >= 0)
);
GO
CREATE TABLE ops.ImportBatch(
  BatchId             int IDENTITY(1,1) NOT NULL CONSTRAINT PK_ImportBatch PRIMARY KEY,
  DatasetId           int           NOT NULL CONSTRAINT FK_ImportBatch_Dataset REFERENCES dbo.Dataset(DatasetId),
  Channel             varchar(16)   NOT NULL,
  SourceLabel         nvarchar(200) NOT NULL,
  ContentSha256       char(64)      NOT NULL,
  RowsReceived        int           NOT NULL CONSTRAINT DF_ImportBatch_Received DEFAULT 0,
  RowsAccepted        int           NOT NULL CONSTRAINT DF_ImportBatch_Accepted DEFAULT 0,
  RowsDuplicate       int           NOT NULL CONSTRAINT DF_ImportBatch_Duplicate DEFAULT 0,
  RowsFlagged         int           NOT NULL CONSTRAINT DF_ImportBatch_Flagged DEFAULT 0,
  RowsRejected        int           NOT NULL CONSTRAINT DF_ImportBatch_Rejected DEFAULT 0,
  Status              varchar(8)    NOT NULL,
  FailureReason       nvarchar(400) NULL,
  CreatedAt           datetime2(0)  NOT NULL CONSTRAINT DF_ImportBatch_CreatedAt DEFAULT SYSUTCDATETIME(),
  CreatedBy           sysname       NOT NULL CONSTRAINT DF_ImportBatch_CreatedBy DEFAULT ORIGINAL_LOGIN(),
  CONSTRAINT UQ_ImportBatch_Dataset UNIQUE (DatasetId, BatchId),
  CONSTRAINT CK_ImportBatch_Channel CHECK (Channel IN ('PROVIDER_SYNC','FILE_UPLOAD')),
  CONSTRAINT CK_ImportBatch_Status CHECK (Status IN ('LOADED','FAILED')),
  CONSTRAINT CK_ImportBatch_Failure CHECK ((Status = 'FAILED' AND FailureReason IS NOT NULL) OR (Status = 'LOADED' AND FailureReason IS NULL)),
  CONSTRAINT CK_ImportBatch_Counts CHECK (RowsReceived >= 0 AND RowsAccepted >= 0 AND RowsDuplicate >= 0 AND RowsFlagged >= 0 AND RowsRejected >= 0),
  CONSTRAINT CK_ImportBatch_Reconcile CHECK (Status <> 'LOADED' OR RowsReceived = RowsAccepted + RowsDuplicate + RowsFlagged + RowsRejected),
  CONSTRAINT CK_ImportBatch_Sha CHECK (LEN(ContentSha256) = 64 AND ContentSha256 NOT LIKE '%[^0-9a-f]%')
);
GO
CREATE TABLE ops.ImportReject(
  BatchId      int           NOT NULL CONSTRAINT FK_ImportReject_Batch REFERENCES ops.ImportBatch(BatchId),
  RowNumber    int           NOT NULL,
  ReasonCode   varchar(24)   NOT NULL,
  ReasonDetail nvarchar(300) NULL,
  RawRecord    nvarchar(500) NOT NULL,
  CONSTRAINT PK_ImportReject PRIMARY KEY (BatchId, RowNumber),
  CONSTRAINT CK_ImportReject_Row CHECK (RowNumber > 0),
  CONSTRAINT CK_ImportReject_Reason CHECK (ReasonCode IN ('UNKNOWN_TICKER','BAD_DATE','BAD_NUMBER','NEGATIVE_VOLUME',
    'OHLC_INVALID','NOT_TRADING_DAY','CONFLICT_IN_FILE','CONFLICT_EXISTING'))
);
GO
CREATE TABLE dbo.DailyPrice(
  DatasetId    int           NOT NULL CONSTRAINT FK_DailyPrice_Dataset REFERENCES dbo.Dataset(DatasetId),
  InstrumentId int           NOT NULL CONSTRAINT FK_DailyPrice_Instrument REFERENCES dbo.Instrument(InstrumentId),
  TradeDate    date          NOT NULL,
  OpenPrice    decimal(18,4) NOT NULL,
  HighPrice    decimal(18,4) NOT NULL,
  LowPrice     decimal(18,4) NOT NULL,
  ClosePrice   decimal(18,4) NOT NULL,
  Volume       bigint        NOT NULL,
  BatchId      int           NOT NULL,
  CONSTRAINT PK_DailyPrice PRIMARY KEY (DatasetId, InstrumentId, TradeDate),
  CONSTRAINT FK_DailyPrice_Batch FOREIGN KEY (DatasetId, BatchId) REFERENCES ops.ImportBatch(DatasetId, BatchId),
  CONSTRAINT CK_DailyPrice_Positive CHECK (OpenPrice > 0 AND HighPrice > 0 AND LowPrice > 0 AND ClosePrice > 0),
  CONSTRAINT CK_DailyPrice_OHLC CHECK (HighPrice >= OpenPrice AND HighPrice >= ClosePrice AND HighPrice >= LowPrice
                                       AND LowPrice <= OpenPrice AND LowPrice <= ClosePrice),
  CONSTRAINT CK_DailyPrice_Volume CHECK (Volume >= 0)
);
GO
CREATE TABLE ops.PriceRevision(
  RevisionId   int IDENTITY(1,1) NOT NULL CONSTRAINT PK_PriceRevision PRIMARY KEY,
  DatasetId    int           NOT NULL,
  InstrumentId int           NOT NULL,
  TradeDate    date          NOT NULL,
  OldOpen decimal(18,4) NOT NULL, OldHigh decimal(18,4) NOT NULL, OldLow decimal(18,4) NOT NULL, OldClose decimal(18,4) NOT NULL, OldVolume bigint NOT NULL,
  NewOpen decimal(18,4) NOT NULL, NewHigh decimal(18,4) NOT NULL, NewLow decimal(18,4) NOT NULL, NewClose decimal(18,4) NOT NULL, NewVolume bigint NOT NULL,
  Status       varchar(10)   NOT NULL CONSTRAINT DF_PriceRevision_Status DEFAULT 'PENDING',
  DetectedAt   datetime2(0)  NOT NULL CONSTRAINT DF_PriceRevision_DetectedAt DEFAULT SYSUTCDATETIME(),
  ResolvedAt   datetime2(0)  NULL,
  ResolvedBy   sysname       NULL,
  CONSTRAINT FK_PriceRevision_Price FOREIGN KEY (DatasetId, InstrumentId, TradeDate) REFERENCES dbo.DailyPrice(DatasetId, InstrumentId, TradeDate),
  CONSTRAINT CK_PriceRevision_Status CHECK (Status IN ('PENDING','APPLIED','DISMISSED')),
  CONSTRAINT CK_PriceRevision_Resolved CHECK ((Status = 'PENDING' AND ResolvedAt IS NULL) OR (Status <> 'PENDING' AND ResolvedAt IS NOT NULL))
);
GO
CREATE TABLE ops.SyncSchedule(
  DatasetId        int          NOT NULL CONSTRAINT PK_SyncSchedule PRIMARY KEY CONSTRAINT FK_SyncSchedule_Dataset REFERENCES dbo.Dataset(DatasetId),
  IsEnabled        bit          NOT NULL CONSTRAINT DF_SyncSchedule_Enabled DEFAULT 1,
  IntervalMinutes  int          NOT NULL CONSTRAINT DF_SyncSchedule_Interval DEFAULT 60,
  HistoryStartDate date         NOT NULL CONSTRAINT DF_SyncSchedule_Start DEFAULT '2023-01-01',
  UpdatedAt        datetime2(0) NOT NULL CONSTRAINT DF_SyncSchedule_UpdatedAt DEFAULT SYSUTCDATETIME(),
  CONSTRAINT CK_SyncSchedule_Interval CHECK (IntervalMinutes BETWEEN 15 AND 1440),
  CONSTRAINT CK_SyncSchedule_Start CHECK (HistoryStartDate >= '2015-01-01')
);
GO
CREATE TABLE ops.SyncJob(
  JobId         int IDENTITY(1,1) NOT NULL CONSTRAINT PK_SyncJob PRIMARY KEY,
  DatasetId     int            NOT NULL CONSTRAINT FK_SyncJob_Dataset REFERENCES dbo.Dataset(DatasetId),
  Mode          varchar(12)    NOT NULL,
  Status        varchar(10)    NOT NULL CONSTRAINT DF_SyncJob_Status DEFAULT 'RUNNING',
  RequestedFrom date           NOT NULL,
  RequestedTo   date           NOT NULL,
  BatchId       int            NULL,
  StartedAt     datetime2(0)   NOT NULL CONSTRAINT DF_SyncJob_StartedAt DEFAULT SYSUTCDATETIME(),
  FinishedAt    datetime2(0)   NULL,
  ErrorMessage  nvarchar(1000) NULL,
  CONSTRAINT FK_SyncJob_Batch FOREIGN KEY (DatasetId, BatchId) REFERENCES ops.ImportBatch(DatasetId, BatchId),
  CONSTRAINT CK_SyncJob_Mode CHECK (Mode IN ('MANUAL','SCHEDULED','BACKFILL')),
  CONSTRAINT CK_SyncJob_Status CHECK (Status IN ('RUNNING','SUCCEEDED','PARTIAL','FAILED')),
  CONSTRAINT CK_SyncJob_Range CHECK (RequestedTo >= RequestedFrom),
  CONSTRAINT CK_SyncJob_Finished CHECK ((Status = 'RUNNING' AND FinishedAt IS NULL) OR (Status <> 'RUNNING' AND FinishedAt IS NOT NULL))
);
GO
CREATE TABLE ops.SyncJobItem(
  JobId        int            NOT NULL CONSTRAINT FK_SyncJobItem_Job REFERENCES ops.SyncJob(JobId),
  InstrumentId int            NOT NULL CONSTRAINT FK_SyncJobItem_Instrument REFERENCES dbo.Instrument(InstrumentId),
  Status       varchar(8)     NOT NULL,
  RowsFetched  int            NOT NULL CONSTRAINT DF_SyncJobItem_Fetched DEFAULT 0,
  RowsInserted int            NOT NULL CONSTRAINT DF_SyncJobItem_Inserted DEFAULT 0,
  RowsFlagged  int            NOT NULL CONSTRAINT DF_SyncJobItem_Flagged DEFAULT 0,
  RowsRejected int            NOT NULL CONSTRAINT DF_SyncJobItem_Rejected DEFAULT 0,
  LastBarDate  date           NULL,
  ErrorMessage nvarchar(400)  NULL,
  CONSTRAINT PK_SyncJobItem PRIMARY KEY (JobId, InstrumentId),
  CONSTRAINT CK_SyncJobItem_Status CHECK (Status IN ('OK','NO_DATA','FAILED')),
  CONSTRAINT CK_SyncJobItem_Counts CHECK (RowsFetched >= 0 AND RowsInserted >= 0 AND RowsFlagged >= 0 AND RowsRejected >= 0)
);
GO
CREATE TABLE ops.WorkerHeartbeat(
  WorkerName varchar(40)   NOT NULL CONSTRAINT PK_WorkerHeartbeat PRIMARY KEY,
  Status     varchar(10)   NOT NULL,
  LastSeenAt datetime2(0)  NOT NULL CONSTRAINT DF_WorkerHeartbeat_LastSeen DEFAULT SYSUTCDATETIME(),
  Note       nvarchar(300) NULL,
  CONSTRAINT CK_WorkerHeartbeat_Status CHECK (Status IN ('IDLE','SYNCING','STOPPED','ERROR'))
);
GO
CREATE TABLE stg.PriceImport(
  StageKey   uniqueidentifier NOT NULL,
  RowNumber  int              NOT NULL,
  Ticker     varchar(40)      NULL,
  TradeDate  varchar(30)      NULL,
  OpenPrice  varchar(40)      NULL,
  HighPrice  varchar(40)      NULL,
  LowPrice   varchar(40)      NULL,
  ClosePrice varchar(40)      NULL,
  Volume     varchar(40)      NULL,
  StagedAt   datetime2(0)     NOT NULL CONSTRAINT DF_PriceImport_StagedAt DEFAULT SYSUTCDATETIME(),
  CONSTRAINT PK_PriceImport PRIMARY KEY (StageKey, RowNumber)
);
GO
CREATE TABLE app.QueryCatalog(
  QueryId    char(3)        NOT NULL CONSTRAINT PK_QueryCatalog PRIMARY KEY,
  Title      nvarchar(120)  NOT NULL,
  Objective  nvarchar(400)  NOT NULL,
  Concepts   nvarchar(200)  NOT NULL,
  SqlText    nvarchar(max)  NOT NULL,
  ParamsJson nvarchar(max)  NOT NULL CONSTRAINT DF_QueryCatalog_Params DEFAULT N'[]',
  CONSTRAINT CK_QueryCatalog_Id CHECK (QueryId LIKE 'W[0-9][0-9]'),
  CONSTRAINT CK_QueryCatalog_Select CHECK (LTRIM(SqlText) LIKE 'SELECT%' OR LTRIM(SqlText) LIKE 'WITH%'),
  CONSTRAINT CK_QueryCatalog_Json CHECK (ISJSON(ParamsJson) = 1)
);
GO
CREATE TABLE app.TransactionDemo(
  DemoId    int IDENTITY(1,1) NOT NULL CONSTRAINT PK_TransactionDemo PRIMARY KEY,
  Note      nvarchar(100) NOT NULL,
  CreatedAt datetime2(0)  NOT NULL CONSTRAINT DF_TransactionDemo_CreatedAt DEFAULT SYSUTCDATETIME()
);
GO
