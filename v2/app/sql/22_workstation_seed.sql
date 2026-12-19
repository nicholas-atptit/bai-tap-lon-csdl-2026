-- 22 - Workstation seed: SQL query library, procedure/function/view catalogues and the provider watchlist.
-- Every query runs through app.usp_RunLibraryQuery, i.e. it is allowlisted, parameterised and executed by SQL Server.
-- Installed after 21_workstation_api.sql. Re-runnable (MERGE-free: delete-and-insert inside one transaction).
USE [MarketLabV2_Demo];
GO
SET NOCOUNT ON;
GO
IF OBJECT_ID(N'app.QueryLibrary',N'U') IS NULL THROW 52901,N'Install 20/21 before seeding the workstation.',1;
GO
BEGIN TRANSACTION;
DELETE FROM app.QueryLibrary;
INSERT app.QueryLibrary(QueryId,Category,Title,Objective,Concepts,SqlText,ParamsJson,SourceRef,SortOrder) VALUES
('W01','Instrument reference',
 N'Instrument directory with exchange and industry',
 N'List every instrument with its exchange and industry; unclassified metadata is shown as a label, never invented.',
 N'SELECT, INNER JOIN, LEFT JOIN, LIKE with ESCAPE, ORDER BY',
 N'SELECT s.StockId,s.Ticker,COALESCE(s.CompanyName,N''(unknown)'') AS CompanyName,
  m.MarketCode AS Exchange,COALESCE(i.IndustryName,N''(unclassified)'') AS IndustryName,s.IsSynthetic
FROM dbo.Stock s
JOIN dbo.Market m ON m.MarketId=s.MarketId
LEFT JOIN dbo.Industry i ON i.IndustryId=s.IndustryId
WHERE (@MatchPattern IS NULL OR @MatchPattern=N''%'' OR s.Ticker LIKE @MatchPattern ESCAPE ''\'')
ORDER BY m.MarketCode,s.Ticker;',
 '[{"key":"match_pattern","label":"Ticker pattern (LIKE)","type":"text","default":"%"}]','Q01 + Q03 (V2 bank)',10),

('W02','Market data',
 N'Latest session per instrument, with volume',
 N'Return the most recent stored observation of each instrument in one dataset.',
 N'INNER JOIN, ROW_NUMBER() window, parameterised dataset',
 N'WITH Ranked AS(
  SELECT p.StockId,p.TradeDate,p.OpenPrice,p.HighPrice,p.LowPrice,p.ClosePrice,p.Volume,
    ROW_NUMBER() OVER(PARTITION BY p.StockId ORDER BY p.TradeDate DESC) AS rn
  FROM dbo.DailyPrice p WHERE p.DatasetId=@DatasetId)
SELECT s.Ticker,COALESCE(s.CompanyName,N''(unknown)'') AS CompanyName,r.TradeDate,
  r.OpenPrice,r.HighPrice,r.LowPrice,r.ClosePrice,r.Volume
FROM Ranked r INNER JOIN dbo.Stock s ON s.StockId=r.StockId
WHERE r.rn=1
ORDER BY s.Ticker;',
 '[{"key":"dataset_id","label":"Dataset","type":"dataset","default":"1"}]','Q02 (V2 bank) - window rewrite',20),

('W03','Market data',
 N'Sessions where the volume exceeds the instrument''s own average',
 N'Find unusual activity: sessions whose volume is greater than a multiple of that instrument''s average volume.',
 N'GROUP BY, HAVING, correlated scalar subquery, parameterised',
 N'SELECT s.Ticker,p.TradeDate,p.Volume,
  CONVERT(decimal(25,2),(SELECT AVG(CONVERT(decimal(25,2),q.Volume)) FROM dbo.DailyPrice q
    WHERE q.DatasetId=p.DatasetId AND q.StockId=p.StockId)) AS AverageVolume
FROM dbo.DailyPrice p
JOIN dbo.Stock s ON s.StockId=p.StockId
WHERE p.DatasetId=@DatasetId
  AND p.Volume>@Factor*(SELECT AVG(CONVERT(decimal(25,2),q.Volume)) FROM dbo.DailyPrice q
                          WHERE q.DatasetId=p.DatasetId AND q.StockId=p.StockId)
  AND (@FromDate IS NULL OR p.TradeDate>=@FromDate)
  AND (@ToDate IS NULL OR p.TradeDate<=@ToDate)
ORDER BY s.Ticker,p.TradeDate;',
 '[{"key":"dataset_id","label":"Dataset","type":"dataset","default":"1"},{"key":"factor","label":"Multiple of own average","type":"number","default":"1.20"},{"key":"from_date","label":"From (optional)","type":"date","default":""},{"key":"to_date","label":"To (optional)","type":"date","default":""}]','Q07 (V2 bank)',30),

