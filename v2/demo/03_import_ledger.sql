-- DEMO 3 - IMPORT WITH A LEDGER (3 minutes). Works only on the synthetic SANDBOX dataset (id 3).
-- Re-runnable: every run uses fresh checksums, so the ledger just grows. On the FIRST run after a fresh deployment the SKIP import accepts 2 rows;
-- on later runs those two rows are already stored and are reported as "already present" - itself a demonstration of idempotence.
SET NOCOUNT ON;
USE [MarketLabV2_Demo];
GO
DECLARE @k uniqueidentifier=NEWID(), @sha char(64)=LOWER(CONVERT(char(64),HASHBYTES('SHA2_256',CONVERT(varchar(50),NEWID())),2));
PRINT '--- A. A file with 2 good rows and 4 bad rows, mode ABORT (all or nothing): expect 51053, nothing stored, failure RECORDED in the ledger';
INSERT stg.DailyPriceImport(StageKey,RowNumber,Ticker,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume) VALUES
 (@k,1,'DEMO01','2025-01-02','10','11','9','10.5','1000'),
 (@k,2,'DEMO02','2025-01-02','20','21','19','20.5','2000'),
 (@k,3,'DEMO03','2025-01-02','abc','11','9','10','100'),          -- not a number
 (@k,4,'ZZZ999','2025-01-02','10','11','9','10','100'),           -- unknown ticker
 (@k,5,'DEMO04','2025-01-04','10','11','9','10','100'),           -- Saturday
 (@k,6,'DEMO05','2025-01-02','10','9','11','10','100');           -- High < Low
BEGIN TRY EXEC dbo.usp_ImportDailyPrices 3,@k,N'demo_file_with_errors.csv',@sha,'ABORT'; PRINT 'UNEXPECTED: accepted'; END TRY
BEGIN CATCH PRINT '    error '+CONVERT(varchar(10),ERROR_NUMBER())+': '+ERROR_MESSAGE(); END CATCH;
SELECT TOP 1 BatchId,Status,RowsReceived,RowsAccepted,RowsRejected,LEFT(FailureReason,70) AS FailureReason FROM dbo.ImportBatch WHERE DatasetId=3 ORDER BY BatchId DESC;
SELECT r.RowNumber,r.ReasonCode FROM dbo.ImportReject r WHERE r.BatchId=(SELECT MAX(BatchId) FROM dbo.ImportBatch WHERE DatasetId=3) ORDER BY r.RowNumber;
SELECT COUNT(*) AS SandboxPricesStored FROM dbo.DailyPrice WHERE DatasetId=3;   -- the ABORT attempt wrote no price (0 on the first run)
GO
DECLARE @k uniqueidentifier=NEWID(), @sha char(64)=LOWER(CONVERT(char(64),HASHBYTES('SHA2_256',CONVERT(varchar(50),NEWID())),2));
PRINT '--- B. The same kind of file in mode SKIP: good rows are stored, bad rows are listed with the reason';
INSERT stg.DailyPriceImport(StageKey,RowNumber,Ticker,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume) VALUES
 (@k,1,'DEMO01','2025-01-02','10','11','9','10.5','1000'),
 (@k,2,'DEMO02','2025-01-02','20','21','19','20.5','2000'),
 (@k,3,'DEMO03','2025-01-02','abc','11','9','10','100'),
 (@k,4,'ZZZ999','2025-01-02','10','11','9','10','100'),
 (@k,5,'DEMO04','2025-01-04','10','11','9','10','100'),
 (@k,6,'DEMO05','2025-01-02','10','9','11','10','100');
EXEC dbo.usp_ImportDailyPrices 3,@k,N'demo_file_skip_mode.csv',@sha,'SKIP';
SELECT TOP 1 BatchId,Status,RowsReceived,RowsAccepted,RowsAlreadyPresent,RowsRejected FROM dbo.ImportBatch WHERE DatasetId=3 AND Status='CLOSED' ORDER BY BatchId DESC;
SELECT r.RowNumber,r.ReasonCode FROM dbo.ImportReject r WHERE r.BatchId=(SELECT MAX(BatchId) FROM dbo.ImportBatch WHERE DatasetId=3 AND Status='CLOSED') ORDER BY r.RowNumber;
GO
DECLARE @k uniqueidentifier=NEWID(), @sha char(64)=LOWER(CONVERT(char(64),HASHBYTES('SHA2_256',CONVERT(varchar(50),NEWID())),2));
PRINT '--- C. The SAME checksum again: the file was already imported, refused with 51052 (failure recorded)';
INSERT stg.DailyPriceImport(StageKey,RowNumber,Ticker,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume) VALUES (@k,1,'DEMO06','2025-01-03','30','31','29','30.5','500');
EXEC dbo.usp_ImportDailyPrices 3,@k,N'demo_unique_file.csv',@sha,'ABORT';
SET @k=NEWID();
INSERT stg.DailyPriceImport(StageKey,RowNumber,Ticker,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume) VALUES (@k,1,'DEMO06','2025-01-03','30','31','29','30.5','500');
BEGIN TRY EXEC dbo.usp_ImportDailyPrices 3,@k,N'demo_unique_file_again.csv',@sha,'ABORT'; PRINT 'UNEXPECTED: accepted'; END TRY
BEGIN CATCH PRINT '    error '+CONVERT(varchar(10),ERROR_NUMBER())+': '+ERROR_MESSAGE(); END CATCH;
DELETE stg.DailyPriceImport WHERE StageKey=@k;
GO
PRINT '--- D. Ledger reconciliation: every batch of the sandbox, and whether its counters match the stored rows';
SELECT BatchId,SourceLabel,Status,RowsReceived,RowsAccepted,RowsAlreadyPresent,RowsRejected,LedgerMatchesData FROM dbo.vw_ImportBatchSummary WHERE DatasetId=3 ORDER BY BatchId;
PRINT '--- E. Provenance of one stored price: which batch, which source, who';
SELECT TOP 2 p.StockId,p.TradeDate,p.ClosePrice,p.BatchId,b.SourceKind,b.SourceLabel,b.ImportedBy FROM dbo.DailyPrice p JOIN dbo.ImportBatch b ON b.DatasetId=p.DatasetId AND b.BatchId=p.BatchId WHERE p.DatasetId=3 ORDER BY p.StockId;
GO
