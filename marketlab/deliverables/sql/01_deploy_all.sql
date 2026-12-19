/* MarketLab - complete deployment script (generated from database/versioned and database/repeatable).
   Run in SSMS or:  sqlcmd -S localhost -E -C -b -I -i deploy_all.sql
   It creates the database [MarketLab_t_bootstrap_261220064108] only if it does not exist and refuses to run over an existing one. */
SET NOCOUNT ON;
GO
IF DB_ID(N'MarketLab_t_bootstrap_261220064108') IS NOT NULL THROW 50000, 'Database MarketLab_t_bootstrap_261220064108 already exists. Nothing was changed.', 1;
GO
CREATE DATABASE [MarketLab_t_bootstrap_261220064108];
GO
ALTER DATABASE [MarketLab_t_bootstrap_261220064108] SET READ_COMMITTED_SNAPSHOT ON;
GO
USE [MarketLab_t_bootstrap_261220064108];
GO
SET ANSI_NULLS ON; SET QUOTED_IDENTIFIER ON;
GO

/* ================= versioned/V001__tables.sql ================= */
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
INSERT ops.SchemaVersion(ScriptName, Checksum) VALUES ('V001__tables.sql', '055a8aff3d961839903f4de7fffe92aca480519fef45a94c404d6d21e98976e1');
GO

/* ================= versioned/V002__indexes.sql ================= */
/* MarketLab - V002: indexes. Primary keys and UNIQUE constraints already create their own indexes;
   each index below serves a named access path of the application. */
SET NOCOUNT ON;
GO
-- Price history of one instrument (Market Data page, fn_PriceHistory, vw_LatestPrice).
CREATE INDEX IX_DailyPrice_Instrument ON dbo.DailyPrice(InstrumentId, DatasetId, TradeDate) INCLUDE (ClosePrice, Volume);
-- Cross-section of one session or date window (turnover ranking, industry performance).
CREATE INDEX IX_DailyPrice_Date ON dbo.DailyPrice(DatasetId, TradeDate) INCLUDE (ClosePrice, Volume);
CREATE INDEX IX_Instrument_Industry ON dbo.Instrument(IndustryId);
CREATE INDEX IX_SnapshotMember_Instrument ON dbo.IndexSnapshotMember(InstrumentId);
CREATE INDEX IX_SyncJobItem_Instrument ON ops.SyncJobItem(InstrumentId, JobId);
GO
-- Filtered unique indexes: business rules that a plain UNIQUE constraint cannot express.
SET QUOTED_IDENTIFIER ON; SET ANSI_NULLS ON;
GO
CREATE UNIQUE INDEX UX_Instrument_Isin ON dbo.Instrument(Isin) WHERE Isin IS NOT NULL;
-- The same file cannot be loaded twice into one dataset.
CREATE UNIQUE INDEX UX_ImportBatch_Upload ON ops.ImportBatch(DatasetId, ContentSha256) WHERE Status = 'LOADED' AND Channel = 'FILE_UPLOAD';
-- At most one synchronization runs per dataset.
CREATE UNIQUE INDEX UX_SyncJob_Running ON ops.SyncJob(DatasetId) WHERE Status = 'RUNNING';
CREATE UNIQUE INDEX UX_SyncJob_Batch ON ops.SyncJob(BatchId) WHERE BatchId IS NOT NULL;
-- At most one open revision per stored price.
CREATE UNIQUE INDEX UX_PriceRevision_Pending ON ops.PriceRevision(DatasetId, InstrumentId, TradeDate) WHERE Status = 'PENDING';
GO
INSERT ops.SchemaVersion(ScriptName, Checksum) VALUES ('V002__indexes.sql', 'fd2dfe13299bf1e7504f6a0a6e0dd03f23ad8343e3c8d00a0da99c3df5ab0880');
GO

/* ================= versioned/V003__reference_data.sql ================= */
/* MarketLab - V003: fixed reference rows. Instruments, industries, index members and prices are NOT written here:
   they are loaded from the providers (see docs/DATA_SOURCES.md). */
SET NOCOUNT ON; SET XACT_ABORT ON;
SET QUOTED_IDENTIFIER ON; SET ANSI_NULLS ON;
GO
BEGIN TRANSACTION;

INSERT dbo.Exchange(ExchangeCode, ExchangeName, CurrencyCode, DailyPriceLimitPct) VALUES
 ('HOSE', N'Ho Chi Minh Stock Exchange', 'VND', 7.00),
 ('HNX',  N'Hanoi Stock Exchange',       'VND', 10.00);

INSERT dbo.DataSource(SourceCode, SourceName, SourceKind, Url, UsageNote) VALUES
 ('DNSE', N'DNSE (Entrade) chart API', 'PROVIDER', N'https://services.entrade.com.vn/chart-api/v2/ohlcs',
  N'Public endpoint without a key. Daily provider-adjusted prices. Stored for local academic use; redistribution rights are not established.'),
 ('VNDIRECT', N'VNDIRECT finfo API', 'PROVIDER', N'https://api-finfo.vndirect.com.vn/v4',
  N'Public endpoint without a key. Company reference data, ICB industries and current index constituents. Local academic use only.'),
 ('HOSE_DISCLOSURE', N'HOSE index constituent disclosure', 'DISCLOSURE', N'https://www.hsx.vn',
  N'Published constituent list transcribed by the project team.'),
 ('USER_UPLOAD', N'File uploaded by the application user', 'USER_UPLOAD', NULL,
  N'Supplied by the user and not verified against any provider.');

INSERT dbo.Dataset(DatasetCode, SourceId, AdjustmentBasis, PriceUnit, Description)
SELECT v.Code, s.SourceId, v.Basis, v.Unit, v.Descr
FROM (VALUES
  ('DNSE_EOD', 'DNSE', 'ADJUSTED', N'thousand VND per share',
   N'End-of-day open, high, low, close and volume of the tracked HOSE and HNX instruments.'),
  ('USER_UPLOADS', 'USER_UPLOAD', 'UNKNOWN', N'as supplied (unverified)',
   N'Rows imported from files chosen by the user. Kept apart from provider data.')
) v(Code, SourceCode, Basis, Unit, Descr)
JOIN dbo.DataSource s ON s.SourceCode = v.SourceCode;

INSERT dbo.MarketIndex(ExchangeId, IndexCode, IndexName, SourceId)
SELECT e.ExchangeId, v.Code, v.Name, s.SourceId
FROM (VALUES ('HOSE', 'VNINDEX', N'VN-Index'), ('HOSE', 'VN30', N'VN30 Index'),
             ('HNX', 'HNXINDEX', N'HNX-Index'), ('HNX', 'HNX30', N'HNX30 Index')) v(ExchangeCode, Code, Name)
JOIN dbo.Exchange e ON e.ExchangeCode = v.ExchangeCode
CROSS JOIN dbo.DataSource s
WHERE s.SourceCode = 'DNSE';

INSERT ops.SyncSchedule(DatasetId, IsEnabled, IntervalMinutes, HistoryStartDate)
SELECT DatasetId, 1, 60, '2023-01-01' FROM dbo.Dataset WHERE DatasetCode = 'DNSE_EOD';

INSERT ops.WorkerHeartbeat(WorkerName, Status, Note) VALUES ('sync-worker', 'STOPPED', N'Not started yet.');

COMMIT;
GO
INSERT ops.SchemaVersion(ScriptName, Checksum) VALUES ('V003__reference_data.sql', '229f979ced57927c22e5806f38a929d0af1e6ff9f5762b54e9bb8a08f374a848');
GO

/* ================= versioned/V004__vietnamese_reference_text.sql ================= */
/* MarketLab - V004: Vietnamese wording for the descriptive text of the fixed reference rows seeded by V003.
   Only display text changes. Codes, keys, figures and relationships are untouched. */
SET NOCOUNT ON; SET XACT_ABORT ON;
SET QUOTED_IDENTIFIER ON; SET ANSI_NULLS ON;
GO
BEGIN TRANSACTION;

UPDATE dbo.Exchange SET ExchangeName = N'Sở Giao dịch Chứng khoán Thành phố Hồ Chí Minh' WHERE ExchangeCode = 'HOSE';
UPDATE dbo.Exchange SET ExchangeName = N'Sở Giao dịch Chứng khoán Hà Nội' WHERE ExchangeCode = 'HNX';

UPDATE dbo.DataSource SET SourceName = N'API biểu đồ DNSE (Entrade)',
  UsageNote = N'API công khai, không cần khóa. Giá theo ngày do nhà cung cấp điều chỉnh. Chỉ lưu để học tập trên máy cục bộ; quyền phân phối lại chưa được xác lập.'
WHERE SourceCode = 'DNSE';
UPDATE dbo.DataSource SET SourceName = N'API finfo VNDIRECT',
  UsageNote = N'API công khai, không cần khóa. Thông tin doanh nghiệp, phân ngành ICB và thành phần chỉ số hiện hành. Chỉ dùng cục bộ cho học tập.'
WHERE SourceCode = 'VNDIRECT';
UPDATE dbo.DataSource SET SourceName = N'Công bố thành phần chỉ số của HOSE',
  UsageNote = N'Danh sách thành phần đã công bố, do nhóm thực hiện chép lại.'
WHERE SourceCode = 'HOSE_DISCLOSURE';
UPDATE dbo.DataSource SET SourceName = N'Tệp do người dùng tải lên',
  UsageNote = N'Do người dùng cung cấp, chưa được kiểm chứng với bất kỳ nhà cung cấp nào.'
WHERE SourceCode = 'USER_UPLOAD';

UPDATE dbo.Dataset SET PriceUnit = N'nghìn đồng/cổ phiếu',
  Description = N'Giá mở cửa, cao nhất, thấp nhất, đóng cửa và khối lượng cuối ngày của các mã HOSE, HNX đang theo dõi.'
WHERE DatasetCode = 'DNSE_EOD';
UPDATE dbo.Dataset SET PriceUnit = N'như trong tệp (chưa kiểm chứng)',
  Description = N'Các dòng nhập từ tệp do người dùng chọn. Lưu tách biệt với dữ liệu nhà cung cấp.'
WHERE DatasetCode = 'USER_UPLOADS';

UPDATE dbo.MarketIndex SET IndexName = N'Chỉ số VN30' WHERE IndexCode = 'VN30';
UPDATE dbo.MarketIndex SET IndexName = N'Chỉ số HNX30' WHERE IndexCode = 'HNX30';

UPDATE ops.WorkerHeartbeat SET Note = N'Chưa khởi động.' WHERE Note = N'Not started yet.';

COMMIT;
GO
INSERT ops.SchemaVersion(ScriptName, Checksum) VALUES ('V004__vietnamese_reference_text.sql', '91c79a698c9760d8811bf21d6219206bb555639d91ac9ae31ab265c2e0af3f7c');
GO

/* ================= repeatable/R01__functions.sql ================= */
/* MarketLab - user-defined functions (one scalar, four inline table-valued). */
SET QUOTED_IDENTIFIER ON; SET ANSI_NULLS ON;
GO
CREATE OR ALTER FUNCTION dbo.fn_ReturnPct(@StartPrice decimal(18,4), @EndPrice decimal(18,4))
RETURNS decimal(19,6)
WITH SCHEMABINDING
AS
BEGIN
  RETURN CASE WHEN @StartPrice IS NULL OR @EndPrice IS NULL OR @StartPrice <= 0 THEN NULL
              ELSE CONVERT(decimal(19,6), (@EndPrice - @StartPrice) / @StartPrice * 100.0) END;
END;
GO
CREATE OR ALTER FUNCTION dbo.fn_PriceHistory(@DatasetId int, @InstrumentId int, @FromDate date, @ToDate date)
RETURNS TABLE
AS
RETURN
  WITH h AS (
    SELECT TradeDate, OpenPrice, HighPrice, LowPrice, ClosePrice, Volume,
           LAG(ClosePrice) OVER (ORDER BY TradeDate) AS PreviousClose,
           AVG(ClosePrice) OVER (ORDER BY TradeDate ROWS BETWEEN 19 PRECEDING AND CURRENT ROW) AS MovingAverage20,
           COUNT(*)        OVER (ORDER BY TradeDate ROWS BETWEEN 19 PRECEDING AND CURRENT ROW) AS AveragedSessions
    FROM dbo.DailyPrice
    WHERE DatasetId = @DatasetId AND InstrumentId = @InstrumentId
  )
  SELECT TradeDate, OpenPrice, HighPrice, LowPrice, ClosePrice, Volume, PreviousClose,
         ClosePrice - PreviousClose AS PriceChange,
         dbo.fn_ReturnPct(PreviousClose, ClosePrice) AS ReturnPct,
         CASE WHEN AveragedSessions = 20 THEN CONVERT(decimal(18,4), MovingAverage20) END AS MovingAverage20
  FROM h
  WHERE (@FromDate IS NULL OR TradeDate >= @FromDate) AND (@ToDate IS NULL OR TradeDate <= @ToDate);
