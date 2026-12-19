/* MarketLab - views, stored procedures and functions. Read only. */
USE [MarketLab_t_bootstrap_261220064108];
GO
SET NOCOUNT ON;
GO
PRINT 'Views';
SELECT TOP (5) * FROM dbo.vw_InstrumentProfile ORDER BY Ticker;
SELECT TOP (5) * FROM dbo.vw_LatestPrice ORDER BY Ticker;
SELECT TOP (5) * FROM dbo.vw_InstrumentCoverage ORDER BY Ticker;
SELECT TOP (5) * FROM dbo.vw_IndexConstituents ORDER BY IndexCode, AsOfDate, Ticker;
SELECT * FROM dbo.vw_IndustryPerformance ORDER BY Sector;
SELECT TOP (5) * FROM dbo.vw_ImportLedger ORDER BY BatchId DESC;
SELECT TOP (5) * FROM dbo.vw_SyncJobSummary ORDER BY JobId DESC;
SELECT * FROM dbo.vw_DataQuality;
SELECT * FROM dbo.vw_DatasetSummary;
GO
PRINT 'Stored procedures';
EXEC dbo.usp_GetInstrumentSummary @DatasetId = 1, @Ticker = 'FPT';
EXEC dbo.usp_CompareInstruments @DatasetId = 1, @Tickers = 'FPT,VNM,HPG', @FromDate = '20261201', @ToDate = '20261218';
BEGIN TRY EXEC dbo.usp_GetInstrumentSummary @DatasetId = 1, @Ticker = 'NOPE'; END TRY
BEGIN CATCH SELECT ERROR_NUMBER() AS ExpectedError, ERROR_MESSAGE() AS Message; END CATCH;
GO
PRINT 'Functions';
SELECT dbo.fn_ReturnPct(100, 107) AS ReturnPct;
DECLARE @Id int = (SELECT InstrumentId FROM dbo.Instrument WHERE Ticker = 'FPT');
SELECT TOP (10) * FROM dbo.fn_PriceHistory(1, @Id, '20261101', '20261218') ORDER BY TradeDate DESC;
SELECT * FROM dbo.fn_PeriodStatistics(1, '20260101', '20261218', @Id);
SELECT * FROM dbo.fn_IndexMembers('VN30', '20261219') ORDER BY Ticker;
GO