('W04','Coverage',
 N'Instruments with prices, forecasts, both or neither',
 N'FULL OUTER JOIN of the price keys and the forecast keys of one dataset: shows exactly where each side is missing.',
 N'FULL OUTER JOIN, table subquery (CTE), CASE',
 N'WITH P AS(SELECT DISTINCT p.DatasetId,p.StockId FROM dbo.DailyPrice p WHERE p.DatasetId=@DatasetId),
F AS(SELECT DISTINCT r.DatasetId,p.StockId FROM dbo.Prediction p JOIN dbo.ModelRun r ON r.RunId=p.RunId WHERE r.DatasetId=@DatasetId)
SELECT COALESCE(P.DatasetId,F.DatasetId) AS DatasetId,COALESCE(P.StockId,F.StockId) AS StockId,
  CASE WHEN P.StockId IS NULL THEN 0 ELSE 1 END AS HasPrice,
  CASE WHEN F.StockId IS NULL THEN 0 ELSE 1 END AS HasForecast
FROM P FULL OUTER JOIN F ON F.DatasetId=P.DatasetId AND F.StockId=P.StockId
ORDER BY DatasetId,StockId;',
 '[{"key":"dataset_id","label":"Dataset","type":"dataset","default":"2"}]','Q04 (V2 bank)',40),

('W05','Coverage',
 N'Instruments with at least N stored sessions (HAVING)',
 N'Filter groups, not rows: only instruments whose row count reaches the requested threshold.',
 N'GROUP BY, HAVING, COUNT, parameterised threshold',
 N'SELECT s.Ticker,COUNT(*) AS ObservedSessions,MIN(p.TradeDate) AS FirstSession,MAX(p.TradeDate) AS LastSession
FROM dbo.DailyPrice p
JOIN dbo.Stock s ON s.StockId=p.StockId
WHERE p.DatasetId=@DatasetId
GROUP BY s.Ticker
HAVING COUNT(*)>=@MinSessions
ORDER BY ObservedSessions DESC,s.Ticker;',
 '[{"key":"dataset_id","label":"Dataset","type":"dataset","default":"1"},{"key":"min_sessions","label":"Minimum sessions","type":"number","default":"30"}]','Q06 (V2 bank)',50),

('W06','Coverage',
 N'Sessions expected by the trading calendar but without an observation',
 N'RIGHT JOIN the calendar grid against stored prices; the rows that survive with a NULL price are genuine gaps.',
 N'RIGHT JOIN, CROSS JOIN grid, IS NULL anti-join, BETWEEN window',
 N'SELECT g.TradeDate,s.Ticker,NULL AS ClosePrice
FROM dbo.DailyPrice p
RIGHT JOIN (SELECT td.TradeDate,s2.StockId
            FROM dbo.TradingDay td
            CROSS JOIN dbo.Stock s2
            WHERE td.DatasetId=@DatasetId
              AND s2.MarketId=(SELECT MarketId FROM dbo.Dataset WHERE DatasetId=@DatasetId)) g
  ON g.StockId=p.StockId AND g.TradeDate=p.TradeDate AND p.DatasetId=@DatasetId
JOIN dbo.Stock s ON s.StockId=g.StockId
WHERE p.StockId IS NULL
  AND (@FromDate IS NULL OR g.TradeDate>=@FromDate)
  AND (@ToDate IS NULL OR g.TradeDate<=@ToDate)
ORDER BY s.Ticker,g.TradeDate;',
 '[{"key":"dataset_id","label":"Dataset","type":"dataset","default":"2"},{"key":"from_date","label":"From (optional)","type":"date","default":""},{"key":"to_date","label":"To (optional)","type":"date","default":""}]','Q16 + Q27 (V2 bank)',60),