GO
CREATE OR ALTER FUNCTION dbo.fn_PeriodStatistics(@DatasetId int, @FromDate date, @ToDate date, @InstrumentId int)   -- NULL = every instrument
RETURNS TABLE
AS
RETURN
  WITH w AS (
    SELECT InstrumentId, TradeDate, HighPrice, LowPrice, ClosePrice, Volume,
           LAG(ClosePrice) OVER (PARTITION BY InstrumentId ORDER BY TradeDate) AS PreviousClose,
           FIRST_VALUE(ClosePrice) OVER (PARTITION BY InstrumentId ORDER BY TradeDate) AS FirstClose,
           FIRST_VALUE(ClosePrice) OVER (PARTITION BY InstrumentId ORDER BY TradeDate DESC) AS LastClose
    FROM dbo.DailyPrice
    WHERE DatasetId = @DatasetId AND TradeDate >= ISNULL(@FromDate, '19000101') AND TradeDate <= ISNULL(@ToDate, '99991231')
      AND (@InstrumentId IS NULL OR InstrumentId = @InstrumentId)
  )
  SELECT InstrumentId,
         COUNT(*) AS Sessions,
         MIN(TradeDate) AS FirstDate,
         MAX(TradeDate) AS LastDate,
         MIN(FirstClose) AS FirstClose,
         MIN(LastClose) AS LastClose,
         dbo.fn_ReturnPct(MIN(FirstClose), MIN(LastClose)) AS PeriodReturnPct,
         MAX(HighPrice) AS PeriodHigh,
         MIN(LowPrice) AS PeriodLow,
         AVG(CONVERT(decimal(25,2), Volume)) AS AverageVolume,
         SUM(CONVERT(decimal(38,4), ClosePrice) * Volume) AS ApproxTurnover,
         CONVERT(decimal(19,6), STDEV(CONVERT(float, (ClosePrice - PreviousClose) / PreviousClose * 100))) AS DailyVolatilityPct
  FROM w
  GROUP BY InstrumentId;
GO
CREATE OR ALTER FUNCTION dbo.fn_IndexMembers(@IndexCode varchar(10), @AsOfDate date)
RETURNS TABLE
AS
RETURN
  SELECT i.InstrumentId, i.Ticker, i.CompanyNameEn, s.AsOfDate, src.SourceCode
  FROM dbo.IndexSnapshot s
  JOIN dbo.MarketIndex x ON x.IndexId = s.IndexId
  JOIN dbo.DataSource src ON src.SourceId = s.SourceId
  JOIN dbo.IndexSnapshotMember m ON m.SnapshotId = s.SnapshotId
  JOIN dbo.Instrument i ON i.InstrumentId = m.InstrumentId
  WHERE x.IndexCode = @IndexCode
    AND s.SnapshotId = (SELECT TOP (1) p.SnapshotId FROM dbo.IndexSnapshot p
                        WHERE p.IndexId = x.IndexId AND p.AsOfDate <= @AsOfDate
                        ORDER BY p.AsOfDate DESC, p.SnapshotId DESC);
GO
/* The single definition of the import rules: the preview and the load both read this function,
   so what the user sees before confirming is exactly what is written.
   Disposition: INSERT (new row), DUPLICATE (identical to a stored row or an earlier line),
   FLAG (provider restated a stored price; recorded for review), REJECT (with ReasonCode). */
CREATE OR ALTER FUNCTION dbo.fn_ClassifyImport(@DatasetId int, @StageKey uniqueidentifier)
RETURNS TABLE
AS
RETURN
  WITH parsed AS (
    SELECT g.RowNumber, i.InstrumentId, i.ExchangeId,
           TRY_CONVERT(date, LTRIM(RTRIM(g.TradeDate)), 23) AS TradeDate,
           TRY_CONVERT(decimal(18,4), g.OpenPrice)  AS OpenPrice,
           TRY_CONVERT(decimal(18,4), g.HighPrice)  AS HighPrice,
           TRY_CONVERT(decimal(18,4), g.LowPrice)   AS LowPrice,
           TRY_CONVERT(decimal(18,4), g.ClosePrice) AS ClosePrice,
           TRY_CONVERT(bigint, g.Volume) AS Volume,
           LEFT(CONCAT(g.Ticker, ',', g.TradeDate, ',', g.OpenPrice, ',', g.HighPrice, ',', g.LowPrice, ',', g.ClosePrice, ',', g.Volume), 500) AS RawRecord
    FROM stg.PriceImport g
    LEFT JOIN dbo.Instrument i ON i.Ticker = UPPER(LTRIM(RTRIM(g.Ticker)))
         AND i.InstrumentId = (SELECT MIN(x.InstrumentId) FROM dbo.Instrument x WHERE x.Ticker = i.Ticker)
    WHERE g.StageKey = @StageKey
  ),
  checked AS (
    SELECT p.*,
      CASE
        WHEN p.InstrumentId IS NULL THEN 'UNKNOWN_TICKER'
        WHEN p.TradeDate IS NULL THEN 'BAD_DATE'
        WHEN p.OpenPrice IS NULL OR p.HighPrice IS NULL OR p.LowPrice IS NULL OR p.ClosePrice IS NULL OR p.Volume IS NULL THEN 'BAD_NUMBER'
        WHEN p.Volume < 0 THEN 'NEGATIVE_VOLUME'
        WHEN p.LowPrice <= 0 OR p.HighPrice < p.OpenPrice OR p.HighPrice < p.ClosePrice OR p.LowPrice > p.OpenPrice OR p.LowPrice > p.ClosePrice THEN 'OHLC_INVALID'
        WHEN NOT EXISTS (SELECT 1 FROM dbo.TradingSession t WHERE t.ExchangeId = p.ExchangeId AND t.TradeDate = p.TradeDate) THEN 'NOT_TRADING_DAY'
      END AS RuleCode
    FROM parsed p
  ),
  keyed AS (
    SELECT c.*,
      ROW_NUMBER() OVER (PARTITION BY CASE WHEN RuleCode IS NULL THEN InstrumentId ELSE -RowNumber END, TradeDate ORDER BY RowNumber) AS Occurrence,
      MIN(CONCAT(OpenPrice, '|', HighPrice, '|', LowPrice, '|', ClosePrice, '|', Volume))
          OVER (PARTITION BY CASE WHEN RuleCode IS NULL THEN InstrumentId ELSE -RowNumber END, TradeDate) AS MinValues,
      MAX(CONCAT(OpenPrice, '|', HighPrice, '|', LowPrice, '|', ClosePrice, '|', Volume))
          OVER (PARTITION BY CASE WHEN RuleCode IS NULL THEN InstrumentId ELSE -RowNumber END, TradeDate) AS MaxValues
    FROM checked c
  ),
  compared AS (
    SELECT k.*, e.InstrumentId AS StoredInstrumentId,
      CASE WHEN e.OpenPrice = k.OpenPrice AND e.HighPrice = k.HighPrice AND e.LowPrice = k.LowPrice
                AND e.ClosePrice = k.ClosePrice AND e.Volume = k.Volume THEN 1 ELSE 0 END AS SameAsStored,
      s.SourceKind
    FROM keyed k
    CROSS JOIN (SELECT src.SourceKind FROM dbo.Dataset d JOIN dbo.DataSource src ON src.SourceId = d.SourceId WHERE d.DatasetId = @DatasetId) s
    LEFT JOIN dbo.DailyPrice e ON k.RuleCode IS NULL AND e.DatasetId = @DatasetId AND e.InstrumentId = k.InstrumentId AND e.TradeDate = k.TradeDate
  )
  SELECT RowNumber, InstrumentId, TradeDate, OpenPrice, HighPrice, LowPrice, ClosePrice, Volume, RawRecord,
    CASE
      WHEN RuleCode IS NOT NULL THEN RuleCode
      WHEN MinValues <> MaxValues THEN 'CONFLICT_IN_FILE'
      WHEN StoredInstrumentId IS NOT NULL AND SameAsStored = 0 AND SourceKind = 'USER_UPLOAD' THEN 'CONFLICT_EXISTING'
    END AS ReasonCode,
    CASE
      WHEN RuleCode IS NOT NULL OR MinValues <> MaxValues THEN 'REJECT'
      WHEN Occurrence > 1 THEN 'DUPLICATE'
      WHEN StoredInstrumentId IS NULL THEN 'INSERT'
      WHEN SameAsStored = 1 THEN 'DUPLICATE'
      WHEN SourceKind = 'USER_UPLOAD' THEN 'REJECT'
      ELSE 'FLAG'
    END AS Disposition
  FROM compared;
GO
INSERT ops.SchemaVersion(ScriptName, Checksum) VALUES ('R01__functions.sql', 'f988a3e5dd73ecfee6a64789c9fd60fda11192c1a6c7d91cd7b42e9ba80866e5');
GO

/* ================= repeatable/R02__views.sql ================= */
/* MarketLab - views. */
SET QUOTED_IDENTIFIER ON; SET ANSI_NULLS ON;
GO
CREATE OR ALTER VIEW dbo.vw_InstrumentProfile
AS
SELECT i.InstrumentId, i.Ticker, e.ExchangeCode, i.CompanyNameEn, i.CompanyNameVi, i.ShortName,
       i.Isin, i.ListedDate, parent.NameVi AS Sector, sub.NameVi AS Industry, i.IsTracked
FROM dbo.Instrument i
JOIN dbo.Exchange e ON e.ExchangeId = i.ExchangeId
LEFT JOIN dbo.Industry sub ON sub.IndustryId = i.IndustryId
LEFT JOIN dbo.Industry parent ON parent.IndustryId = sub.ParentIndustryId;
GO
CREATE OR ALTER VIEW dbo.vw_LatestPrice
AS
WITH ranked AS (
  SELECT DatasetId, InstrumentId, TradeDate, ClosePrice, Volume,
         LEAD(ClosePrice) OVER (PARTITION BY DatasetId, InstrumentId ORDER BY TradeDate DESC) AS PreviousClose,
         ROW_NUMBER() OVER (PARTITION BY DatasetId, InstrumentId ORDER BY TradeDate DESC) AS Position
  FROM dbo.DailyPrice
)
SELECT r.DatasetId, r.InstrumentId, p.Ticker, p.ExchangeCode, p.CompanyNameEn, p.Sector, p.Industry,
       r.TradeDate, r.ClosePrice, r.PreviousClose, r.ClosePrice - r.PreviousClose AS PriceChange,
       dbo.fn_ReturnPct(r.PreviousClose, r.ClosePrice) AS ReturnPct, r.Volume
FROM ranked r
JOIN dbo.vw_InstrumentProfile p ON p.InstrumentId = r.InstrumentId
WHERE r.Position = 1;
GO
/* Expected sessions = exchange sessions between the first and last stored observation of the instrument. */
CREATE OR ALTER VIEW dbo.vw_InstrumentCoverage
AS
WITH observed AS (
  SELECT DatasetId, InstrumentId, COUNT(*) AS Observations, MIN(TradeDate) AS FirstDate, MAX(TradeDate) AS LastDate
  FROM dbo.DailyPrice
  GROUP BY DatasetId, InstrumentId
)
SELECT o.DatasetId, o.InstrumentId, i.Ticker, e.ExchangeCode, o.Observations, o.FirstDate, o.LastDate,
       s.ExpectedSessions, s.ExpectedSessions - o.Observations AS MissingSessions
FROM observed o
JOIN dbo.Instrument i ON i.InstrumentId = o.InstrumentId
JOIN dbo.Exchange e ON e.ExchangeId = i.ExchangeId
CROSS APPLY (SELECT COUNT(*) AS ExpectedSessions FROM dbo.TradingSession t
             WHERE t.ExchangeId = i.ExchangeId AND t.TradeDate BETWEEN o.FirstDate AND o.LastDate) s;
GO
CREATE OR ALTER VIEW dbo.vw_IndexConstituents
AS
SELECT x.IndexCode, s.SnapshotId, s.AsOfDate, src.SourceCode, p.InstrumentId, p.Ticker, p.ExchangeCode,
       p.CompanyNameEn, p.Sector, p.Industry
FROM dbo.IndexSnapshot s
JOIN dbo.MarketIndex x ON x.IndexId = s.IndexId
JOIN dbo.DataSource src ON src.SourceId = s.SourceId
JOIN dbo.IndexSnapshotMember m ON m.SnapshotId = s.SnapshotId
JOIN dbo.vw_InstrumentProfile p ON p.InstrumentId = m.InstrumentId;
GO
CREATE OR ALTER VIEW dbo.vw_IndustryPerformance
AS
SELECT l.DatasetId, ISNULL(l.Sector, N'Chưa phân loại') AS Sector, COUNT(*) AS Instruments,
       MAX(l.TradeDate) AS LastDate,
       CONVERT(decimal(19,6), AVG(l.ReturnPct)) AS AverageDailyReturnPct,
       SUM(CASE WHEN l.ReturnPct > 0 THEN 1 ELSE 0 END) AS Advancers,
       SUM(CASE WHEN l.ReturnPct < 0 THEN 1 ELSE 0 END) AS Decliners,
       SUM(l.Volume) AS TotalVolume
