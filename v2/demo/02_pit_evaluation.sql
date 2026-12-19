-- DEMO 2 - POINT-IN-TIME UNIVERSE AND HONEST EVALUATION (3 minutes). Read only.
SET NOCOUNT ON;
USE [MarketLabV2_Demo];
GO
PRINT '--- A. Membership depends on the date: DEMOPIT (index 2) members on four dates vs the LAST roster applied backwards';
WITH D(AsOf) AS (SELECT CONVERT(date,v) FROM (VALUES('20250103'),('20250120'),('20250205'),('20250219')) x(v)),
Term AS (SELECT StockId FROM dbo.fn_IndexMembersAsOf(2,'20250219'))
SELECT D.AsOf,(SELECT COUNT(*) FROM dbo.fn_IndexMembersAsOf(2,D.AsOf)) AS PointInTimeMembers,
       (SELECT COUNT(*) FROM Term) AS TerminalRosterMembers,
       (SELECT COUNT(*) FROM Term t WHERE NOT EXISTS(SELECT 1 FROM dbo.fn_IndexMembersAsOf(2,D.AsOf) p WHERE p.StockId=t.StockId)) AS WrongIfRosterAppliedBackward
FROM D ORDER BY D.AsOf;
GO
PRINT '--- B. The SAME run, three evaluation dates: maturity is explicit (no hidden "today")';
SELECT a.AsOf,e.EvalStatus,COUNT(*) AS Predictions
FROM (VALUES(CONVERT(date,'20250110')),(CONVERT(date,'20250131')),(CONVERT(date,'20250219'))) a(AsOf)
CROSS APPLY dbo.fn_PredictionEvaluation(a.AsOf) e WHERE e.RunId=1 GROUP BY a.AsOf,e.EvalStatus ORDER BY a.AsOf,e.EvalStatus;
GO
PRINT '--- C. Scorecard with exclusion accounting at 2025-02-19 (stored vs evaluated vs excluded, and WHY)';
SELECT RunCode,StoredRows,EvaluatedRows,ImmatureRows,BeyondObservedRows,MissingOriginPriceRows,MissingTargetPriceRows,EvaluationCoverage,
       CONVERT(decimal(9,6),Accuracy) AS Accuracy,CONVERT(decimal(9,6),BrierScore) AS Brier,CONVERT(decimal(9,6),NaturalLogLoss) AS LogLoss
FROM dbo.fn_ModelPerformance('20250219',NULL,NULL) ORDER BY RunId;
GO
PRINT '--- D. Nothing mature yet (AsOf 2025-01-01): metrics are NULL, never 0, and the row still appears';
SELECT RunCode,StoredRows,EvaluatedRows,EvaluationCoverage,Accuracy,BrierScore FROM dbo.fn_ModelPerformance('20250101',NULL,NULL) WHERE RunId IN(1,3) ORDER BY RunId;
GO
PRINT '--- E. Fair comparison: runs 3 and 4 are scored ONLY on observations both can be evaluated on (common support)';
EXEC dbo.usp_CompareModels '3,4','20250101','20260101','20250219';
GO
PRINT '--- F. Bad input is refused, not guessed: a run list with an empty token';
BEGIN TRY EXEC dbo.usp_CompareModels '3,,4','20250101','20260101','20250219'; END TRY
BEGIN CATCH PRINT '    error '+CONVERT(varchar(10),ERROR_NUMBER())+': '+ERROR_MESSAGE(); END CATCH;
GO
