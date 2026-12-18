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