FROM dbo.vw_LatestPrice l
GROUP BY l.DatasetId, ISNULL(l.Sector, N'Chưa phân loại');
GO
CREATE OR ALTER VIEW dbo.vw_ImportLedger
AS
SELECT b.BatchId, b.DatasetId, d.DatasetCode, b.Channel, b.SourceLabel, b.Status, b.RowsReceived, b.RowsAccepted,
       b.RowsDuplicate, b.RowsFlagged, b.RowsRejected,
       (SELECT COUNT(*) FROM dbo.DailyPrice p WHERE p.DatasetId = b.DatasetId AND p.BatchId = b.BatchId) AS StoredRows,
       b.FailureReason, b.ContentSha256, b.CreatedAt, b.CreatedBy
FROM ops.ImportBatch b
JOIN dbo.Dataset d ON d.DatasetId = b.DatasetId;
GO
CREATE OR ALTER VIEW dbo.vw_SyncJobSummary
AS
SELECT j.JobId, j.DatasetId, d.DatasetCode, j.Mode, j.Status, j.RequestedFrom, j.RequestedTo, j.StartedAt, j.FinishedAt,
       DATEDIFF(second, j.StartedAt, j.FinishedAt) AS Seconds,
       COUNT(i.InstrumentId) AS Instruments,
       SUM(CASE WHEN i.Status = 'FAILED' THEN 1 ELSE 0 END) AS FailedInstruments,
       ISNULL(SUM(i.RowsFetched), 0) AS RowsFetched, ISNULL(SUM(i.RowsInserted), 0) AS RowsInserted,
       ISNULL(SUM(i.RowsFlagged), 0) AS RowsFlagged, ISNULL(SUM(i.RowsRejected), 0) AS RowsRejected,
       j.BatchId, j.ErrorMessage
FROM ops.SyncJob j
JOIN dbo.Dataset d ON d.DatasetId = j.DatasetId
LEFT JOIN ops.SyncJobItem i ON i.JobId = j.JobId
GROUP BY j.JobId, j.DatasetId, d.DatasetCode, j.Mode, j.Status, j.RequestedFrom, j.RequestedTo, j.StartedAt, j.FinishedAt, j.BatchId, j.ErrorMessage;
GO
/* Data quality findings computed from stored rows; a finding is something to review, not necessarily an error.
   A close that moves more than the exchange's daily limit usually marks a corporate-action adjustment. */
CREATE OR ALTER VIEW dbo.vw_DataQuality
AS
SELECT d.DatasetId, c.CheckName, c.Meaning, ISNULL(c.Findings, 0) AS Findings
FROM dbo.Dataset d
CROSS APPLY (
  SELECT 'MISSING_SESSIONS' AS CheckName, N'Phiên của sàn chưa có quan sát trong khoảng lịch sử của một mã' AS Meaning,
         (SELECT SUM(MissingSessions) FROM dbo.vw_InstrumentCoverage v WHERE v.DatasetId = d.DatasetId) AS Findings
  UNION ALL
  SELECT 'MOVE_BEYOND_LIMIT', N'Thay đổi đóng cửa–đóng cửa vượt biên độ ngày của sàn',
         (SELECT COUNT(*) FROM (
             SELECT p.ClosePrice, LAG(p.ClosePrice) OVER (PARTITION BY p.InstrumentId ORDER BY p.TradeDate) AS PreviousClose, e.DailyPriceLimitPct
             FROM dbo.DailyPrice p JOIN dbo.Instrument i ON i.InstrumentId = p.InstrumentId JOIN dbo.Exchange e ON e.ExchangeId = i.ExchangeId
             WHERE p.DatasetId = d.DatasetId) m
          WHERE ABS(dbo.fn_ReturnPct(m.PreviousClose, m.ClosePrice)) > m.DailyPriceLimitPct + 0.5)
  UNION ALL
  SELECT 'ZERO_VOLUME', N'Quan sát có khối lượng bằng 0',
         (SELECT COUNT(*) FROM dbo.DailyPrice p WHERE p.DatasetId = d.DatasetId AND p.Volume = 0)
  UNION ALL
  SELECT 'PENDING_REVISIONS', N'Điều chỉnh của nhà cung cấp đang chờ xem xét',
         (SELECT COUNT(*) FROM ops.PriceRevision r WHERE r.DatasetId = d.DatasetId AND r.Status = 'PENDING')
  UNION ALL
  SELECT 'REJECTED_ROWS', N'Dòng đầu vào bị quy tắc nhập từ chối',
         (SELECT COUNT(*) FROM ops.ImportReject j JOIN ops.ImportBatch b ON b.BatchId = j.BatchId WHERE b.DatasetId = d.DatasetId)
) c;
GO
CREATE OR ALTER VIEW dbo.vw_DatasetSummary
AS
SELECT d.DatasetId, d.DatasetCode, src.SourceCode, src.SourceName, src.SourceKind, d.AdjustmentBasis, d.PriceUnit, d.Description,
       src.UsageNote, ISNULL(p.Observations, 0) AS Observations, ISNULL(p.Instruments, 0) AS Instruments,
       ISNULL(p.Sessions, 0) AS Sessions, p.FirstDate, p.LastDate, b.LastLoadedAt
FROM dbo.Dataset d
JOIN dbo.DataSource src ON src.SourceId = d.SourceId
OUTER APPLY (SELECT COUNT(*) AS Observations, COUNT(DISTINCT InstrumentId) AS Instruments, COUNT(DISTINCT TradeDate) AS Sessions,
                    MIN(TradeDate) AS FirstDate, MAX(TradeDate) AS LastDate
             FROM dbo.DailyPrice WHERE DatasetId = d.DatasetId) p
OUTER APPLY (SELECT MAX(CreatedAt) AS LastLoadedAt FROM ops.ImportBatch WHERE DatasetId = d.DatasetId AND Status = 'LOADED') b;
GO
INSERT ops.SchemaVersion(ScriptName, Checksum) VALUES ('R02__views.sql', '84264b500659ebe5dba0af9cf0cc54a2803f695849a96646d44fda4d866d5507');
GO

/* ================= repeatable/R03__procedures.sql ================= */
/* MarketLab - stored procedures. Error numbers 51001-51099 are business errors the application may show. */
SET QUOTED_IDENTIFIER ON; SET ANSI_NULLS ON;
GO
/* Transactional import of staged rows. One application lock per dataset serialises concurrent imports,
   so two sessions can never both decide that the same row is new. */
CREATE OR ALTER PROCEDURE dbo.usp_ImportDailyPrices
  @DatasetId     int,
  @StageKey      uniqueidentifier,
  @Channel       varchar(16),
  @SourceLabel   nvarchar(200),
  @ContentSha256 char(64),
  @OnReject      varchar(5) = 'ABORT'
AS
BEGIN
  SET NOCOUNT ON; SET XACT_ABORT ON;
  DECLARE @SourceKind varchar(20), @BatchId int, @Received int, @Accepted int = 0, @Duplicate int, @Flagged int, @Rejected int;
  DECLARE @Lock nvarchar(60) = CONCAT(N'MarketLab.Import.', @DatasetId), @LockResult int;

  SELECT @SourceKind = s.SourceKind FROM dbo.Dataset d JOIN dbo.DataSource s ON s.SourceId = d.SourceId WHERE d.DatasetId = @DatasetId;
  IF @SourceKind IS NULL THROW 51001, 'Không tìm thấy tập dữ liệu.', 1;
  IF @OnReject NOT IN ('ABORT', 'SKIP') THROW 51002, 'OnReject phải là ABORT hoặc SKIP.', 1;
  IF NOT ((@Channel = 'FILE_UPLOAD' AND @SourceKind = 'USER_UPLOAD') OR (@Channel = 'PROVIDER_SYNC' AND @SourceKind = 'PROVIDER'))
    THROW 51004, 'Tệp tải lên đi vào tập dữ liệu người dùng; dữ liệu nhà cung cấp đi vào tập dữ liệu nhà cung cấp.', 1;

  BEGIN TRY
    BEGIN TRANSACTION;

    EXEC @LockResult = sys.sp_getapplock @Resource = @Lock, @LockMode = 'Exclusive', @LockOwner = 'Transaction', @LockTimeout = 30000;
    IF @LockResult < 0 THROW 51007, 'Một lượt nhập khác vào tập dữ liệu này đang chạy. Hãy thử lại sau ít phút.', 1;

    SELECT @Received = COUNT(*) FROM stg.PriceImport WHERE StageKey = @StageKey;
    IF @Received = 0 THROW 51003, 'Không có dòng chờ nào cho lượt nhập này (có thể đã được xác nhận).', 1;
    IF @Channel = 'FILE_UPLOAD' AND EXISTS (SELECT 1 FROM ops.ImportBatch
         WHERE DatasetId = @DatasetId AND ContentSha256 = @ContentSha256 AND Status = 'LOADED' AND Channel = 'FILE_UPLOAD')
      THROW 51005, 'Tệp này đã được nhập trước đó.', 1;

    SELECT * INTO #c FROM dbo.fn_ClassifyImport(@DatasetId, @StageKey);
    SELECT @Duplicate = SUM(CASE WHEN Disposition = 'DUPLICATE' THEN 1 ELSE 0 END),
           @Flagged   = SUM(CASE WHEN Disposition = 'FLAG' THEN 1 ELSE 0 END),
           @Rejected  = SUM(CASE WHEN Disposition = 'REJECT' THEN 1 ELSE 0 END)
    FROM #c;

    IF @OnReject = 'ABORT' AND @Rejected > 0
    BEGIN
      INSERT ops.ImportBatch(DatasetId, Channel, SourceLabel, ContentSha256, RowsReceived, RowsDuplicate, RowsRejected, Status, FailureReason)
      VALUES (@DatasetId, @Channel, @SourceLabel, @ContentSha256, @Received, @Duplicate, @Rejected, 'FAILED',
              CONCAT(@Rejected, N' dòng bị từ chối; không nạp dòng nào (ABORT).'));
    END
    ELSE
    BEGIN
      INSERT ops.ImportBatch(DatasetId, Channel, SourceLabel, ContentSha256, Status)
      VALUES (@DatasetId, @Channel, @SourceLabel, @ContentSha256, 'LOADED');
    END;
    SET @BatchId = SCOPE_IDENTITY();

    INSERT ops.ImportReject(BatchId, RowNumber, ReasonCode, ReasonDetail, RawRecord)
    SELECT @BatchId, RowNumber, ReasonCode,
           CASE ReasonCode WHEN 'UNKNOWN_TICKER' THEN N'Mã không nằm trong danh mục đang theo dõi.'
                           WHEN 'BAD_DATE' THEN N'Ngày phải viết theo dạng YYYY-MM-DD.'
                           WHEN 'BAD_NUMBER' THEN N'Giá hoặc khối lượng bị thiếu hay không phải số.'
                           WHEN 'NEGATIVE_VOLUME' THEN N'Khối lượng không được âm.'
                           WHEN 'OHLC_INVALID' THEN N'Cần 0 < Thấp ≤ Mở, Đóng ≤ Cao.'
                           WHEN 'NOT_TRADING_DAY' THEN N'Ngày này không phải phiên giao dịch của sàn của mã.'
                           WHEN 'CONFLICT_IN_FILE' THEN N'Các dòng cùng mã và ngày trong tệp mâu thuẫn nhau.'
                           WHEN 'CONFLICT_EXISTING' THEN N'Khác với dòng đã lưu; dữ liệu đã lưu không bị ghi đè.' END,
           RawRecord
    FROM #c WHERE Disposition = 'REJECT';

    IF @OnReject = 'SKIP' OR @Rejected = 0
    BEGIN
      INSERT dbo.DailyPrice(DatasetId, InstrumentId, TradeDate, OpenPrice, HighPrice, LowPrice, ClosePrice, Volume, BatchId)
      SELECT @DatasetId, InstrumentId, TradeDate, OpenPrice, HighPrice, LowPrice, ClosePrice, Volume, @BatchId
      FROM #c WHERE Disposition = 'INSERT';
      SET @Accepted = @@ROWCOUNT;

      -- A provider restatement never overwrites history silently: it is queued for review.
      UPDATE r SET NewOpen = c.OpenPrice, NewHigh = c.HighPrice, NewLow = c.LowPrice, NewClose = c.ClosePrice, NewVolume = c.Volume
      FROM ops.PriceRevision r
      JOIN #c c ON c.Disposition = 'FLAG' AND c.InstrumentId = r.InstrumentId AND c.TradeDate = r.TradeDate
      WHERE r.DatasetId = @DatasetId AND r.Status = 'PENDING';

      INSERT ops.PriceRevision(DatasetId, InstrumentId, TradeDate, OldOpen, OldHigh, OldLow, OldClose, OldVolume,
                               NewOpen, NewHigh, NewLow, NewClose, NewVolume)
      SELECT @DatasetId, c.InstrumentId, c.TradeDate, p.OpenPrice, p.HighPrice, p.LowPrice, p.ClosePrice, p.Volume,
             c.OpenPrice, c.HighPrice, c.LowPrice, c.ClosePrice, c.Volume
      FROM #c c
      JOIN dbo.DailyPrice p ON p.DatasetId = @DatasetId AND p.InstrumentId = c.InstrumentId AND p.TradeDate = c.TradeDate
      WHERE c.Disposition = 'FLAG'
        AND NOT EXISTS (SELECT 1 FROM ops.PriceRevision r WHERE r.DatasetId = @DatasetId AND r.InstrumentId = c.InstrumentId
                        AND r.TradeDate = c.TradeDate AND r.Status = 'PENDING');

      UPDATE ops.ImportBatch
      SET RowsReceived = @Received, RowsAccepted = @Accepted, RowsDuplicate = @Duplicate, RowsFlagged = @Flagged, RowsRejected = @Rejected
      WHERE BatchId = @BatchId;
    END;

    DELETE FROM stg.PriceImport WHERE StageKey = @StageKey;
    COMMIT TRANSACTION;
  END TRY
  BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    THROW;
  END CATCH;

  SELECT BatchId, Status, RowsReceived, RowsAccepted, RowsDuplicate, RowsFlagged, RowsRejected, FailureReason
  FROM ops.ImportBatch WHERE BatchId = @BatchId;
