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
