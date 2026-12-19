/* MarketLab - constraints and transactions. Every attempt either fails or is rolled back: the script leaves the
   database exactly as it found it. */
USE [MarketLab_t_bootstrap_261220064108];
GO
SET NOCOUNT ON; SET ANSI_NULLS ON; SET QUOTED_IDENTIFIER ON;
GO
DECLARE @before bigint = (SELECT COUNT_BIG(*) FROM dbo.DailyPrice);
DECLARE @results TABLE(Test varchar(60), Outcome varchar(20), ErrorNumber int, Message nvarchar(400));
DECLARE @test varchar(60), @sql nvarchar(max);
DECLARE tests CURSOR LOCAL FAST_FORWARD FOR SELECT t, s FROM (VALUES
 ('PRIMARY KEY: duplicate price row',       N'INSERT dbo.DailyPrice SELECT TOP (1) * FROM dbo.DailyPrice'),
 ('FOREIGN KEY: unknown industry',          N'UPDATE TOP (1) dbo.Instrument SET IndustryId = -1'),
 ('UNIQUE: same ticker on one exchange',    N'INSERT dbo.Instrument(ExchangeId, Ticker, CompanyNameVi) SELECT TOP (1) ExchangeId, Ticker, N''x'' FROM dbo.Instrument'),
 ('NOT NULL: company name',                 N'UPDATE TOP (1) dbo.Instrument SET CompanyNameVi = NULL'),
 ('CHECK: high below low',                  N'UPDATE TOP (1) dbo.DailyPrice SET HighPrice = LowPrice - 1'),
 ('CHECK: negative volume',                 N'UPDATE TOP (1) dbo.DailyPrice SET Volume = -1'),
 ('CHECK: ticker format',                   N'UPDATE TOP (1) dbo.Instrument SET Ticker = ''a-b'''),
 ('CHECK: weekend trading session',         N'INSERT dbo.TradingSession(ExchangeId, TradeDate, SourceId) VALUES (1, ''20261219'', 1)'),
 ('TRIGGER: price outside the calendar',    N'UPDATE TOP (1) dbo.DailyPrice SET TradeDate = ''20250101''')) v(t, s);
OPEN tests; FETCH NEXT FROM tests INTO @test, @sql;
WHILE @@FETCH_STATUS = 0
BEGIN
  BEGIN TRY
    BEGIN TRANSACTION; EXEC sys.sp_executesql @sql; ROLLBACK;
    INSERT @results VALUES (@test, 'NOT BLOCKED', NULL, NULL);
  END TRY
  BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK;
    INSERT @results VALUES (@test, 'BLOCKED', ERROR_NUMBER(), ERROR_MESSAGE());
  END CATCH;
  FETCH NEXT FROM tests INTO @test, @sql;
END;
CLOSE tests; DEALLOCATE tests;

BEGIN TRANSACTION;
  INSERT dbo.Exchange(ExchangeCode, ExchangeName, DailyPriceLimitPct) VALUES ('TEST', N'Default test', 5);
  SELECT ExchangeCode, CurrencyCode AS CurrencyFilledByDefault FROM dbo.Exchange WHERE ExchangeCode = 'TEST';
ROLLBACK;

SELECT * FROM @results;
SELECT @before AS PricesBefore, COUNT_BIG(*) AS PricesAfter FROM dbo.DailyPrice;
GO
PRINT 'Transaction demonstration: COMMIT, ROLLBACK and an error inside a transaction';
EXEC app.usp_RunTransactionDemo @Scenario = 'ROLLBACK';
EXEC app.usp_RunTransactionDemo @Scenario = 'ERROR';
/* EXEC app.usp_RunTransactionDemo @Scenario = 'COMMIT';   -- adds two rows to app.TransactionDemo, on purpose */
GO
