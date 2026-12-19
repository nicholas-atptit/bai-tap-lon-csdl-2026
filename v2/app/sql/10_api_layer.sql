-- 10 - API layer for the MarketLab V2 application (FastAPI + React). OPTIONAL add-on: the verified core (v2/sql/*) is NOT modified and keeps its 17 tables.
-- Everything here lives in schema [api] (owner dbo, so ownership chaining lets read-only roles use it WITHOUT any base-table permission):
--   * read side  : views and inline table-valued functions, all parameterised, none reads the system clock
--   * compare    : api.usp_CompareStocks (validation + THROW 52xxx)
--   * principals : two users WITHOUT LOGIN (ml_app_reader -> ml_research_analyst, ml_app_operator -> ml_data_operator). No logins, no passwords.
-- Run after v2/sql/all_in_one.sql, in SSMS or: sqlcmd -S localhost -E -C -I -b -f 65001 -i v2\app\sql\10_api_layer.sql   (-I is required)
USE [MarketLabV2_Demo];
GO
IF NOT EXISTS(SELECT 1 FROM sys.extended_properties WHERE class=0 AND name=N'MarketLabSchema' AND CONVERT(nvarchar(20),value)=N'2.0')
 THROW 52900,N'Not a MarketLab V2.0 database: API layer not installed.',1;
GO
IF SCHEMA_ID(N'api') IS NULL EXEC(N'CREATE SCHEMA api AUTHORIZATION dbo');
GO
------------------------------------------------------------------ overview / catalog
-- One row of headline counts for the dashboard. COUNT of nothing is 0 (a real count), never a guessed value.
CREATE OR ALTER VIEW api.vw_Overview AS
 SELECT (SELECT COUNT(*) FROM dbo.Dataset) AS Datasets,
        (SELECT COUNT(*) FROM dbo.Stock) AS Stocks,
        (SELECT COUNT_BIG(*) FROM dbo.DailyPrice) AS PriceRows,
        (SELECT COUNT(*) FROM dbo.TradingDay) AS TradingDays,
        (SELECT COUNT(*) FROM dbo.ModelRun) AS ModelRuns,
        (SELECT COUNT_BIG(*) FROM dbo.Prediction) AS Predictions,
        (SELECT COUNT(*) FROM dbo.ImportBatch) AS ImportBatches,
        (SELECT COUNT(*) FROM dbo.ImportBatch WHERE Status='OPEN') AS OpenImportBatches,
        (SELECT COUNT(*) FROM dbo.ImportBatch WHERE Status='FAILED') AS FailedImportBatches,
        (SELECT COUNT_BIG(*) FROM dbo.ImportReject) AS RejectedRows,
        (SELECT MAX(TradeDate) FROM dbo.DailyPrice) AS LastPriceDate;
GO
CREATE OR ALTER VIEW api.vw_Dataset AS
 SELECT d.DatasetId,d.DatasetCode,m.MarketCode,m.CurrencyCode,d.DataKind,d.PriceBasis,d.PriceUnit,d.AdjustmentBasis,d.RightsStatus,d.ObservedThrough,d.UniverseIndexId,
  (SELECT COUNT_BIG(*) FROM dbo.DailyPrice p WHERE p.DatasetId=d.DatasetId) AS PriceRows,
  (SELECT COUNT(DISTINCT p.StockId) FROM dbo.DailyPrice p WHERE p.DatasetId=d.DatasetId) AS StocksWithPrices,
  (SELECT COUNT(*) FROM dbo.TradingDay t WHERE t.DatasetId=d.DatasetId) AS TradingDays,
  (SELECT MIN(t.TradeDate) FROM dbo.TradingDay t WHERE t.DatasetId=d.DatasetId) AS FirstTradingDay,
  (SELECT MAX(t.TradeDate) FROM dbo.TradingDay t WHERE t.DatasetId=d.DatasetId) AS LastTradingDay,
  (SELECT COUNT(*) FROM dbo.ModelRun r WHERE r.DatasetId=d.DatasetId) AS ModelRuns,
  (SELECT COUNT(*) FROM dbo.ImportBatch b WHERE b.DatasetId=d.DatasetId) AS ImportBatches
 FROM dbo.Dataset d JOIN dbo.Market m ON m.MarketId=d.MarketId;
GO
-- Stock catalogue of a dataset's market. FirstObservedDate/PriceRows are NULL/0 when the stock has no price in THIS dataset (never filled in).
-- InUniverseAsOf: 1/0 against the dataset's point-in-time universe index on @AsOfDate; NULL = the dataset declares no universe.
CREATE OR ALTER FUNCTION api.fn_DatasetStocks(@DatasetId int,@AsOfDate date)
RETURNS TABLE AS RETURN
 SELECT s.StockId,s.Ticker,s.CompanyName,i.IndustryName,s.IsSynthetic,u.FirstObservedDate,u.LastObservedDate,ISNULL(u.PriceRows,0) AS PriceRows,
  CASE WHEN d.UniverseIndexId IS NULL OR @AsOfDate IS NULL THEN NULL WHEN mm.StockId IS NOT NULL THEN CONVERT(bit,1) ELSE CONVERT(bit,0) END AS InUniverseAsOf
 FROM dbo.Dataset d
 JOIN dbo.Stock s ON s.MarketId=d.MarketId
 LEFT JOIN dbo.Industry i ON i.IndustryId=s.IndustryId
 LEFT JOIN dbo.vw_StudyUniverse u ON u.DatasetId=d.DatasetId AND u.StockId=s.StockId
 OUTER APPLY (SELECT TOP(1) m.StockId FROM dbo.fn_IndexMembersAsOf(d.UniverseIndexId,@AsOfDate) m WHERE m.StockId=s.StockId) mm
 WHERE d.DatasetId=@DatasetId;
GO
-- Trading calendar of one dataset with the data-quality picture of each session. NULL = no universe declared (nothing is "expected").
CREATE OR ALTER FUNCTION api.fn_TradingCalendar(@DatasetId int)
RETURNS TABLE AS RETURN
 SELECT t.TradeDate,(DATEDIFF(day,'19000101',t.TradeDate)%7)+1 AS IsoWeekday,   -- 1900-01-01 was a Monday: independent of @@DATEFIRST / language
  (SELECT COUNT(*) FROM dbo.DailyPrice p WHERE p.DatasetId=t.DatasetId AND p.TradeDate=t.TradeDate) AS StocksWithPrice,
  CASE WHEN d.UniverseIndexId IS NULL THEN NULL
       ELSE (SELECT COUNT(*) FROM dbo.IndexMembership m WHERE m.IndexId=d.UniverseIndexId AND t.TradeDate BETWEEN m.ValidFrom AND m.ValidTo) END AS ExpectedMembers,
  CASE WHEN d.UniverseIndexId IS NULL OR t.TradeDate>d.ObservedThrough THEN NULL     -- beyond the observed horizon nothing can be "missing": NULL, not a gap
       ELSE (SELECT COUNT(*) FROM dbo.IndexMembership m WHERE m.IndexId=d.UniverseIndexId AND t.TradeDate BETWEEN m.ValidFrom AND m.ValidTo
              AND NOT EXISTS(SELECT 1 FROM dbo.DailyPrice p WHERE p.DatasetId=t.DatasetId AND p.StockId=m.StockId AND p.TradeDate=t.TradeDate)) END AS MissingInUniverse,
  CONVERT(bit,CASE WHEN t.TradeDate>d.ObservedThrough THEN 1 ELSE 0 END) AS BeyondObserved
 FROM dbo.TradingDay t JOIN dbo.Dataset d ON d.DatasetId=t.DatasetId
 WHERE t.DatasetId=@DatasetId;
GO
------------------------------------------------------------------ prices and descriptive analytics
CREATE OR ALTER VIEW api.vw_DailyPrice AS
 SELECT p.DatasetId,d.DatasetCode,p.StockId,s.Ticker,p.TradeDate,p.OpenPrice,p.HighPrice,p.LowPrice,p.ClosePrice,p.Volume,p.BatchId,p.LoadedAt
 FROM dbo.DailyPrice p JOIN dbo.Stock s ON s.StockId=p.StockId JOIN dbo.Dataset d ON d.DatasetId=p.DatasetId;
GO
-- Calendar-aware series: every dataset session between the stock's first and last stored price (and the optional window).
-- A session in the calendar WITHOUT a stored price comes back with HasPrice=0 and NULL prices: missing is NULL, never 0.
CREATE OR ALTER FUNCTION api.fn_PriceSeries(@DatasetId int,@StockId int,@FromDate date,@ToDate date)
RETURNS TABLE AS RETURN
 WITH R AS(SELECT MIN(p.TradeDate) AS F,MAX(p.TradeDate) AS L FROM dbo.DailyPrice p WHERE p.DatasetId=@DatasetId AND p.StockId=@StockId)
 SELECT t.TradeDate,p.OpenPrice,p.HighPrice,p.LowPrice,p.ClosePrice,p.Volume,CONVERT(bit,CASE WHEN p.StockId IS NULL THEN 0 ELSE 1 END) AS HasPrice
 FROM dbo.TradingDay t CROSS JOIN R
 LEFT JOIN dbo.DailyPrice p ON p.DatasetId=t.DatasetId AND p.StockId=@StockId AND p.TradeDate=t.TradeDate
 WHERE t.DatasetId=@DatasetId AND t.TradeDate BETWEEN R.F AND R.L
   AND (@FromDate IS NULL OR t.TradeDate>=@FromDate) AND (@ToDate IS NULL OR t.TradeDate<=@ToDate);
GO
-- Daily return (percent, source close) against the PREVIOUS CALENDAR SESSION: NULL when that session has no price (no return is bridged across a gap).
-- Ma20/Ma50: mean of the last 20/50 sessions of the window; NULL unless all of them have a price.
CREATE OR ALTER FUNCTION api.fn_PriceAnalytics(@DatasetId int,@StockId int,@FromDate date,@ToDate date)
RETURNS TABLE AS RETURN
 WITH S AS(SELECT * FROM api.fn_PriceSeries(@DatasetId,@StockId,@FromDate,@ToDate)),
 W AS(SELECT s.*,LAG(s.ClosePrice) OVER(ORDER BY s.TradeDate) AS PrevClose,
   COUNT(s.ClosePrice) OVER(ORDER BY s.TradeDate ROWS BETWEEN 19 PRECEDING AND CURRENT ROW) AS C20,
   COUNT(*)            OVER(ORDER BY s.TradeDate ROWS BETWEEN 19 PRECEDING AND CURRENT ROW) AS N20,
   AVG(CONVERT(float,s.ClosePrice)) OVER(ORDER BY s.TradeDate ROWS BETWEEN 19 PRECEDING AND CURRENT ROW) AS A20,
   COUNT(s.ClosePrice) OVER(ORDER BY s.TradeDate ROWS BETWEEN 49 PRECEDING AND CURRENT ROW) AS C50,
   COUNT(*)            OVER(ORDER BY s.TradeDate ROWS BETWEEN 49 PRECEDING AND CURRENT ROW) AS N50,
   AVG(CONVERT(float,s.ClosePrice)) OVER(ORDER BY s.TradeDate ROWS BETWEEN 49 PRECEDING AND CURRENT ROW) AS A50
  FROM S s)
 SELECT w.TradeDate,w.OpenPrice,w.HighPrice,w.LowPrice,w.ClosePrice,w.Volume,w.HasPrice,
  CONVERT(float,dbo.fn_CalculateReturn(w.PrevClose,w.ClosePrice)) AS DailyReturnPct,
  CASE WHEN w.N20=20 AND w.C20=20 THEN w.A20 END AS Ma20,
  CASE WHEN w.N50=50 AND w.C50=50 THEN w.A50 END AS Ma50
 FROM W w;
GO
-- One row summarising the window. Annualised volatility = sample standard deviation of the daily returns (percent) x sqrt(252); NULL below 2 returns.
CREATE OR ALTER FUNCTION api.fn_PriceSummary(@DatasetId int,@StockId int,@FromDate date,@ToDate date)
RETURNS TABLE AS RETURN
 WITH A AS(SELECT * FROM api.fn_PriceAnalytics(@DatasetId,@StockId,@FromDate,@ToDate))
 SELECT g.Observations,g.MissingSessions,g.FirstDate,g.LastDate,f.ClosePrice AS FirstClose,l.ClosePrice AS LastClose,
  CONVERT(float,dbo.fn_CalculateReturn(f.ClosePrice,l.ClosePrice)) AS PeriodReturnPct,
  g.MeanDailyReturnPct,g.AnnualizedVolatilityPct,g.ValidReturnCount,g.MeanVolume,g.TotalVolume,l.Volume AS LatestVolume,g.HighestClose,g.LowestClose,l.Ma20 AS LatestMa20,l.Ma50 AS LatestMa50
 FROM (SELECT COUNT(CASE WHEN HasPrice=1 THEN 1 END) AS Observations,COUNT(CASE WHEN HasPrice=0 THEN 1 END) AS MissingSessions,
        MIN(CASE WHEN HasPrice=1 THEN TradeDate END) AS FirstDate,MAX(CASE WHEN HasPrice=1 THEN TradeDate END) AS LastDate,
        AVG(DailyReturnPct) AS MeanDailyReturnPct,STDEV(DailyReturnPct)*SQRT(252.0) AS AnnualizedVolatilityPct,COUNT(DailyReturnPct) AS ValidReturnCount,
        AVG(CONVERT(float,Volume)) AS MeanVolume,SUM(CONVERT(decimal(38,0),Volume)) AS TotalVolume,MAX(ClosePrice) AS HighestClose,MIN(ClosePrice) AS LowestClose FROM A) g
 OUTER APPLY (SELECT TOP(1) ClosePrice FROM A WHERE HasPrice=1 ORDER BY TradeDate ASC) f
 OUTER APPLY (SELECT TOP(1) ClosePrice,Volume,Ma20,Ma50 FROM A WHERE HasPrice=1 ORDER BY TradeDate DESC) l;
GO
-- Compare 2..3 stocks of one dataset on their EXACT common trading dates (no interpolation, no forward fill), all indexed to 100 at the first common date.
-- Result set 1: one summary row per ticker. Result set 2: the indexed series (Ticker, TradeDate, ClosePrice, Index100).
CREATE OR ALTER PROCEDURE api.usp_CompareStocks @DatasetId int,@Tickers varchar(100),@FromDate date=NULL,@ToDate date=NULL
AS
BEGIN
 SET NOCOUNT ON;
 IF @DatasetId IS NULL OR NULLIF(LTRIM(RTRIM(@Tickers)),'') IS NULL THROW 52001,N'DatasetId va danh sach ma la bat buoc.',1;
 IF @FromDate IS NOT NULL AND @ToDate IS NOT NULL AND @FromDate>@ToDate THROW 52002,N'FromDate khong duoc sau ToDate.',1;
 IF NOT EXISTS(SELECT 1 FROM dbo.Dataset WHERE DatasetId=@DatasetId) THROW 52003,N'Dataset khong ton tai.',1;
 DECLARE @Tok TABLE(Tok varchar(100) NOT NULL);
 INSERT @Tok SELECT UPPER(LTRIM(RTRIM(value))) FROM STRING_SPLIT(@Tickers,',');
 IF EXISTS(SELECT 1 FROM @Tok WHERE Tok='' OR Tok LIKE '%[^A-Z0-9]%') THROW 52004,N'Danh sach ma co phan tu rong hoac ky tu khong hop le.',1;
 DECLARE @N int=(SELECT COUNT(*) FROM @Tok);
 IF @N NOT BETWEEN 2 AND 3 OR @N<>(SELECT COUNT(DISTINCT Tok) FROM @Tok) THROW 52005,N'Chon 2 hoac 3 ma khac nhau.',1;
 DECLARE @T TABLE(Ticker varchar(40) NOT NULL PRIMARY KEY,StockId int NOT NULL);
 INSERT @T SELECT t.Tok,s.StockId FROM @Tok t JOIN dbo.Dataset d ON d.DatasetId=@DatasetId JOIN dbo.Stock s ON s.MarketId=d.MarketId AND s.Ticker=t.Tok;
 IF (SELECT COUNT(*) FROM @T)<>@N THROW 52006,N'Co ma khong thuoc thi truong cua dataset.',1;
 DECLARE @D TABLE(TradeDate date NOT NULL PRIMARY KEY);
 INSERT @D SELECT p.TradeDate FROM dbo.DailyPrice p JOIN @T t ON t.StockId=p.StockId
  WHERE p.DatasetId=@DatasetId AND (@FromDate IS NULL OR p.TradeDate>=@FromDate) AND (@ToDate IS NULL OR p.TradeDate<=@ToDate)
  GROUP BY p.TradeDate HAVING COUNT(*)=@N;
 IF NOT EXISTS(SELECT 1 FROM @D) THROW 52007,N'Khong co ngay giao dich chung chinh xac cho cac ma da chon.',1;
 DECLARE @First date=(SELECT MIN(TradeDate) FROM @D);
 SELECT t.Ticker,x.TradeDate,p.ClosePrice,p.Volume,CONVERT(float,100.0*p.ClosePrice/b.ClosePrice) AS Index100
 INTO #Series
 FROM @T t JOIN @D x ON 1=1
 JOIN dbo.DailyPrice p ON p.DatasetId=@DatasetId AND p.StockId=t.StockId AND p.TradeDate=x.TradeDate
 JOIN dbo.DailyPrice b ON b.DatasetId=@DatasetId AND b.StockId=t.StockId AND b.TradeDate=@First;
 SELECT s.Ticker,COUNT(*) AS CommonDates,MIN(s.TradeDate) AS FirstDate,MAX(s.TradeDate) AS LastDate,
  (SELECT TOP(1) q.ClosePrice FROM #Series q WHERE q.Ticker=s.Ticker ORDER BY q.TradeDate ASC) AS FirstClose,
  (SELECT TOP(1) q.ClosePrice FROM #Series q WHERE q.Ticker=s.Ticker ORDER BY q.TradeDate DESC) AS LastClose,
  CONVERT(float,dbo.fn_CalculateReturn((SELECT TOP(1) q.ClosePrice FROM #Series q WHERE q.Ticker=s.Ticker ORDER BY q.TradeDate ASC),
                                       (SELECT TOP(1) q.ClosePrice FROM #Series q WHERE q.Ticker=s.Ticker ORDER BY q.TradeDate DESC))) AS PeriodReturnPct,
  MAX(s.Index100) AS MaxIndex100,MIN(s.Index100) AS MinIndex100,AVG(CONVERT(float,s.Volume)) AS MeanVolume
 FROM #Series s GROUP BY s.Ticker ORDER BY s.Ticker;
 SELECT Ticker,TradeDate,ClosePrice,Index100 FROM #Series ORDER BY TradeDate,Ticker;
 DROP TABLE #Series;
END;
GO
------------------------------------------------------------------ forecasts and models
CREATE OR ALTER VIEW api.vw_ModelRun AS
 SELECT r.RunId,r.RunCode,m.ModelCode,m.ModelName,r.DatasetId,d.DatasetCode,t.HorizonSessions,r.TrainStart,r.TrainEnd,r.ValidationEnd,r.Threshold,r.EvaluationClass,
  (SELECT COUNT_BIG(*) FROM dbo.Prediction p WHERE p.RunId=r.RunId) AS StoredPredictions
 FROM dbo.ModelRun r JOIN dbo.ForecastModel m ON m.ModelId=r.ModelId JOIN dbo.Dataset d ON d.DatasetId=r.DatasetId JOIN dbo.TargetDefinition t ON t.TargetId=r.TargetId;
GO
-- Every stored forecast of a run with its single evaluation status at @AsOfDate (the shared definition dbo.fn_PredictionEvaluation).
-- Labels and scores are NULL (not 0) for rows that are not ELIGIBLE.
CREATE OR ALTER FUNCTION api.fn_Forecasts(@RunId int,@AsOfDate date)
RETURNS TABLE AS RETURN
 SELECT s.Ticker,e.OriginDate,e.TargetDate,e.ProbabilityPositive,e.Threshold,e.EvalStatus,e.PredictedLabel,e.ActualLabel,e.ActualSourceCloseReturnPct,e.BrierContribution,e.LogLossContribution
 FROM dbo.fn_PredictionEvaluation(@AsOfDate) e JOIN dbo.Stock s ON s.StockId=e.StockId
 WHERE e.RunId=@RunId;
GO
------------------------------------------------------------------ data quality and import history
CREATE OR ALTER VIEW api.vw_DatasetCoverage AS
 SELECT c.DatasetId,d.DatasetCode,c.StockId,s.Ticker,c.ExpectationBasis,c.ExpectedSessions,c.ObservedExpected,c.MissingSessions,c.ObservedOutsideWindow,c.CoverageRatio
 FROM dbo.vw_DatasetCoverage c JOIN dbo.Dataset d ON d.DatasetId=c.DatasetId JOIN dbo.Stock s ON s.StockId=c.StockId;
GO
-- Every (stock x dataset session) cell classified into one of five classes (same rules as query Q28, restricted to one dataset and its market):
--   NOT_YET_OBSERVED / OBSERVED_IN_UNIVERSE / OBSERVED_OUTSIDE_UNIVERSE / MISSING_IN_UNIVERSE (the only genuine gap) / NOT_EXPECTED_NOT_MEMBER
-- A dataset with no stored price at all yields no cells (nothing to classify).
CREATE OR ALTER FUNCTION api.fn_CellClass(@DatasetId int)
RETURNS TABLE AS RETURN
 SELECT G.StockId,G.Ticker,G.TradeDate,
  CASE WHEN G.TradeDate>G.ObservedThrough THEN 'NOT_YET_OBSERVED'
       WHEN p.StockId IS NOT NULL AND G.IsMember=1 THEN 'OBSERVED_IN_UNIVERSE'
       WHEN p.StockId IS NOT NULL AND G.IsMember=0 THEN 'OBSERVED_OUTSIDE_UNIVERSE'
       WHEN G.IsMember=1 THEN 'MISSING_IN_UNIVERSE'
       ELSE 'NOT_EXPECTED_NOT_MEMBER' END AS CellClass
 FROM (SELECT d.DatasetId,d.ObservedThrough,s.StockId,s.Ticker,t.TradeDate,
        CASE WHEN d.UniverseIndexId IS NULL THEN 1
             WHEN EXISTS(SELECT 1 FROM dbo.IndexMembership m WHERE m.IndexId=d.UniverseIndexId AND m.StockId=s.StockId AND t.TradeDate BETWEEN m.ValidFrom AND m.ValidTo) THEN 1
             ELSE 0 END AS IsMember
       FROM dbo.Dataset d JOIN dbo.TradingDay t ON t.DatasetId=d.DatasetId JOIN dbo.Stock s ON s.MarketId=d.MarketId
       WHERE d.DatasetId=@DatasetId AND EXISTS(SELECT 1 FROM dbo.DailyPrice x WHERE x.DatasetId=d.DatasetId)) G
 LEFT JOIN dbo.DailyPrice p ON p.DatasetId=G.DatasetId AND p.StockId=G.StockId AND p.TradeDate=G.TradeDate;
GO
CREATE OR ALTER VIEW api.vw_ImportBatch AS
 SELECT BatchId,DatasetId,DatasetCode,SourceKind,SourceLabel,SourceSha256,Status,RowsReceived,RowsAccepted,RowsAlreadyPresent,RowsRejected,StartedAt,FinishedAt,FailureReason,RowsInDailyPrice,LedgerMatchesData
 FROM dbo.vw_ImportBatchSummary;
GO
CREATE OR ALTER FUNCTION api.fn_ImportRejects(@BatchId int)
RETURNS TABLE AS RETURN
 SELECT r.BatchId,r.RowNumber,r.ReasonCode,r.ReasonDetail,r.RawRecord FROM dbo.ImportReject r WHERE r.BatchId=@BatchId;
GO
CREATE OR ALTER VIEW api.vw_ImportRejectSummary AS
 SELECT r.BatchId,r.ReasonCode,COUNT(*) AS RejectedRows FROM dbo.ImportReject r GROUP BY r.BatchId,r.ReasonCode;
GO
------------------------------------------------------------------ principals and permissions (no logins, no passwords)
IF DATABASE_PRINCIPAL_ID(N'ml_app_reader') IS NULL CREATE USER ml_app_reader WITHOUT LOGIN;
IF DATABASE_PRINCIPAL_ID(N'ml_app_operator') IS NULL CREATE USER ml_app_operator WITHOUT LOGIN;
GO
IF NOT EXISTS(SELECT 1 FROM sys.database_role_members rm WHERE rm.role_principal_id=DATABASE_PRINCIPAL_ID(N'ml_research_analyst') AND rm.member_principal_id=DATABASE_PRINCIPAL_ID(N'ml_app_reader'))
 ALTER ROLE ml_research_analyst ADD MEMBER ml_app_reader;
IF NOT EXISTS(SELECT 1 FROM sys.database_role_members rm WHERE rm.role_principal_id=DATABASE_PRINCIPAL_ID(N'ml_data_operator') AND rm.member_principal_id=DATABASE_PRINCIPAL_ID(N'ml_app_operator'))
 ALTER ROLE ml_data_operator ADD MEMBER ml_app_operator;
GO
-- Reader screens = the analyst role (views / functions only; still no base-table permission). The reader also needs dbo.fn_ModelPerformance and the two evaluation
-- procedures: already granted to ml_research_analyst by v2/sql/07_security.sql.
GRANT SELECT ON SCHEMA::api TO ml_research_analyst;
GRANT EXECUTE ON SCHEMA::api TO ml_research_analyst;
-- Operator: import screen only (dataset list, ledger, reject detail); loading stays in dbo.usp_ImportDailyPrices + the staging table (see 07_security.sql).
GRANT SELECT ON api.vw_Dataset TO ml_data_operator;
GRANT SELECT ON api.vw_ImportBatch TO ml_data_operator;
GRANT SELECT ON api.vw_ImportRejectSummary TO ml_data_operator;
GRANT SELECT ON api.fn_ImportRejects TO ml_data_operator;
GO
IF NOT EXISTS(SELECT 1 FROM sys.extended_properties WHERE class=0 AND name=N'MarketLabApiLayer') EXEC sys.sp_addextendedproperty @name=N'MarketLabApiLayer',@value=N'1.0';
GO
PRINT 'MarketLab V2 API layer installed (schema api).';
GO
