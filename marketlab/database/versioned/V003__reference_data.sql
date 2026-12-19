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
