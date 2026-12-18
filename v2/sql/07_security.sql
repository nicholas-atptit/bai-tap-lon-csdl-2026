-- 07 - Authorization model (database roles only; NO logins, NO passwords, NO server details are created here).
-- Principle: the business-rule layer is the set of procedures + triggers. Roles below stop ordinary users from bypassing it
-- with direct INSERT/UPDATE/DELETE. Procedures and views are owned by dbo, so ownership chaining lets them write/read the
-- tables on behalf of a caller who has no table permission.   db_owner / sysadmin (the DBA) can always bypass: that is by design.
--   ml_data_operator    loads data ONLY through usp_InsertDailyPrice / usp_AddPrediction / usp_ImportDailyPrices (+ the staging table)
--   ml_research_analyst reads approved views / functions and runs the read-only evaluation procedures; sees no base table
--   ml_examiner_readonly reads everything in dbo (tables, views, functions) and runs read-only procedures; cannot write anything
USE [MarketLabV2_Demo];
GO
IF DATABASE_PRINCIPAL_ID(N'ml_data_operator') IS NULL CREATE ROLE ml_data_operator;
IF DATABASE_PRINCIPAL_ID(N'ml_research_analyst') IS NULL CREATE ROLE ml_research_analyst;
IF DATABASE_PRINCIPAL_ID(N'ml_examiner_readonly') IS NULL CREATE ROLE ml_examiner_readonly;
GO
-- Operator
GRANT EXECUTE ON dbo.usp_InsertDailyPrice TO ml_data_operator;
GRANT EXECUTE ON dbo.usp_AddPrediction TO ml_data_operator;
GRANT EXECUTE ON dbo.usp_ImportDailyPrices TO ml_data_operator;
GRANT SELECT,INSERT,DELETE ON stg.DailyPriceImport TO ml_data_operator;     -- stage rows, then clear them
GRANT SELECT ON dbo.vw_ImportBatchSummary TO ml_data_operator;
GRANT SELECT ON dbo.vw_DatasetCoverage TO ml_data_operator;
DENY INSERT,UPDATE,DELETE ON SCHEMA::dbo TO ml_data_operator;  -- no direct table writes
GO
-- Analyst
GRANT SELECT ON dbo.vw_LatestStockPrice TO ml_research_analyst;
GRANT SELECT ON dbo.vw_StudyUniverse TO ml_research_analyst;
GRANT SELECT ON dbo.vw_VN30SnapshotJune2026 TO ml_research_analyst;
GRANT SELECT ON dbo.vw_ModelPerformance TO ml_research_analyst;
GRANT SELECT ON dbo.vw_DatasetCoverage TO ml_research_analyst;
GRANT SELECT ON dbo.fn_IndexMembersAsOf TO ml_research_analyst;
GRANT SELECT ON dbo.fn_PredictionEvaluation TO ml_research_analyst;
GRANT SELECT ON dbo.fn_EligiblePredictions TO ml_research_analyst;
GRANT SELECT ON dbo.fn_ModelPerformance TO ml_research_analyst;
GRANT EXECUTE ON dbo.fn_CalculateReturn TO ml_research_analyst;
GRANT EXECUTE ON dbo.fn_CheckPredictionDirection TO ml_research_analyst;
GRANT EXECUTE ON dbo.usp_GetModelPerformance TO ml_research_analyst;
GRANT EXECUTE ON dbo.usp_CompareModels TO ml_research_analyst;
DENY INSERT,UPDATE,DELETE ON SCHEMA::dbo TO ml_research_analyst;
GO
-- Examiner
GRANT SELECT ON SCHEMA::dbo TO ml_examiner_readonly;
GRANT EXECUTE ON dbo.fn_CalculateReturn TO ml_examiner_readonly;
GRANT EXECUTE ON dbo.fn_CheckPredictionDirection TO ml_examiner_readonly;
GRANT EXECUTE ON dbo.usp_GetModelPerformance TO ml_examiner_readonly;
GRANT EXECUTE ON dbo.usp_CompareModels TO ml_examiner_readonly;
DENY INSERT,UPDATE,DELETE,ALTER ON SCHEMA::dbo TO ml_examiner_readonly;
DENY EXECUTE ON dbo.usp_InsertDailyPrice TO ml_examiner_readonly;
DENY EXECUTE ON dbo.usp_AddPrediction TO ml_examiner_readonly;
DENY EXECUTE ON dbo.usp_ImportDailyPrices TO ml_examiner_readonly;
GO
