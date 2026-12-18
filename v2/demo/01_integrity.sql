-- DEMO 1 - INTEGRITY: the database refuses bad data, each rule with its own error code (2 minutes).
-- Every attempt runs inside BEGIN TRAN ... ROLLBACK, so the demo changes nothing and can be repeated.
SET NOCOUNT ON;
USE [MarketLabV2_Demo];
GO
PRINT '--- 1. OHLC inconsistent (High < Low) through the procedure: expect 51010';
BEGIN TRY BEGIN TRAN; EXEC dbo.usp_InsertDailyPrice 3,1,'20250102',10,9,11,10,100; COMMIT; PRINT 'UNEXPECTED: accepted'; END TRY
BEGIN CATCH IF XACT_STATE()<>0 ROLLBACK; PRINT '    error '+CONVERT(varchar(10),ERROR_NUMBER())+': '+ERROR_MESSAGE(); END CATCH;
GO
PRINT '--- 2. Date outside the dataset trading calendar (Saturday 2025-01-04): expect 51011';
BEGIN TRY BEGIN TRAN; EXEC dbo.usp_InsertDailyPrice 3,1,'20250104',10,11,9,10,100; COMMIT; PRINT 'UNEXPECTED: accepted'; END TRY
BEGIN CATCH IF XACT_STATE()<>0 ROLLBACK; PRINT '    error '+CONVERT(varchar(10),ERROR_NUMBER())+': '+ERROR_MESSAGE(); END CATCH;
GO
PRINT '--- 3. Forecast for a stock that was NOT a member of the dataset universe on the origin date (DEMO08 joins only on 2025-02-03): expect 51041';
BEGIN TRY BEGIN TRAN; EXEC dbo.usp_AddPrediction 3,8,'20250102','20250109',0.6; COMMIT; PRINT 'UNEXPECTED: accepted'; END TRY
BEGIN CATCH IF XACT_STATE()<>0 ROLLBACK; PRINT '    error '+CONVERT(varchar(10),ERROR_NUMBER())+': '+ERROR_MESSAGE(); END CATCH;
GO
PRINT '--- 4. A stored forecast cannot be rewritten (append-only): expect 51040';
BEGIN TRY BEGIN TRAN; UPDATE dbo.Prediction SET ProbabilityPositive=0.99 WHERE RunId=1 AND StockId=1 AND OriginDate='20250102'; COMMIT; PRINT 'UNEXPECTED: accepted'; END TRY
BEGIN CATCH IF XACT_STATE()<>0 ROLLBACK; PRINT '    error '+CONVERT(varchar(10),ERROR_NUMBER())+': '+ERROR_MESSAGE(); END CATCH;
GO
PRINT '--- 5. Overlapping membership interval for the same stock and index: expect 51004';
BEGIN TRY BEGIN TRAN; INSERT dbo.IndexMembership(IndexId,StockId,ValidFrom,ValidTo,EvidenceNote) VALUES(2,1,'20250201','20250301',N'demo overlap'); COMMIT; PRINT 'UNEXPECTED: accepted'; END TRY
BEGIN CATCH IF XACT_STATE()<>0 ROLLBACK; PRINT '    error '+CONVERT(varchar(10),ERROR_NUMBER())+': '+ERROR_MESSAGE(); END CATCH;
GO
PRINT '--- 6. Removing a membership that stored forecasts depend on: expect 51043';
BEGIN TRY BEGIN TRAN; DELETE dbo.IndexMembership WHERE IndexId=2 AND StockId=7; COMMIT; PRINT 'UNEXPECTED: accepted'; END TRY
BEGIN CATCH IF XACT_STATE()<>0 ROLLBACK; PRINT '    error '+CONVERT(varchar(10),ERROR_NUMBER())+': '+ERROR_MESSAGE(); END CATCH;
GO
PRINT '--- 7. Duplicate primary key, plain engine constraint: expect 2627';
BEGIN TRY BEGIN TRAN; INSERT dbo.TradingDay(DatasetId,TradeDate) VALUES(1,'20250102'); COMMIT; PRINT 'UNEXPECTED: accepted'; END TRY
BEGIN CATCH IF XACT_STATE()<>0 ROLLBACK; PRINT '    error '+CONVERT(varchar(10),ERROR_NUMBER())+': '+ERROR_MESSAGE(); END CATCH;
GO
PRINT '--- 8. Real research data cannot be labelled as our own synthetic data (CHECK): expect 547';
BEGIN TRY BEGIN TRAN; INSERT dbo.Dataset(DatasetId,DatasetCode,MarketId,DataKind,PriceBasis,PriceUnit,ObservedThrough,ManifestPath,ProvenanceNote,AdjustmentBasis,RightsStatus,UniverseIndexId)
 VALUES(990,'BAD_LABEL',1,'REAL_PRIVATE','SOURCE_CLOSE',N'x','20250219',N'x',N'x','UNKNOWN','SYNTHETIC_OWN',NULL); COMMIT; PRINT 'UNEXPECTED: accepted'; END TRY
BEGIN CATCH IF XACT_STATE()<>0 ROLLBACK; PRINT '    error '+CONVERT(varchar(10),ERROR_NUMBER())+': '+LEFT(ERROR_MESSAGE(),120); END CATCH;
GO
SELECT COUNT(*) AS PredictionsStillStored, (SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3) AS SandboxPrices FROM dbo.Prediction;   -- 482 and 0: nothing changed
GO
