-- DEMO 4a - TRANSACTIONS IN ONE WINDOW (2 minutes): savepoint inside the caller's transaction, and the "doomed" transaction. Changes nothing (ROLLBACK).
-- Two-window concurrency demo: 04b_session_A.sql + 04c_session_B.sql.
SET NOCOUNT ON;
USE [MarketLabV2_Demo];
GO
PRINT '--- A. Caller transaction: work 1 succeeds; a conflicting repeat fails INSIDE the procedure; the savepoint undoes only that call, work 1 survives';
BEGIN TRAN;
  EXEC dbo.usp_InsertDailyPrice 3,2,'20250106',20,21,19,20.5,700;                        -- work 1 (new price in the sandbox)
  BEGIN TRY EXEC dbo.usp_InsertDailyPrice 3,2,'20250106',99,100,98,99,1; END TRY         -- same key, DIFFERENT values, no @AllowUpdate -> 51012
  BEGIN CATCH PRINT '    error '+CONVERT(varchar(10),ERROR_NUMBER())+'; XACT_STATE='+CONVERT(varchar(3),XACT_STATE())+'  (1 = transaction still usable)'; END CATCH;
  SELECT COUNT(*) AS Work1StillThere, MAX(ClosePrice) AS Close_ FROM dbo.DailyPrice WHERE DatasetId=3 AND StockId=2 AND TradeDate='20250106';   -- 1 row, 20.500000
  SELECT @@TRANCOUNT AS OpenTransactions;                                                -- 1
ROLLBACK;
SELECT COUNT(*) AS AfterRollback FROM dbo.DailyPrice WHERE DatasetId=3 AND StockId=2 AND TradeDate='20250106';                                  -- 0
GO
PRINT '--- B. The same kind of rule enforced by a TRIGGER (raw INSERT): the transaction is DOOMED (XACT_STATE = -1) - the only legal move is ROLLBACK';
BEGIN TRAN;
  BEGIN TRY INSERT dbo.Prediction(RunId,StockId,OriginDate,ProbabilityPositive) VALUES(3,8,'20250102',0.6); END TRY   -- non-member stock -> trigger 51041
  BEGIN CATCH PRINT '    error '+CONVERT(varchar(10),ERROR_NUMBER())+'; XACT_STATE='+CONVERT(varchar(3),XACT_STATE())+'  (-1 = doomed)'; END CATCH;
  IF XACT_STATE()=-1 BEGIN PRINT '    -> ROLLBACK (the only option)'; ROLLBACK; END;
SELECT @@TRANCOUNT AS OpenTransactions;                                                  -- 0
GO
PRINT '--- C. That is why the PROCEDURE checks the same rule BEFORE writing: through usp_AddPrediction the identical mistake is recoverable (state 1)';
BEGIN TRAN;
  BEGIN TRY EXEC dbo.usp_AddPrediction 3,8,'20250102','20250109',0.6; END TRY
  BEGIN CATCH PRINT '    error '+CONVERT(varchar(10),ERROR_NUMBER())+'; XACT_STATE='+CONVERT(varchar(3),XACT_STATE())+'  (1 = recoverable)'; END CATCH;
ROLLBACK;
GO
PRINT '--- D. Durability of the audit trail: the import ledger keeps a FAILED row even though the load rolled back (see demo 3)';
SELECT COUNT(*) AS FailedBatchesInLedger FROM dbo.ImportBatch WHERE Status='FAILED';
GO