('W07','Market data',
 N'Largest single-session moves (TOP N)',
 N'Rank sessions by the absolute move against the previous stored session, using only sessions that have a predecessor.',
 N'CROSS APPLY, TOP (@Limit), parameterised, ORDER BY expression',
 N'SELECT TOP (@Limit) s.Ticker,p.TradeDate,p.ClosePrice,
  CONVERT(decimal(19,6),p.ClosePrice) - CONVERT(decimal(19,6),prev.ClosePrice) AS ChangeAbs,
  CONVERT(decimal(19,6),CASE WHEN prev.ClosePrice>0 THEN (p.ClosePrice-prev.ClosePrice)/prev.ClosePrice*100.0 END) AS ChangePct
FROM dbo.DailyPrice p
JOIN dbo.Stock s ON s.StockId=p.StockId
CROSS APPLY (SELECT TOP(1) q.ClosePrice FROM dbo.DailyPrice q
             WHERE q.DatasetId=p.DatasetId AND q.StockId=p.StockId AND q.TradeDate<p.TradeDate
             ORDER BY q.TradeDate DESC) prev
WHERE p.DatasetId=@DatasetId
  AND (@FromDate IS NULL OR p.TradeDate>=@FromDate)
  AND (@ToDate IS NULL OR p.TradeDate<=@ToDate)
ORDER BY ABS(p.ClosePrice-prev.ClosePrice)/NULLIF(prev.ClosePrice,0) DESC;',
 '[{"key":"dataset_id","label":"Dataset","type":"dataset","default":"1"},{"key":"limit","label":"Number of rows","type":"number","default":"15"},{"key":"from_date","label":"From (optional)","type":"date","default":""},{"key":"to_date","label":"To (optional)","type":"date","default":""}]','new in the workstation library',70),

('W08','Market data',
 N'Top 10 percent of instruments by turnover',
 N'TOP PERCENT: keep the instruments whose traded value makes up the highest share of the selected window.',
 N'TOP (n) PERCENT, GROUP BY, SUM, ORDER BY aggregate',
 N'SELECT TOP (10) PERCENT s.Ticker,
  SUM(CONVERT(decimal(38,0),p.Volume)) AS TotalVolume,
  SUM(CONVERT(decimal(38,6),p.ClosePrice)*CONVERT(decimal(38,0),p.Volume)) AS Turnover,
  COUNT(*) AS Sessions
FROM dbo.DailyPrice p
JOIN dbo.Stock s ON s.StockId=p.StockId
WHERE p.DatasetId=@DatasetId
GROUP BY s.Ticker
ORDER BY SUM(CONVERT(decimal(38,6),p.ClosePrice)*CONVERT(decimal(38,0),p.Volume)) DESC;',
 '[{"key":"dataset_id","label":"Dataset","type":"dataset","default":"1"}]','new in the workstation library',80),

('W09','Research',
 N'Instruments covered by both model runs (INTERSECT)',
 N'Set intersection of the instruments forecast by two runs: the common support used when comparing models.',
 N'INTERSECT, INNER JOIN, parameterised run codes',
 N'SELECT a.Ticker FROM (
  SELECT s.Ticker FROM dbo.Prediction p JOIN dbo.ModelRun r ON r.RunId=p.RunId JOIN dbo.Stock s ON s.StockId=p.StockId
  WHERE r.RunCode=@RunCodeA) a
INTERSECT
SELECT b.Ticker FROM (
  SELECT s.Ticker FROM dbo.Prediction p JOIN dbo.ModelRun r ON r.RunId=p.RunId JOIN dbo.Stock s ON s.StockId=p.StockId
  WHERE r.RunCode=@RunCodeB) b
ORDER BY a.Ticker;',
 '[{"key":"run_code_a","label":"First run code","type":"text","default":"DEMO_MODEL1_H5_ALT"},{"key":"run_code_b","label":"Second run code","type":"text","default":"DEMO_MODEL2_H5_ALT"}]','Q09 (V2 bank)',90),

