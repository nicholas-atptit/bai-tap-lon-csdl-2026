-- DEMO 5 - SECURITY: three roles, tested by impersonation (2 minutes). Uses users WITHOUT LOGIN, created and dropped here; no login, no password.
SET NOCOUNT ON;
USE [MarketLabV2_Demo];
GO
IF USER_ID(N'demo_operator') IS NOT NULL BEGIN ALTER ROLE ml_data_operator DROP MEMBER demo_operator; DROP USER demo_operator; END;
IF USER_ID(N'demo_analyst') IS NOT NULL BEGIN ALTER ROLE ml_research_analyst DROP MEMBER demo_analyst; DROP USER demo_analyst; END;
IF USER_ID(N'demo_examiner') IS NOT NULL BEGIN ALTER ROLE ml_examiner_readonly DROP MEMBER demo_examiner; DROP USER demo_examiner; END;
CREATE USER demo_operator WITHOUT LOGIN; ALTER ROLE ml_data_operator ADD MEMBER demo_operator;
CREATE USER demo_analyst  WITHOUT LOGIN; ALTER ROLE ml_research_analyst ADD MEMBER demo_analyst;
CREATE USER demo_examiner WITHOUT LOGIN; ALTER ROLE ml_examiner_readonly ADD MEMBER demo_examiner;
GO
PRINT '--- OPERATOR: may load through procedures, may not touch tables directly';
EXECUTE AS USER='demo_operator';
BEGIN TRY SELECT TOP 1 * FROM dbo.DailyPrice; PRINT 'UNEXPECTED: read a base table'; END TRY BEGIN CATCH PRINT '    SELECT base table  -> error '+CONVERT(varchar(10),ERROR_NUMBER()); END CATCH;
BEGIN TRY DELETE dbo.DailyPrice WHERE 1=0; PRINT 'UNEXPECTED: DELETE allowed'; END TRY BEGIN CATCH PRINT '    DELETE base table  -> error '+CONVERT(varchar(10),ERROR_NUMBER()); END CATCH;
BEGIN TRY BEGIN TRAN; EXEC dbo.usp_InsertDailyPrice 3,4,'20250108',40,41,39,40.5,100; PRINT '    usp_InsertDailyPrice -> OK (ownership chaining; ledger will record this principal)'; ROLLBACK; END TRY
BEGIN CATCH IF XACT_STATE()<>0 ROLLBACK; PRINT '    usp_InsertDailyPrice -> error '+CONVERT(varchar(10),ERROR_NUMBER()); END CATCH;
BEGIN TRY ALTER TABLE dbo.Prediction DISABLE TRIGGER ALL; PRINT 'UNEXPECTED: trigger disabled'; END TRY BEGIN CATCH PRINT '    DISABLE TRIGGER    -> error '+CONVERT(varchar(10),ERROR_NUMBER()); END CATCH;
REVERT;
GO
PRINT '--- ANALYST: reads approved views and functions, runs read-only procedures, cannot write';
EXECUTE AS USER='demo_analyst';
BEGIN TRY SELECT COUNT(*) AS ModelPerformanceRows FROM dbo.vw_ModelPerformance; END TRY BEGIN CATCH PRINT '    vw_ModelPerformance -> error '+CONVERT(varchar(10),ERROR_NUMBER()); END CATCH;
BEGIN TRY SELECT TOP 1 * FROM dbo.Prediction; PRINT 'UNEXPECTED: read a base table'; END TRY BEGIN CATCH PRINT '    SELECT base table  -> error '+CONVERT(varchar(10),ERROR_NUMBER()); END CATCH;
BEGIN TRY EXEC dbo.usp_AddPrediction 1,1,'20250102','20250109',0.5; PRINT 'UNEXPECTED: write procedure allowed'; END TRY BEGIN CATCH PRINT '    usp_AddPrediction  -> error '+CONVERT(varchar(10),ERROR_NUMBER()); END CATCH;
REVERT;
GO
PRINT '--- EXAMINER: reads everything, writes nothing';
EXECUTE AS USER='demo_examiner';
BEGIN TRY SELECT COUNT(*) AS PredictionRowsVisible FROM dbo.Prediction; END TRY BEGIN CATCH PRINT '    SELECT Prediction -> error '+CONVERT(varchar(10),ERROR_NUMBER()); END CATCH;
BEGIN TRY UPDATE dbo.Prediction SET ProbabilityPositive=0.5 WHERE 1=0; PRINT 'UNEXPECTED: UPDATE allowed'; END TRY BEGIN CATCH PRINT '    UPDATE Prediction -> error '+CONVERT(varchar(10),ERROR_NUMBER()); END CATCH;
BEGIN TRY EXEC dbo.usp_InsertDailyPrice 3,4,'20250108',40,41,39,40.5,100; PRINT 'UNEXPECTED: write procedure allowed'; END TRY BEGIN CATCH PRINT '    usp_InsertDailyPrice -> error '+CONVERT(varchar(10),ERROR_NUMBER()); END CATCH;
REVERT;
GO
SELECT SUSER_SNAME() AS BackToOwner, USER_NAME() AS DbUser;      -- dbo: no EXECUTE AS context leaked
GO
-- CLEANUP
ALTER ROLE ml_data_operator DROP MEMBER demo_operator; DROP USER demo_operator;
ALTER ROLE ml_research_analyst DROP MEMBER demo_analyst; DROP USER demo_analyst;
ALTER ROLE ml_examiner_readonly DROP MEMBER demo_examiner; DROP USER demo_examiner;
GO