END;
GO
CREATE OR ALTER PROCEDURE dbo.usp_GetInstrumentSummary
  @DatasetId int, @Ticker varchar(10)
AS
BEGIN
  SET NOCOUNT ON;
  DECLARE @InstrumentId int = (SELECT TOP (1) InstrumentId FROM dbo.Instrument WHERE Ticker = @Ticker ORDER BY InstrumentId);
  IF @InstrumentId IS NULL THROW 51010, 'Không tìm thấy mã chứng khoán.', 1;

  SELECT * FROM dbo.vw_InstrumentProfile WHERE InstrumentId = @InstrumentId;

  SELECT w.PeriodName, s.Sessions, s.FirstDate, s.LastDate, s.FirstClose, s.LastClose, s.PeriodReturnPct,
         s.PeriodHigh, s.PeriodLow, s.AverageVolume, s.DailyVolatilityPct
  FROM (SELECT MAX(TradeDate) AS LastDate FROM dbo.DailyPrice WHERE DatasetId = @DatasetId AND InstrumentId = @InstrumentId) m
  CROSS APPLY (VALUES (N'1 tháng', DATEADD(month, -1, m.LastDate), 1), (N'3 tháng', DATEADD(month, -3, m.LastDate), 2),
                      (N'1 năm', DATEADD(year, -1, m.LastDate), 3), (N'Toàn bộ', CONVERT(date, '19000101'), 4)) w(PeriodName, FromDate, SortOrder)
  CROSS APPLY dbo.fn_PeriodStatistics(@DatasetId, w.FromDate, m.LastDate, @InstrumentId) s
  ORDER BY w.SortOrder
  OPTION (RECOMPILE);   -- optimise for the actual instrument, not for the NULL branch of the filter

  SELECT IndexCode, AsOfDate, SourceCode FROM dbo.vw_IndexConstituents WHERE InstrumentId = @InstrumentId ORDER BY IndexCode, AsOfDate;
END;
GO
/* Compares 2-5 instruments on the sessions they ALL traded, so no series is interpolated. */
CREATE OR ALTER PROCEDURE dbo.usp_CompareInstruments
  @DatasetId int, @Tickers varchar(100), @FromDate date = NULL, @ToDate date = NULL