('W10','Research',
 N'Forecasted instruments missing from a second run (EXCEPT)',
 N'Set difference: instruments present in the first run and absent from the second. EXCEPT removes duplicates too.',
 N'EXCEPT, INNER JOIN, parameterised run codes',
 N'SELECT s.Ticker FROM dbo.Prediction p
JOIN dbo.ModelRun r ON r.RunId=p.RunId
JOIN dbo.Stock s ON s.StockId=p.StockId
WHERE r.RunCode=@RunCodeA
EXCEPT
SELECT s.Ticker FROM dbo.Prediction p
JOIN dbo.ModelRun r ON r.RunId=p.RunId
JOIN dbo.Stock s ON s.StockId=p.StockId
WHERE r.RunCode=@RunCodeB
ORDER BY Ticker;',
 '[{"key":"run_code_a","label":"First run code","type":"text","default":"DEMO_MODEL1_H5_ALT"},{"key":"run_code_b","label":"Second run code","type":"text","default":"DEMO_MODEL2_ALT_TRAIN"}]','new in the workstation library',100),

('W11','Research',
 N'Instrument coverage as a UNION of price and forecast keys',
 N'Compare UNION (deduplicated keys) with UNION ALL (keys as found) to show what the set operator removes.',
 N'UNION, UNION ALL, table subquery (CTE)',
 N'WITH P AS(SELECT DISTINCT p.DatasetId,p.StockId FROM dbo.DailyPrice p WHERE p.DatasetId=@DatasetId),
F AS(SELECT DISTINCT r.DatasetId,p.StockId FROM dbo.Prediction p JOIN dbo.ModelRun r ON r.RunId=p.RunId WHERE r.DatasetId=@DatasetId)
SELECT ''UNION'' AS SetOperator,COUNT(*) AS KeyRows
FROM (SELECT DatasetId,StockId FROM P UNION SELECT DatasetId,StockId FROM F) u
UNION ALL
SELECT ''UNION ALL'',COUNT(*)
FROM (SELECT DatasetId,StockId FROM P UNION ALL SELECT DatasetId,StockId FROM F) ua;',
 '[{"key":"dataset_id","label":"Dataset","type":"dataset","default":"2"}]','Q08 (V2 bank)',110),

('W12','Research',
 N'Sessions of the first calendar month of a dataset (BETWEEN)',
 N'Restrict to a closed date range and aggregate per trading day.',
 N'BETWEEN, GROUP BY, COUNT, SUM',
 N'SELECT t.TradeDate,
  (SELECT COUNT(*) FROM dbo.DailyPrice p WHERE p.DatasetId=t.DatasetId AND p.TradeDate=t.TradeDate) AS InstrumentsWithPrice,
  (SELECT SUM(CONVERT(decimal(38,0),p.Volume)) FROM dbo.DailyPrice p WHERE p.DatasetId=t.DatasetId AND p.TradeDate=t.TradeDate) AS TotalVolume
FROM dbo.TradingDay t
WHERE t.DatasetId=@DatasetId
  AND t.TradeDate BETWEEN COALESCE(@FromDate,(SELECT MIN(TradeDate) FROM dbo.TradingDay WHERE DatasetId=@DatasetId))
                       AND COALESCE(@ToDate,(SELECT MIN(TradeDate) FROM dbo.TradingDay WHERE DatasetId=@DatasetId))
ORDER BY t.TradeDate;',
 '[{"key":"dataset_id","label":"Dataset","type":"dataset","default":"1"},{"key":"from_date","label":"From","type":"date","default":"2025-01-02"},{"key":"to_date","label":"To","type":"date","default":"2025-01-31"}]','Q12 (V2 bank)',120),

('W13','Data quality',
 N'Import ledger reconciled against stored observations',
 N'For every import batch, count the rows it actually owns in DailyPrice and report whether the ledger reconciles.',
 N'LEFT JOIN, correlated COUNT subquery, CASE, ORDER BY identity',
 N'SELECT b.BatchId,b.SourceKind,b.Status,b.RowsReceived,b.RowsAccepted,b.RowsAlreadyPresent,b.RowsRejected,
  (SELECT COUNT(*) FROM dbo.DailyPrice p WHERE p.DatasetId=b.DatasetId AND p.BatchId=b.BatchId) AS RowsInDailyPrice
FROM dbo.ImportBatch b
WHERE b.DatasetId=@DatasetId
ORDER BY b.BatchId DESC;',
 '[{"key":"dataset_id","label":"Dataset","type":"dataset","default":"1"}]','Q26 (V2 bank)',130),

