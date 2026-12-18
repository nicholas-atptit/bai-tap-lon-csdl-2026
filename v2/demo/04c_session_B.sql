-- DEMO 4c - SESSION B (second query window). Run right after A's STEP 1. This batch WAITS (blocked by A's uncommitted insert of the SAME key
-- with a DIFFERENT close price). While it hangs, in a third window run:
--    SELECT session_id, blocking_session_id, wait_type, wait_time FROM sys.dm_exec_requests WHERE blocking_session_id<>0;
-- Then run A's STEP 2 (COMMIT). B finishes with error 51012 and A's value (30.5) is what is stored: no lost update.
SET NOCOUNT ON;
USE [MarketLabV2_Demo];
GO
SET LOCK_TIMEOUT 60000;
BEGIN TRY
  EXEC dbo.usp_InsertDailyPrice 3,3,'20250107',31,32,30,31.5,900;      -- same key as A, different values, no @AllowUpdate
  PRINT 'UNEXPECTED: accepted';
END TRY
BEGIN CATCH
  PRINT 'B finished after waiting: error '+CONVERT(varchar(10),ERROR_NUMBER())+': '+ERROR_MESSAGE();
END CATCH;
SELECT ClosePrice AS StoredClose FROM dbo.DailyPrice WHERE DatasetId=3 AND StockId=3 AND TradeDate='20250107';
GO
