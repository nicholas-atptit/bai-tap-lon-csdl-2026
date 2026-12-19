-- DEMO 0 - PREFLIGHT (run first, 20 seconds). Confirms the demo database is the expected V2 build before the defense starts.
-- Database name: MarketLabV2_Demo (created by v2/sql/all_in_one.sql). All demo files are re-runnable.
SET NOCOUNT ON;
USE [MarketLabV2_Demo];
GO
SELECT @@VERSION AS EngineVersion;
SELECT CONVERT(varchar(30),SERVERPROPERTY('Edition')) AS Edition, d.compatibility_level AS CompatibilityLevel, d.collation_name AS Collation
FROM sys.databases d WHERE d.name=DB_NAME();
SELECT p.name AS Marker, CONVERT(varchar(40),p.value) AS Value FROM sys.extended_properties p WHERE p.class=0 AND p.name IN (N'MarketLabSchema',N'MarketLabDeployState') ORDER BY p.name;
SELECT (SELECT COUNT(*) FROM sys.tables WHERE is_ms_shipped=0) AS Tables,
       (SELECT COUNT(*) FROM sys.views WHERE is_ms_shipped=0) AS Views,
       (SELECT COUNT(*) FROM sys.procedures WHERE is_ms_shipped=0) AS Procedures,
       (SELECT COUNT(*) FROM sys.objects WHERE type IN('IF','FN','TF') AND is_ms_shipped=0) AS Functions,
       (SELECT COUNT(*) FROM sys.triggers WHERE parent_class=1 AND is_disabled=0) AS EnabledTriggers;
SELECT DatasetId,DatasetCode,DataKind,RightsStatus,AdjustmentBasis,ObservedThrough FROM dbo.Dataset ORDER BY DatasetId;
SELECT 'Prediction' AS TableName,COUNT(*) AS Rows_ FROM dbo.Prediction UNION ALL SELECT 'DailyPrice',COUNT(*) FROM dbo.DailyPrice UNION ALL SELECT 'ImportBatch',COUNT(*) FROM dbo.ImportBatch;
-- Expected: schema 2.0 / COMPLETE, 17 tables, 6 views, 5 procedures, 6 functions, 15 enabled triggers; all datasets SYNTHETIC / SYNTHETIC_OWN.
GO