('W14','Research',
 N'Model scorecard from the stored evaluation function',
 N'Every model run of a dataset with stored/evaluated/excluded counts and accuracy, Brier score and log loss at an as-of date.',
 N'table-valued function, CROSS APPLY, NULL propagation',
 N'SELECT r.RunCode,m.ModelCode,p.HorizonSessions,p.StoredRows,p.EvaluatedRows,p.ExcludedRows,
  CONVERT(decimal(9,4),p.Accuracy) AS Accuracy,CONVERT(decimal(19,6),p.BrierScore) AS BrierScore
FROM dbo.fn_ModelPerformance(@AsOf,NULL,NULL) p
JOIN dbo.ModelRun r ON r.RunId=p.RunId
JOIN dbo.ForecastModel m ON m.ModelId=r.ModelId
WHERE p.DatasetId=@DatasetId
ORDER BY r.RunCode;',
 '[{"key":"dataset_id","label":"Dataset","type":"dataset","default":"2"},{"key":"as_of","label":"Evaluate as of","type":"date","default":"2025-02-19"}]','Q15 (V2 bank)',140),

('W15','Data quality',
 N'Import rejections grouped by reason code',
 N'Which validation rules actually fired, and how often. An empty result means no row was rejected.',
 N'GROUP BY, COUNT, LEFT JOIN, ORDER BY aggregate',
 N'SELECT r.ReasonCode,COUNT(*) AS RejectedRows,MIN(r.RowNumber) AS FirstRejectedRow
FROM dbo.ImportReject r
JOIN dbo.ImportBatch b ON b.BatchId=r.BatchId
WHERE b.DatasetId=@DatasetId
GROUP BY r.ReasonCode
ORDER BY COUNT(*) DESC;',
 '[{"key":"dataset_id","label":"Dataset","type":"dataset","default":"1"}]','new in the workstation library',150),

('W16','Market data',
 N'Instrument activity ranking with dense ranks (window functions)',
 N'Rank instruments by number of stored sessions: RANK, DENSE_RANK and ROW_NUMBER side by side.',
 N'RANK, DENSE_RANK, ROW_NUMBER, GROUP BY, CTE',
 N'WITH A AS(
  SELECT s.Ticker,COUNT(*) AS Sessions,SUM(CONVERT(decimal(38,0),p.Volume)) AS TotalVolume
  FROM dbo.DailyPrice p JOIN dbo.Stock s ON s.StockId=p.StockId
  WHERE p.DatasetId=@DatasetId
  GROUP BY s.Ticker)
SELECT A.Ticker,A.Sessions,A.TotalVolume,
  RANK() OVER(ORDER BY A.Sessions DESC) AS RankAll,
  DENSE_RANK() OVER(ORDER BY A.Sessions DESC) AS DenseRank,
  ROW_NUMBER() OVER(ORDER BY A.Sessions DESC,A.Ticker) AS RowNum
FROM A
ORDER BY RankAll,A.Ticker;',
 '[{"key":"dataset_id","label":"Dataset","type":"dataset","default":"1"}]','Q21 (V2 bank)',160);
COMMIT;
GO
BEGIN TRANSACTION;
DELETE FROM app.ProcedureInfo;
INSERT app.ProcedureInfo(ProcedureName,Title,Purpose,ParametersNote,ResultNote,TransactionNote,ErrorNote,SortOrder) VALUES
('dbo.usp_ImportDailyPrices',
 N'Import validated market observations',
 N'Loads a staged file into dbo.DailyPrice. Every business rule lives here: ticker resolution inside the dataset''s market, date and number parsing, OHLC sanity, trading-calendar membership, observation horizon, duplicates inside the file, conflicts with stored rows, and the SHA-256 duplicate guard.',
 N'@DatasetId int, @StageKey uniqueidentifier, @SourceLabel nvarchar(200), @SourceSha256 char(64), @OnReject varchar(5) ABORT|SKIP',
 N'Leaves a durable ledger row in dbo.ImportBatch (accepted / already present / rejected) and writes one dbo.ImportReject row per rejected input row. The procedure itself returns no result set.',
 N'The load runs in its own transaction and commits only when the whole file is acceptable (ABORT) or the rejects were recorded (SKIP). A failed ABORT rolls back every row, then records the attempt as a FAILED batch.',
 N'THROW 51051 invalid parameters, 51014 unknown dataset, 51052 the same SHA-256 was already imported, 51053 ABORT refused the file, 51054 concurrent key conflict.',
 10),
