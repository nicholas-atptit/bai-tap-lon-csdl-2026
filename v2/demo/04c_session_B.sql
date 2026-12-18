-- DEMO 5b - SESSION B (second query window). Run right after A's STEP 1. This batch WAITS: A's uncommitted work holds the sandbox's open manual batch and the price key.
-- While it hangs, in a THIRD window you may run:
--    SELECT session_id, blocking_session_id, wait_type, wait_time FROM sys.dm_exec_requests WHERE blocking_session_id<>0;
-- Then run A's STEP 2 (ROLLBACK). B wakes up, finishes its own insert, shows it, and rolls back too. Nothing is left behind.
SET NOCOUNT ON;
USE [MarketLabV2_Demo];
GO
SET LOCK_TIMEOUT 60000;
BEGIN TRAN;
BEGIN TRY
  EXEC dbo.usp_InsertDailyPrice 3,3,'20250107',31,32,30,31.5,900;      -- same key as A; this call is blocked until A ends
  PRINT 'B waited for A, then wrote its own row';
  SELECT ClosePrice AS BsOwnClose FROM dbo.DailyPrice WHERE DatasetId=3 AND StockId=3 AND TradeDate='20250107';
END TRY
BEGIN CATCH
  PRINT 'B finished with error '+CONVERT(varchar(10),ERROR_NUMBER())+': '+ERROR_MESSAGE();
END CATCH;
IF @@TRANCOUNT>0 ROLLBACK;
SELECT (SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3) AS SandboxPrices, (SELECT COUNT(*) FROM dbo.ImportBatch WHERE DatasetId=3) AS SandboxBatches;   -- the SAME numbers as before the demo (0 and 0 on a fresh database; larger only if the import demo 03 ran earlier)
GO