AS
BEGIN
  SET NOCOUNT ON;
  IF @FromDate > @ToDate THROW 51012, 'Ngày bắt đầu lớn hơn ngày kết thúc.', 1;
  CREATE TABLE #t(InstrumentId int NOT NULL PRIMARY KEY, Ticker varchar(10) NOT NULL);
  DECLARE @Requested int = (SELECT COUNT(DISTINCT UPPER(LTRIM(RTRIM(value)))) FROM STRING_SPLIT(@Tickers, ',') WHERE LTRIM(RTRIM(value)) <> '');
  IF @Requested NOT BETWEEN 2 AND 5 THROW 51013, 'Hãy chọn từ hai đến năm mã khác nhau.', 1;
  INSERT #t(InstrumentId, Ticker)
  SELECT MIN(i.InstrumentId), i.Ticker FROM dbo.Instrument i
  WHERE i.Ticker IN (SELECT UPPER(LTRIM(RTRIM(value))) FROM STRING_SPLIT(@Tickers, ','))
  GROUP BY i.Ticker;
  IF (SELECT COUNT(*) FROM #t) <> @Requested THROW 51010, 'Không tìm thấy mã chứng khoán.', 1;

  SELECT p.TradeDate INTO #common
  FROM dbo.DailyPrice p JOIN #t t ON t.InstrumentId = p.InstrumentId
  WHERE p.DatasetId = @DatasetId AND p.TradeDate >= ISNULL(@FromDate, '19000101') AND p.TradeDate <= ISNULL(@ToDate, '99991231')
  GROUP BY p.TradeDate
  HAVING COUNT(*) = @Requested;
  IF NOT EXISTS (SELECT 1 FROM #common) THROW 51014, 'Các mã đã chọn không có phiên chung nào trong khoảng này.', 1;

  SELECT t.Ticker, p.TradeDate, p.ClosePrice, p.Volume,
         LAG(p.ClosePrice) OVER (PARTITION BY t.Ticker ORDER BY p.TradeDate) AS PreviousClose,
         FIRST_VALUE(p.ClosePrice) OVER (PARTITION BY t.Ticker ORDER BY p.TradeDate) AS BaseClose
  INTO #s
  FROM dbo.DailyPrice p
  JOIN #t t ON t.InstrumentId = p.InstrumentId
  JOIN #common c ON c.TradeDate = p.TradeDate
  WHERE p.DatasetId = @DatasetId;

  SELECT Ticker, COUNT(*) AS CommonSessions, MIN(TradeDate) AS FirstDate, MAX(TradeDate) AS LastDate,
         MIN(BaseClose) AS FirstClose,
         (SELECT x.ClosePrice FROM #s x WHERE x.Ticker = s.Ticker AND x.TradeDate = (SELECT MAX(TradeDate) FROM #common)) AS LastClose,
         dbo.fn_ReturnPct(MIN(BaseClose), (SELECT x.ClosePrice FROM #s x WHERE x.Ticker = s.Ticker AND x.TradeDate = (SELECT MAX(TradeDate) FROM #common))) AS PeriodReturnPct,
         CONVERT(decimal(19,6), STDEV(CONVERT(float, (ClosePrice - PreviousClose) / PreviousClose * 100))) AS DailyVolatilityPct,
         AVG(CONVERT(decimal(25,2), Volume)) AS AverageVolume
  FROM #s s GROUP BY Ticker ORDER BY Ticker;

  SELECT Ticker, TradeDate, ClosePrice, CONVERT(decimal(19,4), ClosePrice / BaseClose * 100) AS IndexedTo100
  FROM #s ORDER BY Ticker, TradeDate;
END;
GO
/* Opens a synchronization job. A job left RUNNING by a crashed process is closed first, and the filtered
   unique index UX_SyncJob_Running guarantees that only one job per dataset can be running. */
CREATE OR ALTER PROCEDURE ops.usp_StartSyncJob
  @DatasetId int, @Mode varchar(12), @RequestedFrom date, @RequestedTo date, @StaleMinutes int = 30
AS
BEGIN
  SET NOCOUNT ON; SET XACT_ABORT ON;
  DECLARE @JobId int;
  BEGIN TRY
    BEGIN TRANSACTION;
    UPDATE ops.SyncJob
    SET Status = 'FAILED', FinishedAt = SYSUTCDATETIME(), ErrorMessage = N'Bị ngắt: tiến trình dừng trước khi lượt đồng bộ hoàn tất.'
    WHERE DatasetId = @DatasetId AND Status = 'RUNNING' AND StartedAt <= DATEADD(minute, -@StaleMinutes, SYSUTCDATETIME());
    IF EXISTS (SELECT 1 FROM ops.SyncJob WITH (UPDLOCK, HOLDLOCK) WHERE DatasetId = @DatasetId AND Status = 'RUNNING')
      THROW 51020, 'Tập dữ liệu này đang có một lượt đồng bộ chạy.', 1;
    INSERT ops.SyncJob(DatasetId, Mode, RequestedFrom, RequestedTo) VALUES (@DatasetId, @Mode, @RequestedFrom, @RequestedTo);
    SET @JobId = SCOPE_IDENTITY();
    COMMIT TRANSACTION;
  END TRY
  BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    THROW;
  END CATCH;
  SELECT @JobId AS JobId;
END;
GO
CREATE OR ALTER PROCEDURE ops.usp_FinishSyncJob
  @JobId int, @BatchId int = NULL, @ErrorMessage nvarchar(1000) = NULL
AS
BEGIN
  SET NOCOUNT ON; SET XACT_ABORT ON;
  DECLARE @Items int, @Failed int, @Rejected int;
  SELECT @Items = COUNT(*), @Failed = SUM(CASE WHEN Status = 'FAILED' THEN 1 ELSE 0 END), @Rejected = SUM(RowsRejected)
  FROM ops.SyncJobItem WHERE JobId = @JobId;

  UPDATE ops.SyncJob
  SET Status = CASE WHEN @ErrorMessage IS NOT NULL OR @Items = 0 OR @Failed = @Items THEN 'FAILED'
                    WHEN @Failed > 0 OR @Rejected > 0 THEN 'PARTIAL'
                    ELSE 'SUCCEEDED' END,
      FinishedAt = SYSUTCDATETIME(), BatchId = @BatchId, ErrorMessage = @ErrorMessage
  WHERE JobId = @JobId AND Status = 'RUNNING';
  IF @@ROWCOUNT = 0 THROW 51021, 'Lượt đồng bộ không ở trạng thái đang chạy.', 1;

  SELECT * FROM dbo.vw_SyncJobSummary WHERE JobId = @JobId;
END;
GO
/* Applies or dismisses a provider restatement: price and review record change together or not at all. */
CREATE OR ALTER PROCEDURE ops.usp_ResolvePriceRevision
  @RevisionId int, @Action varchar(10)
AS
BEGIN
  SET NOCOUNT ON; SET XACT_ABORT ON;
  IF @Action NOT IN ('APPLIED', 'DISMISSED') THROW 51030, 'Hành động phải là APPLIED hoặc DISMISSED.', 1;
  BEGIN TRY
    BEGIN TRANSACTION;
    IF NOT EXISTS (SELECT 1 FROM ops.PriceRevision WITH (UPDLOCK, HOLDLOCK) WHERE RevisionId = @RevisionId AND Status = 'PENDING')
      THROW 51031, 'Bản điều chỉnh không tồn tại hoặc đã được xử lý.', 1;
    IF @Action = 'APPLIED'
      UPDATE p SET OpenPrice = r.NewOpen, HighPrice = r.NewHigh, LowPrice = r.NewLow, ClosePrice = r.NewClose, Volume = r.NewVolume
      FROM dbo.DailyPrice p
      JOIN ops.PriceRevision r ON r.DatasetId = p.DatasetId AND r.InstrumentId = p.InstrumentId AND r.TradeDate = p.TradeDate
      WHERE r.RevisionId = @RevisionId;
    UPDATE ops.PriceRevision SET Status = @Action, ResolvedAt = SYSUTCDATETIME(), ResolvedBy = ORIGINAL_LOGIN() WHERE RevisionId = @RevisionId;
    COMMIT TRANSACTION;
  END TRY
  BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    THROW;
  END CATCH;
  SELECT * FROM ops.PriceRevision WHERE RevisionId = @RevisionId;
END;
GO
/* Set-based upsert of provider reference data (industries, instruments, index snapshots) in one transaction. */
CREATE OR ALTER PROCEDURE ops.usp_LoadReferenceData
  @Json nvarchar(max)
AS
BEGIN
  SET NOCOUNT ON; SET XACT_ABORT ON;
  IF ISJSON(@Json) <> 1 THROW 51040, 'Dữ liệu danh mục không phải JSON hợp lệ.', 1;
  BEGIN TRY
    BEGIN TRANSACTION;

    SELECT * INTO #industry FROM OPENJSON(@Json, '$.industries')
      WITH (code char(4), nameEn nvarchar(100), nameVi nvarchar(100), parent char(4));
    UPDATE i SET NameEn = s.nameEn, NameVi = s.nameVi FROM dbo.Industry i JOIN #industry s ON s.code = i.IcbCode;
    INSERT dbo.Industry(IcbCode, NameEn, NameVi)
    SELECT s.code, s.nameEn, s.nameVi FROM #industry s WHERE NOT EXISTS (SELECT 1 FROM dbo.Industry i WHERE i.IcbCode = s.code);
    UPDATE c SET ParentIndustryId = p.IndustryId
    FROM dbo.Industry c JOIN #industry s ON s.code = c.IcbCode LEFT JOIN dbo.Industry p ON p.IcbCode = s.parent;

    SELECT * INTO #instrument FROM OPENJSON(@Json, '$.instruments')
      WITH (exchange varchar(10), ticker varchar(10), nameVi nvarchar(200), nameEn nvarchar(200), shortName nvarchar(100),
            isin char(12), listed date, industry char(4));
    MERGE dbo.Instrument WITH (HOLDLOCK) AS t
    USING (SELECT e.ExchangeId, s.ticker, s.nameVi, s.nameEn, s.shortName, s.isin, s.listed, n.IndustryId
           FROM #instrument s
           JOIN dbo.Exchange e ON e.ExchangeCode = s.exchange
           LEFT JOIN dbo.Industry n ON n.IcbCode = s.industry) AS s
    ON t.ExchangeId = s.ExchangeId AND t.Ticker = s.ticker
    WHEN MATCHED THEN UPDATE SET CompanyNameVi = s.nameVi, CompanyNameEn = s.nameEn, ShortName = s.shortName,
                                 Isin = s.isin, ListedDate = s.listed, IndustryId = s.IndustryId
    WHEN NOT MATCHED THEN INSERT (ExchangeId, Ticker, CompanyNameVi, CompanyNameEn, ShortName, Isin, ListedDate, IndustryId)
                          VALUES (s.ExchangeId, s.ticker, s.nameVi, s.nameEn, s.shortName, s.isin, s.listed, s.IndustryId);

    -- A snapshot is immutable once recorded: a new date creates a new snapshot.
    SELECT * INTO #snapshot FROM OPENJSON(@Json, '$.snapshots')
      WITH (indexCode varchar(10), asOf date, source varchar(20), note nvarchar(500), tickers nvarchar(max) AS JSON);
    DECLARE @New TABLE(SnapshotId int, IndexId int, AsOfDate date, SourceId int);
    INSERT dbo.IndexSnapshot(IndexId, AsOfDate, SourceId, EvidenceNote)
    OUTPUT inserted.SnapshotId, inserted.IndexId, inserted.AsOfDate, inserted.SourceId INTO @New
    SELECT x.IndexId, s.asOf, d.SourceId, s.note
    FROM #snapshot s
    JOIN dbo.MarketIndex x ON x.IndexCode = s.indexCode
    JOIN dbo.DataSource d ON d.SourceCode = s.source
    WHERE NOT EXISTS (SELECT 1 FROM dbo.IndexSnapshot o WHERE o.IndexId = x.IndexId AND o.AsOfDate = s.asOf AND o.SourceId = d.SourceId);
    INSERT dbo.IndexSnapshotMember(SnapshotId, InstrumentId)
    SELECT n.SnapshotId, i.InstrumentId
    FROM @New n
    JOIN dbo.MarketIndex x ON x.IndexId = n.IndexId
    JOIN dbo.DataSource d ON d.SourceId = n.SourceId
    JOIN #snapshot s ON s.indexCode = x.IndexCode AND s.source = d.SourceCode AND s.asOf = n.AsOfDate
    CROSS APPLY OPENJSON(s.tickers) m
    JOIN dbo.Instrument i ON i.ExchangeId = x.ExchangeId AND i.Ticker = m.value;

    COMMIT TRANSACTION;
  END TRY
  BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    THROW;
  END CATCH;
  SELECT (SELECT COUNT(*) FROM dbo.Industry) AS Industries, (SELECT COUNT(*) FROM dbo.Instrument) AS Instruments,
         (SELECT COUNT(*) FROM dbo.IndexSnapshot) AS Snapshots, (SELECT COUNT(*) FROM dbo.IndexSnapshotMember) AS Members;
END;
GO
/* Instrument management: an untracked instrument keeps its history but is no longer synchronized. */
CREATE OR ALTER PROCEDURE ops.usp_SetInstrumentTracking
  @Ticker varchar(10), @IsTracked bit
AS
BEGIN
  SET NOCOUNT ON; SET XACT_ABORT ON;
  IF @IsTracked IS NULL THROW 51041, 'Cần nêu rõ mã có được theo dõi hay không.', 1;
  UPDATE dbo.Instrument SET IsTracked = @IsTracked WHERE Ticker = @Ticker;
  IF @@ROWCOUNT = 0 THROW 51010, 'Không tìm thấy mã chứng khoán.', 1;
  SELECT Ticker, IsTracked FROM dbo.Instrument WHERE Ticker = @Ticker;
END;
GO
/* Adds newly observed sessions and index bars. Stored index bars are refreshed only for the same date. */
CREATE OR ALTER PROCEDURE ops.usp_LoadMarketSeries
  @Json nvarchar(max)
AS
BEGIN
  SET NOCOUNT ON; SET XACT_ABORT ON;
  IF ISJSON(@Json) <> 1 THROW 51040, 'Dữ liệu chuỗi giá không phải JSON hợp lệ.', 1;
  DECLARE @SourceId int = (SELECT SourceId FROM dbo.DataSource WHERE SourceCode = 'DNSE');
  BEGIN TRY
    BEGIN TRANSACTION;
    INSERT dbo.TradingSession(ExchangeId, TradeDate, SourceId)
    SELECT e.ExchangeId, s.d, @SourceId
    FROM OPENJSON(@Json, '$.sessions') WITH (exchange varchar(10), d date) s
    JOIN dbo.Exchange e ON e.ExchangeCode = s.exchange
    WHERE NOT EXISTS (SELECT 1 FROM dbo.TradingSession t WHERE t.ExchangeId = e.ExchangeId AND t.TradeDate = s.d)
    GROUP BY e.ExchangeId, s.d;

    SELECT x.IndexId, s.d, s.o, s.h, s.l, s.c, s.v INTO #bar
    FROM OPENJSON(@Json, '$.indexBars') WITH (code varchar(10), d date, o decimal(18,4), h decimal(18,4), l decimal(18,4), c decimal(18,4), v bigint) s
    JOIN dbo.MarketIndex x ON x.IndexCode = s.code;
    UPDATE p SET OpenValue = b.o, HighValue = b.h, LowValue = b.l, CloseValue = b.c, Volume = b.v
    FROM dbo.IndexPrice p JOIN #bar b ON b.IndexId = p.IndexId AND b.d = p.TradeDate;
    INSERT dbo.IndexPrice(IndexId, TradeDate, OpenValue, HighValue, LowValue, CloseValue, Volume)
    SELECT b.IndexId, b.d, b.o, b.h, b.l, b.c, b.v FROM #bar b
    WHERE NOT EXISTS (SELECT 1 FROM dbo.IndexPrice p WHERE p.IndexId = b.IndexId AND p.TradeDate = b.d);
    COMMIT TRANSACTION;
  END TRY
  BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    THROW;
  END CATCH;
END;
GO
/* Teaching procedure for COMMIT, ROLLBACK and error handling. It writes only to app.TransactionDemo. */
CREATE OR ALTER PROCEDURE app.usp_RunTransactionDemo
  @Scenario varchar(10)
AS
BEGIN
  SET NOCOUNT ON;
  IF @Scenario NOT IN ('COMMIT', 'ROLLBACK', 'ERROR') THROW 51050, 'Kịch bản phải là COMMIT, ROLLBACK hoặc ERROR.', 1;
  DECLARE @Before int = (SELECT COUNT(*) FROM app.TransactionDemo), @Inside int, @Message nvarchar(400);
  BEGIN TRY
    BEGIN TRANSACTION;
    INSERT app.TransactionDemo(Note) VALUES (CONCAT(N'dòng thứ nhất của ', @Scenario));
    IF @Scenario = 'ERROR'
      INSERT app.TransactionDemo(Note) VALUES (NULL);          -- violates NOT NULL
    ELSE
      INSERT app.TransactionDemo(Note) VALUES (CONCAT(N'dòng thứ hai của ', @Scenario));
    SET @Inside = (SELECT COUNT(*) FROM app.TransactionDemo);
    IF @Scenario = 'ROLLBACK'
    BEGIN
      ROLLBACK TRANSACTION;
      SET @Message = N'Đã phát ROLLBACK: cả hai dòng vừa thêm đều biến mất.';
    END
    ELSE
    BEGIN
      COMMIT TRANSACTION;
      SET @Message = N'Đã phát COMMIT: cả hai dòng vừa thêm được giữ vĩnh viễn.';
    END
  END TRY
  BEGIN CATCH
    SET @Message = CONCAT(N'Lỗi ', ERROR_NUMBER(), N' được bắt; toàn bộ giao dịch đã được hoàn tác. ', LEFT(ERROR_MESSAGE(), 250));
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
  END CATCH;
  SELECT @Scenario AS Scenario, @Before AS RowsBefore, @Inside AS RowsInsideTransaction,
         (SELECT COUNT(*) FROM app.TransactionDemo) AS RowsAfter, @Message AS Outcome;
END;
GO
/* Attempts one forbidden (or default-filled) change inside a transaction that is ALWAYS rolled back, and
   reports what the database engine did. No stored row can change. */
CREATE OR ALTER PROCEDURE app.usp_IntegrityDemo
  @Case varchar(10)
AS
BEGIN
  SET NOCOUNT ON;
  IF @Case NOT IN ('PK', 'FK', 'UNIQUE', 'NOTNULL', 'CHECK', 'DEFAULT', 'TRIGGER') THROW 51051, 'Không tìm thấy ca kiểm tra ràng buộc.', 1;
  DECLARE @Statement nvarchar(600), @Error int, @Message nvarchar(600), @Value nvarchar(100);
  DECLARE @Price TABLE(DatasetId int, InstrumentId int, TradeDate date, BatchId int);
  INSERT @Price SELECT TOP (1) DatasetId, InstrumentId, TradeDate, BatchId FROM dbo.DailyPrice ORDER BY DatasetId, InstrumentId, TradeDate;
  IF @Case IN ('PK', 'CHECK', 'TRIGGER') AND NOT EXISTS (SELECT 1 FROM @Price) THROW 51052, 'Chưa có dòng giá nào được lưu.', 1;

  BEGIN TRY
    BEGIN TRANSACTION;
    IF @Case = 'PK'
    BEGIN
      SET @Statement = N'INSERT dbo.DailyPrice (...) SELECT ... trùng dòng đã có (cùng DatasetId, InstrumentId, TradeDate)';
      INSERT dbo.DailyPrice(DatasetId, InstrumentId, TradeDate, OpenPrice, HighPrice, LowPrice, ClosePrice, Volume, BatchId)
      SELECT p.DatasetId, p.InstrumentId, p.TradeDate, p.OpenPrice, p.HighPrice, p.LowPrice, p.ClosePrice, p.Volume, p.BatchId
      FROM dbo.DailyPrice p JOIN @Price k ON k.DatasetId = p.DatasetId AND k.InstrumentId = p.InstrumentId AND k.TradeDate = p.TradeDate;
    END
    ELSE IF @Case = 'FK'
    BEGIN
      SET @Statement = N'UPDATE dbo.Instrument SET IndustryId = -1 (không có ngành này)';
      UPDATE TOP (1) dbo.Instrument SET IndustryId = -1;
    END
    ELSE IF @Case = 'UNIQUE'
    BEGIN
      SET @Statement = N'INSERT dbo.Instrument với mã đã tồn tại trên cùng sàn';
      INSERT dbo.Instrument(ExchangeId, Ticker, CompanyNameVi)
      SELECT TOP (1) ExchangeId, Ticker, CompanyNameVi FROM dbo.Instrument ORDER BY InstrumentId;
    END
    ELSE IF @Case = 'NOTNULL'
    BEGIN
      SET @Statement = N'UPDATE dbo.Instrument SET CompanyNameVi = NULL';
      UPDATE TOP (1) dbo.Instrument SET CompanyNameVi = NULL;
    END
    ELSE IF @Case = 'CHECK'
    BEGIN
      SET @Statement = N'UPDATE dbo.DailyPrice SET HighPrice = LowPrice / 2 (giá cao thấp hơn giá thấp)';
      UPDATE p SET HighPrice = p.LowPrice / 2
      FROM dbo.DailyPrice p JOIN @Price k ON k.DatasetId = p.DatasetId AND k.InstrumentId = p.InstrumentId AND k.TradeDate = p.TradeDate;
    END
    ELSE IF @Case = 'TRIGGER'
    BEGIN
      SET @Statement = N'INSERT dbo.DailyPrice ngày thứ Bảy 2000-01-01 (không phải phiên giao dịch)';
      INSERT dbo.DailyPrice(DatasetId, InstrumentId, TradeDate, OpenPrice, HighPrice, LowPrice, ClosePrice, Volume, BatchId)
      SELECT p.DatasetId, p.InstrumentId, '2000-01-01', p.OpenPrice, p.HighPrice, p.LowPrice, p.ClosePrice, p.Volume, p.BatchId
      FROM dbo.DailyPrice p JOIN @Price k ON k.DatasetId = p.DatasetId AND k.InstrumentId = p.InstrumentId AND k.TradeDate = p.TradeDate;
    END
    ELSE
    BEGIN
      SET @Statement = N'INSERT app.TransactionDemo (Note) VALUES (...)  -- không cung cấp CreatedAt';
      INSERT app.TransactionDemo(Note) VALUES (N'minh họa giá trị mặc định');
      SET @Value = (SELECT CONVERT(nvarchar(30), CreatedAt, 126) FROM app.TransactionDemo WHERE DemoId = SCOPE_IDENTITY());
    END;
    ROLLBACK TRANSACTION;
  END TRY
  BEGIN CATCH
    SELECT @Error = ERROR_NUMBER(), @Message = ERROR_MESSAGE();
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
  END CATCH;

  SELECT @Case AS DemoCase, @Statement AS Attempted,
         CASE WHEN @Case = 'DEFAULT' AND @Error IS NULL THEN 'DEFAULT_APPLIED'
              WHEN @Error IS NULL THEN 'NOT_BLOCKED' ELSE 'BLOCKED' END AS Outcome,
         @Error AS ErrorNumber, @Message AS ErrorMessage, @Value AS DefaultValue;
END;
GO
INSERT ops.SchemaVersion(ScriptName, Checksum) VALUES ('R03__procedures.sql', 'ce51f18db85dae9ee2dcba010a9c2110c5d7b7dd957ea5a132a55dcc7ce51804');
GO

/* ================= repeatable/R04__triggers.sql ================= */
/* MarketLab - one trigger. A price must fall on a session of its instrument's exchange. A foreign key cannot
   express this without copying ExchangeId into DailyPrice, which would break third normal form. */
SET QUOTED_IDENTIFIER ON; SET ANSI_NULLS ON;
GO
CREATE OR ALTER TRIGGER dbo.trg_DailyPrice_TradingSession ON dbo.DailyPrice
AFTER INSERT, UPDATE
AS
BEGIN
  SET NOCOUNT ON;
  IF EXISTS (SELECT 1
             FROM inserted p
             JOIN dbo.Instrument i ON i.InstrumentId = p.InstrumentId
             WHERE NOT EXISTS (SELECT 1 FROM dbo.TradingSession t WHERE t.ExchangeId = i.ExchangeId AND t.TradeDate = p.TradeDate))
    THROW 51060, 'Chỉ được lưu giá cho phiên giao dịch thuộc sàn của mã chứng khoán.', 1;
END;
GO
INSERT ops.SchemaVersion(ScriptName, Checksum) VALUES ('R04__triggers.sql', 'b0135b124bad9a1016b3d15f1d0d23fd284c44ef25cf3bd6ccff3902c2f78a05');
GO

/* ================= repeatable/R05__security.sql ================= */
/* MarketLab - least privilege. The application impersonates one of two database users for every request:
   the reader can only SELECT; the operator can additionally stage files and execute the write procedures.
   Neither can change the schema, delete business rows or write business tables directly. */
IF DATABASE_PRINCIPAL_ID('marketlab_reader') IS NULL CREATE ROLE marketlab_reader AUTHORIZATION dbo;
IF DATABASE_PRINCIPAL_ID('marketlab_operator') IS NULL CREATE ROLE marketlab_operator AUTHORIZATION dbo;
IF DATABASE_PRINCIPAL_ID('ml_reader') IS NULL CREATE USER ml_reader WITHOUT LOGIN;
IF DATABASE_PRINCIPAL_ID('ml_operator') IS NULL CREATE USER ml_operator WITHOUT LOGIN;
ALTER ROLE marketlab_reader ADD MEMBER ml_reader;
ALTER ROLE marketlab_reader ADD MEMBER ml_operator;
ALTER ROLE marketlab_operator ADD MEMBER ml_operator;
GO
GRANT SELECT ON SCHEMA::dbo TO marketlab_reader;
GRANT SELECT ON SCHEMA::ops TO marketlab_reader;
GRANT SELECT ON SCHEMA::app TO marketlab_reader;
GRANT SELECT ON SCHEMA::stg TO marketlab_reader;   -- Database Explorer shows every table
GRANT VIEW DEFINITION ON SCHEMA::dbo TO marketlab_reader;
GRANT VIEW DEFINITION ON SCHEMA::ops TO marketlab_reader;
GRANT VIEW DEFINITION ON SCHEMA::app TO marketlab_reader;
GRANT VIEW DEFINITION ON SCHEMA::stg TO marketlab_reader;
GRANT EXECUTE ON dbo.fn_ReturnPct TO marketlab_reader;   -- scalar functions need EXECUTE when called in a query
GRANT EXECUTE ON dbo.usp_CompareInstruments TO marketlab_reader;
GRANT EXECUTE ON dbo.usp_GetInstrumentSummary TO marketlab_reader;
GRANT SHOWPLAN TO marketlab_reader;
GO
GRANT SELECT, INSERT, DELETE ON stg.PriceImport TO marketlab_operator;
GRANT EXECUTE ON dbo.usp_ImportDailyPrices TO marketlab_operator;
GRANT EXECUTE ON ops.usp_StartSyncJob TO marketlab_operator;
GRANT EXECUTE ON ops.usp_FinishSyncJob TO marketlab_operator;
GRANT EXECUTE ON ops.usp_ResolvePriceRevision TO marketlab_operator;
GRANT EXECUTE ON ops.usp_LoadReferenceData TO marketlab_operator;
GRANT EXECUTE ON ops.usp_LoadMarketSeries TO marketlab_operator;
GRANT EXECUTE ON ops.usp_SetInstrumentTracking TO marketlab_operator;
GRANT EXECUTE ON app.usp_RunTransactionDemo TO marketlab_operator;
GRANT EXECUTE ON app.usp_IntegrityDemo TO marketlab_operator;
GRANT INSERT ON ops.SyncJobItem TO marketlab_operator;
GRANT UPDATE ON ops.SyncSchedule TO marketlab_operator;
GRANT UPDATE ON ops.WorkerHeartbeat TO marketlab_operator;
GO
/* Statements that must never succeed for application principals, even if a role is widened later. */
DENY DELETE ON dbo.DailyPrice TO marketlab_reader;
DENY INSERT, UPDATE ON dbo.DailyPrice TO marketlab_reader;
GO
INSERT ops.SchemaVersion(ScriptName, Checksum) VALUES ('R05__security.sql', '706f6a28648ce7f2bf9223444dcf624c3c758fd89d440c7614dca7ae175ac7de');
GO

/* ================= repeatable/R06__query_catalog.sql ================= */
/* MarketLab - the business query library. The application executes exactly these statements (stored here,
   parameter values bound with sp_executesql), so what is shown in SQL Lab is what runs. */
SET QUOTED_IDENTIFIER ON; SET ANSI_NULLS ON; SET XACT_ABORT ON; SET NOCOUNT ON;
GO
BEGIN TRANSACTION;
DELETE FROM app.QueryCatalog;

INSERT app.QueryCatalog(QueryId, Title, Objective, Concepts, SqlText, ParamsJson) VALUES
('W01', N'Danh mục mã chứng khoán theo mẫu mã',
 N'Tìm mã theo mẫu mã và hiển thị sàn, ngành. Mã chưa có ngành vẫn được liệt kê.',
 N'SELECT, INNER JOIN, LEFT JOIN, LIKE, ORDER BY',
 N'SELECT i.Ticker, e.ExchangeCode AS Exchange, i.CompanyNameEn AS Company, n.NameEn AS Industry, i.ListedDate
FROM dbo.Instrument AS i
INNER JOIN dbo.Exchange AS e ON e.ExchangeId = i.ExchangeId
LEFT JOIN dbo.Industry AS n ON n.IndustryId = i.IndustryId
WHERE i.Ticker LIKE @Pattern
ORDER BY e.ExchangeCode, i.Ticker;',
 N'[{"name":"Pattern","label":"Mẫu mã","type":"text","default":"V%"}]'),

('W02', N'Phiên gần nhất đã lưu của từng mã',
 N'Trả về quan sát mới nhất của từng mã trong tập dữ liệu đã chọn.',
 N'CTE, hàm cửa sổ ROW_NUMBER, INNER JOIN',
 N'WITH Ranked AS (
  SELECT InstrumentId, TradeDate, OpenPrice, HighPrice, LowPrice, ClosePrice, Volume,
         ROW_NUMBER() OVER (PARTITION BY InstrumentId ORDER BY TradeDate DESC) AS Position
  FROM dbo.DailyPrice
  WHERE DatasetId = @DatasetId
)
SELECT i.Ticker, r.TradeDate, r.OpenPrice, r.HighPrice, r.LowPrice, r.ClosePrice, r.Volume
FROM Ranked AS r
INNER JOIN dbo.Instrument AS i ON i.InstrumentId = r.InstrumentId
WHERE r.Position = 1
ORDER BY i.Ticker;',
 N'[{"name":"DatasetId","label":"Tập dữ liệu","type":"dataset","default":"1"}]'),

('W03', N'Phiên có khối lượng bất thường',
 N'Các phiên có khối lượng vượt một bội số khối lượng trung bình của chính mã đó.',
 N'Truy vấn con tương quan, BETWEEN, TOP',
 N'SELECT TOP (200) i.Ticker, p.TradeDate, p.ClosePrice, p.Volume,
  (SELECT CONVERT(bigint, AVG(CONVERT(decimal(25,2), q.Volume))) FROM dbo.DailyPrice AS q
    WHERE q.DatasetId = p.DatasetId AND q.InstrumentId = p.InstrumentId) AS AverageVolume
FROM dbo.DailyPrice AS p
INNER JOIN dbo.Instrument AS i ON i.InstrumentId = p.InstrumentId
WHERE p.DatasetId = @DatasetId
  AND p.TradeDate BETWEEN @FromDate AND @ToDate
  AND p.Volume > @Multiple * (SELECT AVG(CONVERT(decimal(25,2), q.Volume)) FROM dbo.DailyPrice AS q
                              WHERE q.DatasetId = p.DatasetId AND q.InstrumentId = p.InstrumentId)
ORDER BY p.Volume DESC;',
 N'[{"name":"DatasetId","label":"Tập dữ liệu","type":"dataset","default":"1"},{"name":"Multiple","label":"Bội số so với trung bình của chính mã","type":"decimal","default":"3"},{"name":"FromDate","label":"Từ ngày","type":"date","default":"2026-01-01"},{"name":"ToDate","label":"Đến ngày","type":"date","default":"2026-12-31"}]'),

('W04', N'Thay đổi thành phần VN30 giữa hai đợt công bố',
 N'Mã nào được thêm vào, loại khỏi hay vẫn thuộc VN30 giữa hai đợt công bố đã ghi.',
 N'FULL OUTER JOIN, hàm bảng, CASE, CTE',
 N'WITH Earlier AS (SELECT InstrumentId, Ticker FROM dbo.fn_IndexMembers(''VN30'', @EarlierDate)),
     Later   AS (SELECT InstrumentId, Ticker FROM dbo.fn_IndexMembers(''VN30'', @LaterDate))
SELECT COALESCE(l.Ticker, e.Ticker) AS Ticker,
       CASE WHEN e.InstrumentId IS NULL THEN N''Mới vào''
            WHEN l.InstrumentId IS NULL THEN N''Bị loại''
            ELSE N''Giữ nguyên'' END AS Change
FROM Earlier AS e
FULL OUTER JOIN Later AS l ON l.InstrumentId = e.InstrumentId
ORDER BY Change, Ticker;',
 N'[{"name":"EarlierDate","label":"Ngày trước","type":"date","default":"2026-01-31"},{"name":"LaterDate","label":"Ngày sau","type":"date","default":"2026-12-31"}]'),

('W05', N'Mã có đủ lịch sử và thanh khoản',
 N'Chỉ giữ các mã có nhóm dòng đạt số phiên tối thiểu và khối lượng trung bình tối thiểu.',
 N'GROUP BY, HAVING, COUNT, AVG, MIN, MAX',
 N'SELECT i.Ticker, COUNT(*) AS Sessions, MIN(p.TradeDate) AS FirstSession, MAX(p.TradeDate) AS LastSession,
       CONVERT(bigint, AVG(CONVERT(decimal(25,2), p.Volume))) AS AverageVolume
FROM dbo.DailyPrice AS p
INNER JOIN dbo.Instrument AS i ON i.InstrumentId = p.InstrumentId
WHERE p.DatasetId = @DatasetId
GROUP BY i.Ticker
HAVING COUNT(*) >= @MinSessions AND AVG(CONVERT(decimal(25,2), p.Volume)) >= @MinAverageVolume
ORDER BY AverageVolume DESC;',
 N'[{"name":"DatasetId","label":"Tập dữ liệu","type":"dataset","default":"1"},{"name":"MinSessions","label":"Số phiên tối thiểu","type":"int","default":"500"},{"name":"MinAverageVolume","label":"Khối lượng trung bình tối thiểu","type":"int","default":"5000000"}]'),

('W06', N'Phiên của sàn chưa có quan sát nào',
 N'Dựng lưới mã × phiên của sàn rồi giữ các tổ hợp chưa có dòng giá.',
 N'RIGHT JOIN, bảng dẫn xuất, CROSS APPLY, phản nối bằng IS NULL',
 N'SELECT g.Ticker, g.TradeDate
FROM dbo.DailyPrice AS p
RIGHT JOIN (
  SELECT i.InstrumentId, i.Ticker, t.TradeDate
  FROM dbo.Instrument AS i
  INNER JOIN dbo.TradingSession AS t ON t.ExchangeId = i.ExchangeId
  CROSS APPLY (SELECT MIN(f.TradeDate) AS FirstDate FROM dbo.DailyPrice AS f
               WHERE f.DatasetId = @DatasetId AND f.InstrumentId = i.InstrumentId) AS h
  WHERE t.TradeDate >= h.FirstDate AND t.TradeDate BETWEEN @FromDate AND @ToDate
) AS g ON p.DatasetId = @DatasetId AND p.InstrumentId = g.InstrumentId AND p.TradeDate = g.TradeDate
WHERE p.InstrumentId IS NULL
ORDER BY g.Ticker, g.TradeDate;',
 N'[{"name":"DatasetId","label":"Tập dữ liệu","type":"dataset","default":"1"},{"name":"FromDate","label":"Từ ngày","type":"date","default":"2023-01-01"},{"name":"ToDate","label":"Đến ngày","type":"date","default":"2026-12-31"}]'),

('W07', N'Phiên biến động giá mạnh nhất',
 N'Xếp hạng phiên theo mức thay đổi phần trăm tuyệt đối so với phiên đã lưu trước đó.',
 N'TOP (n), hàm cửa sổ LAG, hàm vô hướng, truy vấn con bảng',
 N'SELECT TOP (@TopN) i.Ticker, m.TradeDate, m.PreviousClose, m.ClosePrice,
       dbo.fn_ReturnPct(m.PreviousClose, m.ClosePrice) AS ReturnPct
FROM (
  SELECT InstrumentId, TradeDate, ClosePrice,
         LAG(ClosePrice) OVER (PARTITION BY InstrumentId ORDER BY TradeDate) AS PreviousClose
  FROM dbo.DailyPrice
  WHERE DatasetId = @DatasetId
) AS m
INNER JOIN dbo.Instrument AS i ON i.InstrumentId = m.InstrumentId
WHERE m.PreviousClose IS NOT NULL AND m.TradeDate BETWEEN @FromDate AND @ToDate
ORDER BY ABS(dbo.fn_ReturnPct(m.PreviousClose, m.ClosePrice)) DESC, i.Ticker;',
 N'[{"name":"DatasetId","label":"Tập dữ liệu","type":"dataset","default":"1"},{"name":"TopN","label":"Số dòng","type":"int","default":"20"},{"name":"FromDate","label":"Từ ngày","type":"date","default":"2026-01-01"},{"name":"ToDate","label":"Đến ngày","type":"date","default":"2026-12-31"}]'),

('W08', N'10% mã dẫn đầu theo giá trị giao dịch',
 N'Một phần mười số mã có giá trị giao dịch (đóng cửa × khối lượng) lớn nhất trong kỳ.',
 N'TOP PERCENT, SUM, GROUP BY, ORDER BY theo tổng hợp',
 N'SELECT TOP (10) PERCENT i.Ticker, COUNT(*) AS Sessions, SUM(p.Volume) AS TotalVolume,
       SUM(CONVERT(decimal(38,4), p.ClosePrice) * p.Volume) AS TradedValue
FROM dbo.DailyPrice AS p
INNER JOIN dbo.Instrument AS i ON i.InstrumentId = p.InstrumentId
WHERE p.DatasetId = @DatasetId AND p.TradeDate BETWEEN @FromDate AND @ToDate
GROUP BY i.Ticker
ORDER BY SUM(CONVERT(decimal(38,4), p.ClosePrice) * p.Volume) DESC;',
 N'[{"name":"DatasetId","label":"Tập dữ liệu","type":"dataset","default":"1"},{"name":"FromDate","label":"Từ ngày","type":"date","default":"2026-01-01"},{"name":"ToDate","label":"Đến ngày","type":"date","default":"2026-12-31"}]'),

('W09', N'Mã thuộc VN30 ở cả hai ngày',
 N'Các mã có mặt trong VN30 ở cả hai đợt công bố.',
 N'INTERSECT, hàm bảng',
 N'SELECT Ticker, CompanyNameEn FROM dbo.fn_IndexMembers(''VN30'', @EarlierDate)
INTERSECT
SELECT Ticker, CompanyNameEn FROM dbo.fn_IndexMembers(''VN30'', @LaterDate)
ORDER BY Ticker;',
 N'[{"name":"EarlierDate","label":"Ngày trước","type":"date","default":"2026-01-31"},{"name":"LaterDate","label":"Ngày sau","type":"date","default":"2026-12-31"}]'),

('W10', N'Mã rời khỏi VN30',
 N'Các mã có ở đợt trước nhưng không có ở đợt sau.',
 N'EXCEPT, hàm bảng',
 N'SELECT Ticker, CompanyNameEn FROM dbo.fn_IndexMembers(''VN30'', @EarlierDate)
EXCEPT
SELECT Ticker, CompanyNameEn FROM dbo.fn_IndexMembers(''VN30'', @LaterDate)
ORDER BY Ticker;',
 N'[{"name":"EarlierDate","label":"Ngày trước","type":"date","default":"2026-01-31"},{"name":"LaterDate","label":"Ngày sau","type":"date","default":"2026-12-31"}]'),

('W11', N'UNION và UNION ALL trên hai tập chỉ số',
 N'Đếm số dòng gộp VN30 và HNX30 khi có và không loại trùng.',
 N'UNION, UNION ALL, bảng dẫn xuất',
 N'SELECT N''UNION (loại dòng trùng)'' AS SetOperator, COUNT(*) AS ResultRows
FROM (SELECT Ticker FROM dbo.fn_IndexMembers(''VN30'', @EarlierDate)
      UNION
      SELECT Ticker FROM dbo.fn_IndexMembers(''VN30'', @LaterDate)) AS u
UNION ALL
SELECT N''UNION ALL (giữ mọi dòng)'', COUNT(*)
FROM (SELECT Ticker FROM dbo.fn_IndexMembers(''VN30'', @EarlierDate)
      UNION ALL
      SELECT Ticker FROM dbo.fn_IndexMembers(''VN30'', @LaterDate)) AS a;',
 N'[{"name":"EarlierDate","label":"Ngày trước","type":"date","default":"2026-01-31"},{"name":"LaterDate","label":"Ngày sau","type":"date","default":"2026-12-31"}]'),

('W12', N'Mã có giá đóng cửa gần nhất trong khoảng giá',
 N'Lọc giá đóng cửa mới nhất của từng mã nằm giữa hai mức giá (nghìn đồng).',
 N'View, BETWEEN, ORDER BY',
 N'SELECT Ticker, ExchangeCode AS Exchange, TradeDate, ClosePrice, ReturnPct, Volume
FROM dbo.vw_LatestPrice
WHERE DatasetId = @DatasetId AND ClosePrice BETWEEN @MinPrice AND @MaxPrice
ORDER BY ClosePrice DESC;',
 N'[{"name":"DatasetId","label":"Tập dữ liệu","type":"dataset","default":"1"},{"name":"MinPrice","label":"Giá đóng cửa thấp nhất","type":"decimal","default":"20"},{"name":"MaxPrice","label":"Giá đóng cửa cao nhất","type":"decimal","default":"50"}]'),

('W13', N'Hiệu suất ngành theo kỳ',
 N'Tỷ suất trung bình theo kỳ của từng ngành, chỉ với ngành có ít nhất hai mã.',
 N'Truy vấn con bảng, hàm bảng nội tuyến, GROUP BY, HAVING, AVG',
 N'SELECT p.Sector, COUNT(*) AS Instruments, CONVERT(decimal(19,4), AVG(r.PeriodReturnPct)) AS AverageReturnPct,
       CONVERT(decimal(19,4), MIN(r.PeriodReturnPct)) AS WeakestPct, CONVERT(decimal(19,4), MAX(r.PeriodReturnPct)) AS StrongestPct
FROM (SELECT InstrumentId, PeriodReturnPct FROM dbo.fn_PeriodStatistics(@DatasetId, @FromDate, @ToDate, NULL)) AS r
INNER JOIN dbo.vw_InstrumentProfile AS p ON p.InstrumentId = r.InstrumentId
GROUP BY p.Sector
HAVING COUNT(*) >= 2
ORDER BY AverageReturnPct DESC;',
 N'[{"name":"DatasetId","label":"Tập dữ liệu","type":"dataset","default":"1"},{"name":"FromDate","label":"Từ ngày","type":"date","default":"2026-01-01"},{"name":"ToDate","label":"Đến ngày","type":"date","default":"2026-12-31"}]'),

('W14', N'Mã có giá trị giao dịch trên mức trung bình',
 N'Các mã có giá trị giao dịch trong kỳ vượt mức trung bình toàn bộ mã, kèm thứ hạng.',
 N'CTE, truy vấn con vô hướng, hàm cửa sổ RANK',
 N'WITH Value AS (
  SELECT InstrumentId, ApproxTurnover AS TradedValue
  FROM dbo.fn_PeriodStatistics(@DatasetId, @FromDate, @ToDate, NULL)
)
SELECT RANK() OVER (ORDER BY v.TradedValue DESC) AS ValueRank, i.Ticker, v.TradedValue,
       (SELECT AVG(TradedValue) FROM Value) AS MarketAverage
FROM Value AS v
INNER JOIN dbo.Instrument AS i ON i.InstrumentId = v.InstrumentId
WHERE v.TradedValue > (SELECT AVG(TradedValue) FROM Value)
ORDER BY ValueRank;',
 N'[{"name":"DatasetId","label":"Tập dữ liệu","type":"dataset","default":"1"},{"name":"FromDate","label":"Từ ngày","type":"date","default":"2026-01-01"},{"name":"ToDate","label":"Đến ngày","type":"date","default":"2026-12-31"}]'),

('W15', N'Tỷ suất từng mã so với chỉ số của sàn',
 N'So tỷ suất theo kỳ của từng mã trên sàn với tỷ suất của chính chỉ số đó.',
 N'Truy vấn con vô hướng với TOP (1), CROSS JOIN, INNER JOIN',
 N'SELECT i.Ticker, s.PeriodReturnPct, x.IndexReturnPct, s.PeriodReturnPct - x.IndexReturnPct AS ExcessReturnPct
FROM dbo.fn_PeriodStatistics(@DatasetId, @FromDate, @ToDate, NULL) AS s
INNER JOIN dbo.Instrument AS i ON i.InstrumentId = s.InstrumentId
INNER JOIN dbo.MarketIndex AS m ON m.ExchangeId = i.ExchangeId AND m.IndexCode = @IndexCode
CROSS JOIN (SELECT dbo.fn_ReturnPct(
   (SELECT TOP (1) q.CloseValue FROM dbo.IndexPrice AS q INNER JOIN dbo.MarketIndex AS k ON k.IndexId = q.IndexId
     WHERE k.IndexCode = @IndexCode AND q.TradeDate BETWEEN @FromDate AND @ToDate ORDER BY q.TradeDate),
   (SELECT TOP (1) q.CloseValue FROM dbo.IndexPrice AS q INNER JOIN dbo.MarketIndex AS k ON k.IndexId = q.IndexId
     WHERE k.IndexCode = @IndexCode AND q.TradeDate BETWEEN @FromDate AND @ToDate ORDER BY q.TradeDate DESC)) AS IndexReturnPct) AS x
ORDER BY ExcessReturnPct DESC;',
 N'[{"name":"DatasetId","label":"Tập dữ liệu","type":"dataset","default":"1"},{"name":"IndexCode","label":"Chỉ số","type":"index","default":"VNINDEX"},{"name":"FromDate","label":"Từ ngày","type":"date","default":"2026-01-01"},{"name":"ToDate","label":"Đến ngày","type":"date","default":"2026-12-31"}]'),

('W16', N'Giá mở, cao, thấp, đóng và khối lượng theo tháng',
 N'Gộp các dòng theo ngày của một mã thành nến tháng.',
 N'CTE, FIRST_VALUE, GROUP BY, EOMONTH',
 N'WITH Daily AS (
  SELECT EOMONTH(p.TradeDate) AS MonthEnd, p.HighPrice, p.LowPrice, p.Volume,
         FIRST_VALUE(p.OpenPrice) OVER (PARTITION BY EOMONTH(p.TradeDate) ORDER BY p.TradeDate) AS MonthOpen,
         FIRST_VALUE(p.ClosePrice) OVER (PARTITION BY EOMONTH(p.TradeDate) ORDER BY p.TradeDate DESC) AS MonthClose
  FROM dbo.DailyPrice AS p
  INNER JOIN dbo.Instrument AS i ON i.InstrumentId = p.InstrumentId
  WHERE p.DatasetId = @DatasetId AND i.Ticker = @Ticker
)
SELECT MonthEnd, MIN(MonthOpen) AS OpenPrice, MAX(HighPrice) AS HighPrice, MIN(LowPrice) AS LowPrice,
       MIN(MonthClose) AS ClosePrice, SUM(Volume) AS Volume, COUNT(*) AS Sessions
FROM Daily
GROUP BY MonthEnd
ORDER BY MonthEnd DESC;',
 N'[{"name":"DatasetId","label":"Tập dữ liệu","type":"dataset","default":"1"},{"name":"Ticker","label":"Mã","type":"ticker","default":"FPT"}]');

COMMIT;
GO
INSERT ops.SchemaVersion(ScriptName, Checksum) VALUES ('R06__query_catalog.sql', '51837f987c8579cc424b70e49eb4c3c391792036d2feb282636cac2ec64e7709');
GO

/* ================= repeatable/R07__descriptions.sql ================= */
/* MarketLab - object descriptions stored as MS_Description extended properties, so SSMS, the Database
   Explorer and SQL Lab all read the same text. */
SET NOCOUNT ON;
GO
CREATE OR ALTER PROCEDURE #Describe @Schema sysname, @Type varchar(10), @Name sysname, @Text nvarchar(1000)
AS
BEGIN
  SET NOCOUNT ON;
  IF @Type = 'TRIGGER' RETURN;
  IF EXISTS (SELECT 1 FROM sys.extended_properties WHERE name = N'MS_Description' AND class = 1
             AND major_id = OBJECT_ID(QUOTENAME(@Schema) + N'.' + QUOTENAME(@Name)) AND minor_id = 0)
    EXEC sys.sp_updateextendedproperty N'MS_Description', @Text, N'SCHEMA', @Schema, @Type, @Name;
  ELSE
    EXEC sys.sp_addextendedproperty N'MS_Description', @Text, N'SCHEMA', @Schema, @Type, @Name;
END;
GO
EXEC #Describe 'dbo', 'TABLE', 'Exchange', N'Sàn niêm yết mã chứng khoán, kèm đơn vị tiền tệ và biên độ giá theo ngày.';
EXEC #Describe 'dbo', 'TABLE', 'Industry', N'Phân ngành theo chuẩn ICB. Mỗi phân ngành trỏ tới ngành lớn chứa nó (cấu trúc tự tham chiếu).';
EXEC #Describe 'dbo', 'TABLE', 'Instrument', N'Cổ phiếu niêm yết. Mã chứng khoán là duy nhất trong từng sàn.';
EXEC #Describe 'dbo', 'TABLE', 'DataSource', N'Nguồn của dữ liệu, kèm ghi chú trung thực về phạm vi được phép sử dụng.';
EXEC #Describe 'dbo', 'TABLE', 'Dataset', N'Một tập quan sát có tên, từ một nguồn, với một đơn vị giá và một cơ sở điều chỉnh.';
EXEC #Describe 'dbo', 'TABLE', 'MarketIndex', N'Chỉ số thị trường của một sàn.';
EXEC #Describe 'dbo', 'TABLE', 'IndexSnapshot', N'Danh sách thành phần của chỉ số như được công bố vào một ngày bởi một nguồn. Không sửa lại về sau.';
EXEC #Describe 'dbo', 'TABLE', 'IndexSnapshotMember', N'Bảng trung gian: mã nào thuộc một đợt công bố (quan hệ nhiều–nhiều).';
EXEC #Describe 'dbo', 'TABLE', 'TradingSession', N'Lịch giao dịch: một ngày mà sàn được quan sát là có giao dịch.';
EXEC #Describe 'dbo', 'TABLE', 'IndexPrice', N'Giá mở, cao, thấp, đóng và khối lượng theo ngày của chỉ số thị trường, tính bằng điểm chỉ số.';
EXEC #Describe 'dbo', 'TABLE', 'DailyPrice', N'Bảng sự kiện: một quan sát cuối ngày cho mỗi tập dữ liệu, mã và ngày.';
EXEC #Describe 'ops', 'TABLE', 'ImportBatch', N'Sổ vận hành: một dòng cho mỗi lần nạp, kèm số dòng đã đối chiếu và mã băm nội dung.';
EXEC #Describe 'ops', 'TABLE', 'ImportReject', N'Vận hành: từng dòng đầu vào bị từ chối kèm lý do.';
EXEC #Describe 'ops', 'TABLE', 'PriceRevision', N'Kiểm toán: nhà cung cấp điều chỉnh một giá đã lưu; giá trị cũ và mới chờ xem xét.';
EXEC #Describe 'ops', 'TABLE', 'SyncSchedule', N'Thiết lập đồng bộ tự động của một tập dữ liệu.';
EXEC #Describe 'ops', 'TABLE', 'SyncJob', N'Nhật ký vận hành: một dòng cho mỗi lượt đồng bộ.';
EXEC #Describe 'ops', 'TABLE', 'SyncJobItem', N'Nhật ký vận hành: kết quả của một lượt đồng bộ cho từng mã.';
EXEC #Describe 'ops', 'TABLE', 'WorkerHeartbeat', N'Vận hành: trạng thái sống của tiến trình đồng bộ chạy nền.';
EXEC #Describe 'ops', 'TABLE', 'SchemaVersion', N'Những script theo phiên bản nào đã được áp dụng, kèm mã kiểm tra.';
EXEC #Describe 'stg', 'TABLE', 'PriceImport', N'Bảng tạm: các dòng tải lên chưa định kiểu, đang chờ kiểm tra. Không phải dữ liệu nghiệp vụ.';
EXEC #Describe 'app', 'TABLE', 'QueryCatalog', N'Siêu dữ liệu ứng dụng: câu lệnh SQL của thư viện truy vấn nghiệp vụ.';
EXEC #Describe 'app', 'TABLE', 'TransactionDemo', N'Các dòng riêng chỉ do phần minh họa giao dịch ghi vào.';

EXEC #Describe 'dbo', 'VIEW', 'vw_InstrumentProfile', N'Danh mục mã kèm tên sàn, lĩnh vực và phân ngành đã được tra cứu.';
EXEC #Describe 'dbo', 'VIEW', 'vw_LatestPrice', N'Phiên mới nhất theo tập dữ liệu và mã, kèm mức thay đổi so với phiên trước.';
EXEC #Describe 'dbo', 'VIEW', 'vw_InstrumentCoverage', N'So sánh số quan sát đã lưu với lịch giao dịch của sàn, theo từng mã.';
EXEC #Describe 'dbo', 'VIEW', 'vw_IndexConstituents', N'Thành viên của mọi đợt công bố chỉ số đã ghi.';
EXEC #Describe 'dbo', 'VIEW', 'vw_IndustryPerformance', N'Độ rộng và tỷ suất trung bình của phiên mới nhất theo từng lĩnh vực.';
EXEC #Describe 'dbo', 'VIEW', 'vw_ImportLedger', N'Các lô nhập kèm số dòng mà mỗi lô đang sở hữu.';
EXEC #Describe 'dbo', 'VIEW', 'vw_SyncJobSummary', N'Các lượt đồng bộ kèm tổng hợp trên toàn bộ mã.';
EXEC #Describe 'dbo', 'VIEW', 'vw_DataQuality', N'Các phát hiện về chất lượng dữ liệu tính từ những dòng đã lưu.';
EXEC #Describe 'dbo', 'VIEW', 'vw_DatasetSummary', N'Các tập dữ liệu kèm nguồn, độ phủ và thời điểm nạp gần nhất.';

EXEC #Describe 'dbo', 'FUNCTION', 'fn_ReturnPct', N'Hàm vô hướng: phần trăm thay đổi từ giá đầu đến giá cuối; NULL khi không xác định.';
EXEC #Describe 'dbo', 'FUNCTION', 'fn_PriceHistory', N'Hàm bảng: lịch sử một mã kèm thay đổi theo ngày và trung bình động 20 phiên.';
EXEC #Describe 'dbo', 'FUNCTION', 'fn_PeriodStatistics', N'Hàm bảng: tỷ suất, biên độ, khối lượng, giá trị giao dịch và độ biến động từng mã trong một kỳ.';
EXEC #Describe 'dbo', 'FUNCTION', 'fn_IndexMembers', N'Hàm bảng: thành phần chỉ số theo đợt công bố mới nhất vào hoặc trước một ngày.';
EXEC #Describe 'dbo', 'FUNCTION', 'fn_ClassifyImport', N'Hàm bảng: áp mọi quy tắc nhập lên các dòng chờ và cho biết điều gì sẽ xảy ra với từng dòng.';

EXEC #Describe 'dbo', 'PROCEDURE', 'usp_ImportDailyPrices', N'Nạp các dòng chờ trong một giao dịch, xếp hàng theo tập dữ liệu. ABORT không ghi gì nếu có dòng bị từ chối; SKIP nạp các dòng hợp lệ.';
EXEC #Describe 'dbo', 'PROCEDURE', 'usp_GetInstrumentSummary', N'Hồ sơ, thống kê theo kỳ và thành phần chỉ số của một mã (ba tập kết quả). Chỉ đọc.';
EXEC #Describe 'dbo', 'PROCEDURE', 'usp_CompareInstruments', N'So sánh 2 đến 5 mã trên các phiên chung (bảng tóm tắt và chuỗi giá có chỉ mục). Chỉ đọc.';
EXEC #Describe 'ops', 'PROCEDURE', 'usp_StartSyncJob', N'Đóng các lượt bị ngắt rồi mở một lượt đang chạy cho mỗi tập dữ liệu, trong một giao dịch.';
EXEC #Describe 'ops', 'PROCEDURE', 'usp_FinishSyncJob', N'Suy ra trạng thái cuối của lượt đồng bộ từ kết quả từng mã.';
EXEC #Describe 'ops', 'PROCEDURE', 'usp_ResolvePriceRevision', N'Áp dụng hoặc bỏ qua một lần điều chỉnh của nhà cung cấp; giá và bản ghi kiểm toán thay đổi nguyên tử.';
EXEC #Describe 'ops', 'PROCEDURE', 'usp_LoadReferenceData', N'Thêm hoặc cập nhật ngành, mã và đợt công bố chỉ số từ một tài liệu JSON trong một giao dịch.';
EXEC #Describe 'ops', 'PROCEDURE', 'usp_SetInstrumentTracking', N'Bật hoặc tắt đồng bộ cho một mã; lịch sử của mã vẫn được giữ.';
EXEC #Describe 'ops', 'PROCEDURE', 'usp_LoadMarketSeries', N'Thêm phiên giao dịch và giá chỉ số từ một tài liệu JSON trong một giao dịch.';
EXEC #Describe 'app', 'PROCEDURE', 'usp_RunTransactionDemo', N'Minh họa COMMIT, ROLLBACK và xử lý lỗi trên một bảng riêng.';
GO
EXEC #Describe 'app', 'PROCEDURE', 'usp_IntegrityDemo', N'Thử một thay đổi bị cấm rồi luôn hoàn tác, báo ràng buộc nào đã chặn.';
GO
DROP PROCEDURE #Describe;
GO
INSERT ops.SchemaVersion(ScriptName, Checksum) VALUES ('R07__descriptions.sql', 'ed5b5131c7a1ae3741021e8c47b0901091001af0890149e0e1d96ee95983142a');
GO