('dbo.usp_InsertDailyPrice',
 N'Insert or correct one observation',
 N'Upserts a single price row through the same guards as the bulk loader, and appends an audit row to dbo.PriceCorrectionLog when an existing row is corrected.',
 N'@DatasetId int, @StockId int, @TradeDate date, @OpenPrice/@HighPrice/@LowPrice/@ClosePrice decimal(19,6), @Volume bigint, @AllowUpdate bit, @Reason nvarchar(400)',
 N'Returns nothing: the observable effect is the stored row plus the ledger/correction-log entry.',
 N'Runs inside the caller''s transaction; the caller decides to commit or roll back. The procedure never opens its own transaction.',
 N'THROW 51001 price outside the dataset market/kind or beyond ObservedThrough; 51044 closed batch; correction without a reason is refused.',
 20),
('dbo.usp_CompareStocks',
 N'Compare 2-3 instruments on exact common dates',
 N'Validates the request and returns a summary per ticker plus the indexed series on the dates all selected instruments actually traded (no interpolation, no forward fill).',
 N'@DatasetId int, @Tickers varchar(100) comma-separated, @FromDate date NULL, @ToDate date NULL',
 N'Two result sets: one summary row per ticker, then (Ticker, TradeDate, ClosePrice, Index100).',
 N'Read-only. Uses a session-scoped temporary table to hold the common-date series and drops it before returning.',
 N'THROW 52001..52007 for missing input, inverted window, unknown dataset, invalid token, duplicates, foreign ticker, no common date.',
 30),
('app.usp_RunLibraryQuery',
 N'Execute a library query by id',
 N'Looks the SQL text up in app.QueryLibrary and runs it as the database owner with typed parameters. The client can only choose a query id and parameter values; it can never send SQL text.',
 N'@QueryId varchar(10), @ParamsJson nvarchar(max) JSON object, @MaxRows int (1..20000)',
 N'Returns the query''s own result set, capped at @MaxRows rows by SET ROWCOUNT.',
 N'Read-only: the library SQL is CHECK-restricted to statements starting with SELECT or WITH; any transaction left open by the statement is rolled back in the CATCH block.',
 N'THROW 53001 invalid parameter payload, 53002 unknown query id.',
 40),
('app.usp_BrowseTable',
 N'Browse an allowlisted table',
 N'Builds a paged, searchable, sortable read of one allowlisted table from the live metadata (schema dbo/app). Column names come from sys.columns, never from the client, and values are passed as parameters.',
 N'@SchemaName sysname, @TableName sysname, @Offset int, @Limit int (1..200), @Search nvarchar(200), @SortColumn sysname, @SortDesc bit',
 N'Returns the matching rows, then one row-count column (TotalRows) for the pager.',
 N'Read-only, no transaction. Runs with EXECUTE AS OWNER so the least-privilege reader can browse without base-table permission.',
 N'THROW 53003 invalid paging, 53004 table not browsable, 53005 search text too long, 53006 unknown sort column.',
 50),
('app.usp_EnsureMarket',
 N'Bootstrap the public market dataset',
 N'Creates the market, the instrument rows, the REAL_MARKET dataset, its trading calendar and sync settings from provider data. Existing rows are reused; nothing is overwritten except the forward movement of ObservedThrough.',
 N'@MarketCode, @MarketName, @CurrencyCode, @DatasetCode, @PriceUnit, @ProvenanceNote, @ObservedThrough date, @TickersJson, @DatesJson, @BackfillStartDate date',
 N'One row: DatasetId, MarketId, Instruments, Sessions, ObservedThrough.',
 N'No explicit transaction: it is called by the synchronization job, which commits the whole run when the import succeeded.',
 N'THROW 53011 invalid payload, 53012 unknown dataset.',
 60);
