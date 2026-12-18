-- 04 - Functions. ONE shared evaluation definition (fn_PredictionEvaluation) feeds every metric in the system.
USE [MarketLabV2_Demo];
GO
-- Source-close return in percent. NULL for missing / non-positive prices (never 0).
-- decimal(38,8): exact for the whole decimal(19,6) price domain (V1's decimal(19,8) overflowed on extreme ratios, error 8115).
CREATE OR ALTER FUNCTION dbo.fn_CalculateReturn(@StartPrice decimal(19,6),@EndPrice decimal(19,6))
RETURNS decimal(38,8) AS
BEGIN
 RETURN CASE WHEN @StartPrice IS NULL OR @StartPrice<=0 OR @EndPrice IS NULL OR @EndPrice<=0 THEN NULL
 ELSE CONVERT(decimal(38,8),(@EndPrice-@StartPrice)/@StartPrice*100.0) END;
END;
GO
-- Three directions: negative, zero, positive. Zero matches only zero. (Illustrative; the label used by evaluation is binary, see below.)
CREATE OR ALTER FUNCTION dbo.fn_CheckPredictionDirection(@PredictedReturn decimal(38,8),@ActualReturn decimal(38,8))
RETURNS bit AS
BEGIN
 RETURN CASE WHEN @PredictedReturn IS NULL OR @ActualReturn IS NULL THEN NULL
 WHEN SIGN(@PredictedReturn)=SIGN(@ActualReturn) THEN 1 ELSE 0 END;
END;
GO
-- Members of an index on one historical date (point-in-time). No hidden "today": the date is a parameter.
CREATE OR ALTER FUNCTION dbo.fn_IndexMembersAsOf(@IndexId int,@AsOfDate date)
RETURNS TABLE AS RETURN
 SELECT m.IndexId,m.StockId,s.Ticker,m.ValidFrom,m.ValidTo,m.EvidenceNote
 FROM dbo.IndexMembership m JOIN dbo.Stock s ON s.StockId=m.StockId
 WHERE m.IndexId=@IndexId AND @AsOfDate BETWEEN m.ValidFrom AND m.ValidTo;
GO
-- THE evaluation definition. Every stored prediction appears exactly once with an explicit EvalStatus.
-- Status precedence (first that applies):
--   ASOF_MISSING         @AsOfDate is NULL (nothing can be proven mature)
--   NOT_OUT_OF_SAMPLE    OriginDate <= run ValidationEnd (should be impossible: trigger; kept as defence in depth)
--   IMMATURE             TargetDate > @AsOfDate (the outcome is not yet known at the evaluation date)
--   BEYOND_OBSERVED      TargetDate > dataset ObservedThrough (the data source has not observed that far)
--   MISSING_ORIGIN_PRICE no DailyPrice row for (dataset, stock, OriginDate)
--   MISSING_TARGET_PRICE no DailyPrice row for (dataset, stock, TargetDate)
--   ELIGIBLE             everything above satisfied -> labels and score contributions exist
-- ActualLabel = 1 iff Close(target) > Close(origin), else 0 (ties are 0, by TargetDefinition.LabelRule). It is NULL (not 0) when not ELIGIBLE.
-- PredictedLabel = 1 iff Probability >= Threshold. Log loss clips probabilities at 1e-12 so p=0 or p=1 is finite.
CREATE OR ALTER FUNCTION dbo.fn_PredictionEvaluation(@AsOfDate date)
RETURNS TABLE AS RETURN
 SELECT p.RunId,r.ModelId,r.DatasetId,r.TargetId,p.StockId,p.OriginDate,f.TargetDate,t.HorizonSessions,
  p.ProbabilityPositive,r.Threshold,x.EvalStatus,
  CONVERT(bit,y.Y) AS ActualLabel,
  CONVERT(bit,CASE WHEN y.Y IS NOT NULL THEN CASE WHEN p.ProbabilityPositive>=r.Threshold THEN 1 ELSE 0 END END) AS PredictedLabel,
  CASE WHEN y.Y IS NOT NULL THEN dbo.fn_CalculateReturn(a.ClosePrice,z.ClosePrice) END AS ActualSourceCloseReturnPct,
  CASE WHEN y.Y IS NOT NULL THEN POWER(CONVERT(float,p.ProbabilityPositive)-y.Y,2) END AS BrierContribution,
  CASE WHEN y.Y IS NOT NULL THEN -LOG(CASE WHEN y.Y=1
        THEN CASE WHEN p.ProbabilityPositive<0.000000000001 THEN 0.000000000001 ELSE CONVERT(float,p.ProbabilityPositive) END
        ELSE CASE WHEN p.ProbabilityPositive>0.999999999999 THEN 0.000000000001 ELSE 1.0-CONVERT(float,p.ProbabilityPositive) END END) END AS LogLossContribution
 FROM dbo.Prediction p
 JOIN dbo.ModelRun r ON r.RunId=p.RunId
 JOIN dbo.ForecastOrigin f ON f.RunId=p.RunId AND f.OriginDate=p.OriginDate
 JOIN dbo.TargetDefinition t ON t.TargetId=r.TargetId
 JOIN dbo.Dataset d ON d.DatasetId=r.DatasetId
 LEFT JOIN dbo.DailyPrice a ON a.DatasetId=r.DatasetId AND a.StockId=p.StockId AND a.TradeDate=p.OriginDate
 LEFT JOIN dbo.DailyPrice z ON z.DatasetId=r.DatasetId AND z.StockId=p.StockId AND z.TradeDate=f.TargetDate
 CROSS APPLY (SELECT CASE
   WHEN @AsOfDate IS NULL THEN 'ASOF_MISSING'
   WHEN p.OriginDate<=r.ValidationEnd THEN 'NOT_OUT_OF_SAMPLE'
   WHEN f.TargetDate>@AsOfDate THEN 'IMMATURE'
   WHEN f.TargetDate>d.ObservedThrough THEN 'BEYOND_OBSERVED'
   WHEN a.StockId IS NULL THEN 'MISSING_ORIGIN_PRICE'
   WHEN z.StockId IS NULL THEN 'MISSING_TARGET_PRICE'
   ELSE 'ELIGIBLE' END AS EvalStatus) x
 CROSS APPLY (SELECT CASE WHEN x.EvalStatus='ELIGIBLE' THEN CASE WHEN z.ClosePrice>a.ClosePrice THEN 1 ELSE 0 END END AS Y) y;
GO
-- Backward-compatible name: only the evaluable rows (same columns as V1 plus the two score contributions).
CREATE OR ALTER FUNCTION dbo.fn_EligiblePredictions(@AsOfDate date)
RETURNS TABLE AS RETURN
 SELECT e.RunId,e.ModelId,e.DatasetId,e.TargetId,e.StockId,e.OriginDate,e.TargetDate,e.HorizonSessions,e.ProbabilityPositive,e.Threshold,
  e.ActualLabel,e.PredictedLabel,e.ActualSourceCloseReturnPct,e.BrierContribution,e.LogLossContribution
 FROM dbo.fn_PredictionEvaluation(@AsOfDate) e WHERE e.EvalStatus='ELIGIBLE';
GO
-- Per-run scorecard WITH accounting. One row per run even when nothing is evaluable (metrics are then NULL, never 0).
-- @FromDate/@ToDate filter OriginDate; NULL means unbounded.
CREATE OR ALTER FUNCTION dbo.fn_ModelPerformance(@AsOfDate date,@FromDate date,@ToDate date)
RETURNS TABLE AS RETURN
 SELECT r.RunId,r.RunCode,r.ModelId,r.DatasetId,r.TargetId,t.HorizonSessions,@AsOfDate AS EvaluationAsOf,
  COUNT_BIG(e.RunId) AS StoredRows,
  SUM(CASE WHEN e.EvalStatus='ELIGIBLE' THEN 1 ELSE 0 END) AS EvaluatedRows,
  SUM(CASE WHEN e.EvalStatus<>'ELIGIBLE' THEN 1 ELSE 0 END) AS ExcludedRows,
  SUM(CASE WHEN e.EvalStatus='IMMATURE' THEN 1 ELSE 0 END) AS ImmatureRows,
  SUM(CASE WHEN e.EvalStatus='BEYOND_OBSERVED' THEN 1 ELSE 0 END) AS BeyondObservedRows,
  SUM(CASE WHEN e.EvalStatus='MISSING_ORIGIN_PRICE' THEN 1 ELSE 0 END) AS MissingOriginPriceRows,
  SUM(CASE WHEN e.EvalStatus='MISSING_TARGET_PRICE' THEN 1 ELSE 0 END) AS MissingTargetPriceRows,
  CONVERT(decimal(9,6),1.0*SUM(CASE WHEN e.EvalStatus='ELIGIBLE' THEN 1 ELSE 0 END)/NULLIF(COUNT_BIG(e.RunId),0)) AS EvaluationCoverage,
  AVG(CASE WHEN e.EvalStatus='ELIGIBLE' THEN CONVERT(decimal(19,10),CASE WHEN e.PredictedLabel=e.ActualLabel THEN 1.0 ELSE 0.0 END) END) AS Accuracy,
  AVG(e.BrierContribution) AS BrierScore,
  AVG(e.LogLossContribution) AS NaturalLogLoss
 FROM dbo.ModelRun r JOIN dbo.TargetDefinition t ON t.TargetId=r.TargetId
 LEFT JOIN dbo.fn_PredictionEvaluation(@AsOfDate) e ON e.RunId=r.RunId
  AND (@FromDate IS NULL OR e.OriginDate>=@FromDate) AND (@ToDate IS NULL OR e.OriginDate<=@ToDate)
 GROUP BY r.RunId,r.RunCode,r.ModelId,r.DatasetId,r.TargetId,t.HorizonSessions;
GO