COMMIT;
GO
BEGIN TRANSACTION;
DELETE FROM app.FunctionInfo;
INSERT app.FunctionInfo(FunctionName,Title,Purpose,ParametersNote,ResultNote,ExampleSql,SortOrder) VALUES
('dbo.fn_CalculateReturn','Calculate a return in percent','Converts a start/end price pair into a percentage return, returning NULL when either price is NULL or zero (a missing observation is never shown as 0%).','@StartPrice decimal(19,6), @EndPrice decimal(19,6)','decimal(38,8): (end/start - 1) * 100, NULL when undefined','SELECT dbo.fn_CalculateReturn(100.0, 110.0) AS ReturnPct;',10),
('dbo.fn_CheckPredictionDirection','Check the direction of a forecast','Compares a predicted return with the realised return and returns 1 when both have the same sign, 0 otherwise, NULL when either side is unknown.','@PredictedReturn decimal(38,8), @ActualReturn decimal(38,8)','bit: 1 = same direction, 0 = opposite, NULL = unknown','SELECT dbo.fn_CheckPredictionDirection(2.5, -1.0) AS SameDirection;',20),
('dbo.fn_IndexMembersAsOf','Point-in-time index membership','Returns the instruments that were members of an index on a given date, so a historical universe is never reconstructed from today''s list.','@IndexId int, @AsOfDate date','table(IndexId, StockId, Ticker, ValidFrom, ValidTo)','SELECT COUNT(*) FROM dbo.fn_IndexMembersAsOf(2, ''2025-01-20'');',30),
('dbo.fn_PredictionEvaluation','Single evaluation definition at an as-of date','Classifies every stored forecast exactly once (eligible, immature, beyond the observed horizon, missing origin or target price) so scores can never double count.','@AsOfDate date','table(RunId, StockId, OriginDate, ... EvalStatus, labels, scores)','SELECT EvalStatus, COUNT(*) FROM dbo.fn_PredictionEvaluation(''2025-02-19'') GROUP BY EvalStatus;',40),
('dbo.fn_ModelPerformance','Model scorecard','Aggregates the evaluation function per run: stored, evaluated and excluded rows, accuracy, Brier score and natural log loss.','@AsOfDate date, @FromDate date NULL, @ToDate date NULL','table(RunId, DatasetId, HorizonSessions, StoredRows, EvaluatedRows, ExcludedRows, Accuracy, BrierScore, NaturalLogLoss, ...)','SELECT RunCode, Accuracy FROM dbo.fn_ModelPerformance(''2025-02-19'', NULL, NULL) p JOIN dbo.ModelRun r ON r.RunId=p.RunId;',50),
('app.fn_MarketInstruments','Market screener for one dataset','One row per instrument with the latest session, previous close, change in points and percent, coverage and the provenance of the latest row.','@DatasetId int','table with 20 columns','SELECT Ticker, LastClose, ChangePct FROM app.fn_MarketInstruments(1);',60),
('app.fn_PriceHistory','Price history for one instrument','OHLCV history of one instrument with the previous close, the absolute/percent change and the import batch behind every row.','@DatasetId int, @Ticker varchar(20)','table: TradeDate, Open/High/Low/Close, Volume, PrevClose, ChangeAbs, ChangePct, BatchId, SourceLabel','SELECT TOP(5) * FROM app.fn_PriceHistory(1, ''DEMO01'');',70),
('app.fn_MarketBreadth','Daily market breadth','Advancers, decliners, unchanged instruments, total volume and average close per trading day.','@DatasetId int','table: TradeDate, InstrumentsTraded, Advancers, Decliners, Unchanged, TotalVolume, AverageClose','SELECT TOP(5) * FROM app.fn_MarketBreadth(1) ORDER BY TradeDate DESC;',80);
COMMIT;
GO
BEGIN TRANSACTION;
DELETE FROM app.ViewInfo;
INSERT app.ViewInfo(ViewName,Title,Purpose,SupportsDatasetFilter,SortOrder) VALUES
('app.vw_Dashboard','Workstation dashboard summary','One row of COUNT/MAX aggregates over the base tables: instruments, datasets, observations, trading days, model runs, predictions, import ledger and freshness.',0,10),
('api.vw_Overview','V2 API overview','The V2 headline counts (datasets, instruments, observations, sessions, runs, predictions, imports).',0,20),
('api.vw_Dataset','Dataset catalogue','Every dataset with its data kind, rights status, observation horizon, coverage counters and import count.',0,30),
('api.vw_DatasetCoverage','Coverage per instrument','Expected vs observed sessions and the coverage ratio per (dataset, instrument).',1,40),
('api.vw_ImportBatch','Import ledger','Every import batch with its SHA-256, status, accepted / present / rejected counters and ledger-vs-data reconciliation.',1,50),
('api.vw_ModelRun','Model run catalogue','Every stored run with model, dataset, horizon, evaluation class and stored prediction count.',1,60),
('api.vw_DailyPrice','Stored market observations','Quantity and OHLC prices per (dataset, instrument, trade date) with the import batch that produced them.',1,70),
('app.vw_SyncRun','Synchronization history','Every synchronization attempt with mode, status, ticker and row counters, duration and error message.',0,80),
('app.vw_SyncStatus','Synchronization status','Live status of every real-market dataset: last stored session, observations, enabled tickers, automatic-interval settings and last successful run.',0,90);
COMMIT;
GO
-- Provider watchlist (VN30 as published by the provider on 2026-12-19; a watchlist, not a membership claim).
DELETE FROM app.ProviderInstrument;
INSERT app.ProviderInstrument(Ticker,InstrumentName,IsEnabled) VALUES
('VRE',N'Vincom Retail Joint Stock Company',1),('SHB',N'Sai Gon - Ha Noi Commercial Joint Stock Bank',1),
('MBB',N'Military Commercial Joint Stock Bank',1),('GAS',N'PetroVietNam Gas Joint Stock Corporation',1),
('VIC',N'VINGROUP Joint Stock Company',1),('SAB',N'Saigon Beer - Alcohol - Beverage Corporation',1),
('SSI',N'SSI Securities Corporation',1),('VIB',N'Vietnam International Commercial Joint Stock Bank',1),
('MWG',N'MOBILE WORLD INVESTMENT CORPORATION',1),('BID',N'Joint Stock Commercial Bank for Investment and Development of Vietnam',1),
('BSR',N'Petrovietnam Refining and Petrochemical Corporation',1),('VCB',N'Joint Stock Commercial Bank For Foreign Trade of Viet Nam',1),
('MCH',N'Masan Consumer Corporation',1),('SSB',N'Southeast Asia Commercial Joint Stock Bank',1),
('VNM',N'Viet Nam Dairy Products Joint Stock Company',1),('HDB',N'Ho Chi Minh City Development Joint Stock Bank',1),
('HPG',N'Hoa Phat Group Joint Stock Company',1),('MSN',N'Masan Group Corporation',1),
('TCX',N'Techcom Securities Joint Stock Company',1),('FPT',N'FPT Corporation',1),
('TCB',N'Vietnam Technological and Commercial Joint Stock Bank',1),('ACB',N'Asia Commercial Joint Stock Bank',1),
('VHM',N'Vinhomes Joint Stock Company',1),('GVR',N'Viet Nam Rubber Group - Joint Stock Company',1),
('STB',N'Saigon Treasure Commercial Joint Stock Bank',1),('VPB',N'Vietnam Prosperity Joint Stock Commercial Bank',1),
('VJC',N'VIETJET Aviation Joint Stock Company',1),('VPL',N'Vinpearl Joint Stock Company',1),
('CTG',N'Viet Nam Joint Stock Commercial Bank for Industry and Trade',1),('LPB',N'Fortune Vietnam Joint Stock Commercial Bank',1);
GO
SELECT (SELECT COUNT(*) FROM app.QueryLibrary) AS LibraryQueries,(SELECT COUNT(*) FROM app.ProcedureInfo) AS Procedures,
       (SELECT COUNT(*) FROM app.FunctionInfo) AS Functions,(SELECT COUNT(*) FROM app.ViewInfo) AS Views,
       (SELECT COUNT(*) FROM app.ProviderInstrument) AS WatchedTickers;
GO
PRINT N'MarketLab workstation seed installed.';
GO
