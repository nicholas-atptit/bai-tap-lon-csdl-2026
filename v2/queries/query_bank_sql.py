"""MarketLab V2 query bank - SQL layer (pure data).  Level A = basic, B = intermediate, C = advanced.
Every query is self-contained: parameters are DECLAREd at the top, nothing reads the system clock, nothing depends on another query.
IDs Q01-Q16 keep the V1 numbering (8 of them were defective in V1: Q04 Q08 Q09 Q10 Q12 Q13 Q15 Q16 - see BASELINE_AUDIT.md);
Q17-Q30 are new in V2."""

QUERIES = [
 dict(id="Q01", level="A", title="Danh mục cổ phiếu và tình trạng metadata", sql="""
SELECT s.StockId,s.Ticker,COALESCE(s.CompanyName,N'(chua co)') AS CompanyName,
       CASE WHEN s.IndustryId IS NULL THEN 'UNKNOWN' ELSE 'KNOWN' END AS IndustryStatus,s.IsSynthetic,m.MarketCode
FROM dbo.Stock s JOIN dbo.Market m ON m.MarketId=s.MarketId
ORDER BY s.Ticker;"""),
 dict(id="Q02", level="A", title="Giá gần nhất của từng cổ phiếu trong từng dataset (INNER JOIN)", sql="""
SELECT d.DatasetCode,s.Ticker,p.TradeDate,p.ClosePrice,p.PriceUnit,p.PriceBasis
FROM dbo.vw_LatestStockPrice p
INNER JOIN dbo.Stock s ON s.StockId=p.StockId
INNER JOIN dbo.Dataset d ON d.DatasetId=p.DatasetId
ORDER BY d.DatasetCode,s.Ticker;"""),
 dict(id="Q03", level="A", title="Cổ phiếu chưa có phân ngành (LEFT JOIN anti-join)", sql="""
SELECT s.Ticker,i.IndustryName
FROM dbo.Stock s LEFT JOIN dbo.Industry i ON i.IndustryId=s.IndustryId
WHERE i.IndustryId IS NULL
ORDER BY s.Ticker;"""),
 dict(id="Q04", level="B", title="Đối chiếu phạm vi có giá và có dự báo theo (dataset, mã) (FULL JOIN)", sql="""
WITH P AS(SELECT DISTINCT DatasetId,StockId FROM dbo.DailyPrice),
     F AS(SELECT DISTINCT r.DatasetId,p.StockId FROM dbo.Prediction p JOIN dbo.ModelRun r ON r.RunId=p.RunId)
SELECT COALESCE(P.DatasetId,F.DatasetId) AS DatasetId,COALESCE(P.StockId,F.StockId) AS StockId,
       CASE WHEN P.StockId IS NULL THEN 0 ELSE 1 END AS HasPrice,
       CASE WHEN F.StockId IS NULL THEN 0 ELSE 1 END AS HasForecast
FROM P FULL JOIN F ON F.DatasetId=P.DatasetId AND F.StockId=P.StockId
ORDER BY DatasetId,StockId;"""),
 dict(id="Q05", level="B", title="Khối lượng trung bình theo ngành và dataset (GROUP BY, UNKNOWN không bị coi là 0)", sql="""
SELECT d.DatasetCode,COALESCE(i.IndustryName,N'(chua co metadata nganh)') AS IndustryName,
       COUNT_BIG(*) AS PriceRows,AVG(CONVERT(decimal(25,2),p.Volume)) AS AverageVolume
FROM dbo.DailyPrice p
JOIN dbo.Dataset d ON d.DatasetId=p.DatasetId
JOIN dbo.Stock s ON s.StockId=p.StockId
LEFT JOIN dbo.Industry i ON i.IndustryId=s.IndustryId
GROUP BY d.DatasetCode,i.IndustryName
ORDER BY d.DatasetCode,IndustryName;"""),
 dict(id="Q06", level="B", title="Mã có ít nhất N phiên giá trong dataset (GROUP BY + HAVING, tham số)", sql="""
DECLARE @MinSessions int=34;
SELECT d.DatasetCode,s.Ticker,COUNT(*) AS ObservedSessions
FROM dbo.DailyPrice p JOIN dbo.Dataset d ON d.DatasetId=p.DatasetId JOIN dbo.Stock s ON s.StockId=p.StockId
GROUP BY d.DatasetCode,s.Ticker
HAVING COUNT(*)>=@MinSessions
ORDER BY d.DatasetCode,s.Ticker;"""),
 dict(id="Q07", level="B", title="Phiên có khối lượng vượt 1,20 lần trung bình của chính mã đó (truy vấn con tương quan)", sql="""
DECLARE @Factor decimal(5,2)=1.20;
SELECT d.DatasetCode,s.Ticker,p.TradeDate,p.Volume,
       CONVERT(decimal(25,2),(SELECT AVG(CONVERT(decimal(25,2),q.Volume)) FROM dbo.DailyPrice q WHERE q.DatasetId=p.DatasetId AND q.StockId=p.StockId)) AS AverageVolume
FROM dbo.DailyPrice p JOIN dbo.Dataset d ON d.DatasetId=p.DatasetId JOIN dbo.Stock s ON s.StockId=p.StockId
WHERE p.Volume>@Factor*(SELECT AVG(CONVERT(decimal(25,2),q.Volume)) FROM dbo.DailyPrice q WHERE q.DatasetId=p.DatasetId AND q.StockId=p.StockId)
ORDER BY d.DatasetCode,s.Ticker,p.TradeDate;"""),
 dict(id="Q08", level="B", title="UNION so với UNION ALL trên tập khóa (dataset, mã) quản lý từ giá hoặc dự báo", sql="""
WITH P AS(SELECT DISTINCT DatasetId,StockId FROM dbo.DailyPrice),
     F AS(SELECT DISTINCT r.DatasetId,p.StockId FROM dbo.Prediction p JOIN dbo.ModelRun r ON r.RunId=p.RunId)
SELECT 'UNION' AS SetOperator,COUNT(*) AS KeyRows FROM (SELECT DatasetId,StockId FROM P UNION SELECT DatasetId,StockId FROM F) u
UNION ALL
SELECT 'UNION ALL',COUNT(*) FROM (SELECT DatasetId,StockId FROM P UNION ALL SELECT DatasetId,StockId FROM F) ua;"""),
 dict(id="Q09", level="B", title="Hai run cùng dự báo những gì (INTERSECT, chọn run theo mã, không theo MIN/MAX)", sql="""
DECLARE @RunA varchar(70)='DEMO_MODEL1_H5_ALT',@RunB varchar(70)='DEMO_MODEL2_H5_ALT';
WITH A AS(SELECT p.StockId,p.OriginDate FROM dbo.Prediction p JOIN dbo.ModelRun r ON r.RunId=p.RunId WHERE r.RunCode=@RunA),
     B AS(SELECT p.StockId,p.OriginDate FROM dbo.Prediction p JOIN dbo.ModelRun r ON r.RunId=p.RunId WHERE r.RunCode=@RunB)
SELECT (SELECT COUNT(*) FROM A) AS RunA_Rows,(SELECT COUNT(*) FROM B) AS RunB_Rows,
       (SELECT COUNT(*) FROM (SELECT StockId FROM A INTERSECT SELECT StockId FROM B) x) AS CommonStocks,
       (SELECT COUNT(*) FROM (SELECT StockId,OriginDate FROM A INTERSECT SELECT StockId,OriginDate FROM B) y) AS CommonStockOriginKeys;"""),
 dict(id="Q10", level="B", title="Dự báo đáng lẽ phải có nhưng chưa được lưu, theo universe tại ngày gốc (EXCEPT)", sql="""
WITH Expected AS(
  SELECT r.RunId,m.StockId,fo.OriginDate
  FROM dbo.ModelRun r JOIN dbo.Dataset d ON d.DatasetId=r.DatasetId
  JOIN dbo.ForecastOrigin fo ON fo.RunId=r.RunId
  CROSS APPLY dbo.fn_IndexMembersAsOf(d.UniverseIndexId,fo.OriginDate) m
  WHERE d.UniverseIndexId IS NOT NULL)
SELECT r.RunCode,s.Ticker,x.OriginDate
FROM (SELECT RunId,StockId,OriginDate FROM Expected EXCEPT SELECT RunId,StockId,OriginDate FROM dbo.Prediction) x
JOIN dbo.ModelRun r ON r.RunId=x.RunId JOIN dbo.Stock s ON s.StockId=x.StockId
ORDER BY r.RunCode,x.OriginDate,s.Ticker;"""),
 dict(id="Q11", level="A", title="Khớp mẫu với LIKE, ký tự đại diện và ESCAPE", sql="""
SELECT v.Pattern,COUNT(s.StockId) AS Matches
FROM (VALUES('DEMO0[1-3]'),('DEMO0_'),('DEMO0\\_'),('%A%')) v(Pattern)
LEFT JOIN dbo.Stock s ON s.Ticker LIKE v.Pattern ESCAPE '\\'
GROUP BY v.Pattern
ORDER BY v.Pattern;"""),
 dict(id="Q12", level="B", title="Cửa sổ 7 ngày lịch đầu tiên của TỪNG dataset (BETWEEN)", sql="""
WITH D0 AS(SELECT DatasetId,MIN(TradeDate) AS FirstDay FROM dbo.DailyPrice GROUP BY DatasetId)
SELECT d.DatasetCode,D0.FirstDay,DATEADD(day,6,D0.FirstDay) AS LastDay,
       COUNT(DISTINCT p.TradeDate) AS Sessions,COUNT_BIG(*) AS PriceRows,MIN(p.ClosePrice) AS MinClose,MAX(p.ClosePrice) AS MaxClose
FROM D0 JOIN dbo.DailyPrice p ON p.DatasetId=D0.DatasetId AND p.TradeDate BETWEEN D0.FirstDay AND DATEADD(day,6,D0.FirstDay)
JOIN dbo.Dataset d ON d.DatasetId=D0.DatasetId
GROUP BY d.DatasetCode,D0.FirstDay
ORDER BY d.DatasetCode;"""),
 dict(id="Q13", level="B", title="3 mã tăng giá nguồn mạnh nhất TRONG TỪNG dataset (ROW_NUMBER theo phân vùng)", sql="""
WITH R AS(SELECT DatasetId,StockId,MIN(TradeDate) AS D0,MAX(TradeDate) AS D1 FROM dbo.DailyPrice GROUP BY DatasetId,StockId),
X AS(
  SELECT R.DatasetId,s.Ticker,R.D0,R.D1,dbo.fn_CalculateReturn(a.ClosePrice,z.ClosePrice) AS SourceCloseReturnPct,
         ROW_NUMBER() OVER(PARTITION BY R.DatasetId ORDER BY dbo.fn_CalculateReturn(a.ClosePrice,z.ClosePrice) DESC,s.Ticker) AS rn
  FROM R JOIN dbo.Stock s ON s.StockId=R.StockId
  JOIN dbo.DailyPrice a ON a.DatasetId=R.DatasetId AND a.StockId=R.StockId AND a.TradeDate=R.D0
  JOIN dbo.DailyPrice z ON z.DatasetId=R.DatasetId AND z.StockId=R.StockId AND z.TradeDate=R.D1)
SELECT d.DatasetCode,X.rn AS RankInDataset,X.Ticker,X.D0 AS FromDate,X.D1 AS ToDate,X.SourceCloseReturnPct
FROM X JOIN dbo.Dataset d ON d.DatasetId=X.DatasetId
WHERE X.rn<=3
ORDER BY d.DatasetCode,X.rn;"""),
 dict(id="Q14", level="A", title="Hàm vô hướng: hướng lợi suất, NULL và tỷ lệ cực đoan", sql="""
SELECT dbo.fn_CheckPredictionDirection(1.0,2.0) AS PositiveMatch,
       dbo.fn_CheckPredictionDirection(0,0)     AS FlatMatch,
       dbo.fn_CheckPredictionDirection(0,1)     AS FlatMismatch,
       dbo.fn_CheckPredictionDirection(NULL,1)  AS NullStaysNull,
       dbo.fn_CalculateReturn(0.000001,9999999999999.999999) AS ExtremeRatioPct,
       dbo.fn_CalculateReturn(0,10)             AS ZeroStartIsNull;"""),
 dict(id="Q15", level="B", title="Bảng điểm mô hình từ view (không dùng đồng hồ hệ thống, có kế toán loại trừ)", sql="""
SELECT p.RunCode,m.ModelCode,p.DatasetId,p.EvaluationAsOf,p.StoredRows,p.EvaluatedRows,p.ExcludedRows,
       p.ImmatureRows,p.BeyondObservedRows,p.MissingOriginPriceRows,p.MissingTargetPriceRows,
       p.EvaluationCoverage,p.Accuracy,p.BrierScore,p.NaturalLogLoss
FROM dbo.vw_ModelPerformance p JOIN dbo.ForecastModel m ON m.ModelId=p.ModelId
ORDER BY p.RunId;"""),
 dict(id="Q16", level="B", title="Phiên thiếu giá so với universe tại thời điểm (LEFT JOIN trên lịch x membership)", sql="""
SELECT d.DatasetCode,s.Ticker,t.TradeDate AS MissingSession
FROM dbo.Dataset d
JOIN dbo.TradingDay t ON t.DatasetId=d.DatasetId AND t.TradeDate<=d.ObservedThrough
JOIN dbo.IndexMembership m ON m.IndexId=d.UniverseIndexId AND t.TradeDate BETWEEN m.ValidFrom AND m.ValidTo
JOIN dbo.Stock s ON s.StockId=m.StockId
LEFT JOIN dbo.DailyPrice p ON p.DatasetId=d.DatasetId AND p.StockId=m.StockId AND p.TradeDate=t.TradeDate
WHERE p.StockId IS NULL
ORDER BY d.DatasetCode,s.Ticker,t.TradeDate;"""),
 dict(id="Q17", level="B", title="INSERT / UPDATE / DELETE với OUTPUT trong giao dịch rồi ROLLBACK", sql="""
-- OUTPUT ... INTO is required here: tables that have triggers do not allow a bare OUTPUT clause (error 334).
IF @@TRANCOUNT <> 0 THROW 53017,N'Run Q17 outside an existing transaction.',1;
BEGIN TRY
DECLARE @L1 TABLE(BatchId int,Status varchar(6),SourceKind varchar(24));
DECLARE @L2 TABLE(StockId int,TradeDate date,InsertedClose decimal(19,6));
DECLARE @L3 TABLE(OldClose decimal(19,6),NewClose decimal(19,6));
DECLARE @L4 TABLE(StockId int,TradeDate date,DeletedClose decimal(19,6));
DECLARE @B int;
BEGIN TRANSACTION;
  DECLARE @DemoDate date=(
    SELECT MIN(t.TradeDate) FROM dbo.TradingDay t WHERE t.DatasetId=3
      AND NOT EXISTS(SELECT 1 FROM dbo.DailyPrice p WITH(UPDLOCK,HOLDLOCK)
                     WHERE p.DatasetId=3 AND p.StockId=1 AND p.TradeDate=t.TradeDate));
  IF @DemoDate IS NULL THROW 53017,N'No free sandbox session.',1;
  INSERT dbo.ImportBatch(DatasetId,SourceKind,SourceLabel)
    OUTPUT inserted.BatchId,inserted.Status,inserted.SourceKind INTO @L1
    VALUES(3,'MANUAL_ENTRY',N'Demo DML trong giao dich');
  SET @B=(SELECT BatchId FROM @L1);
  INSERT dbo.DailyPrice(DatasetId,StockId,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume,BatchId)
    OUTPUT inserted.StockId,inserted.TradeDate,inserted.ClosePrice INTO @L2
    VALUES(3,1,@DemoDate,10,11,9,10,100,@B);
  UPDATE dbo.DailyPrice SET ClosePrice=10.5
    OUTPUT deleted.ClosePrice,inserted.ClosePrice INTO @L3
    WHERE DatasetId=3 AND StockId=1 AND TradeDate=@DemoDate;
  DELETE dbo.DailyPrice OUTPUT deleted.StockId,deleted.TradeDate,deleted.ClosePrice INTO @L4
    WHERE DatasetId=3 AND StockId=1 AND TradeDate=@DemoDate;
  SELECT 1 AS Step,'INSERT ImportBatch' AS Statement,CONCAT('BatchId=',BatchId,' Status=',Status) AS OutputClause FROM @L1
  UNION ALL SELECT 2,'INSERT DailyPrice',CONCAT('Stock=',StockId,' Date=',TradeDate,' Close=',InsertedClose) FROM @L2
  UNION ALL SELECT 3,'UPDATE DailyPrice',CONCAT('Close ',OldClose,' -> ',NewClose) FROM @L3
  UNION ALL SELECT 4,'DELETE DailyPrice',CONCAT('Stock=',StockId,' Date=',TradeDate,' Close=',DeletedClose) FROM @L4
  ORDER BY Step;
  DECLARE @Before int=(SELECT COUNT(*) FROM dbo.Prediction WHERE RunId=1);
  DELETE dbo.Prediction WHERE RunId=1;            -- a large, destructive DELETE ... that the transaction can still take back
  DECLARE @During int=(SELECT COUNT(*) FROM dbo.Prediction WHERE RunId=1);
ROLLBACK TRANSACTION;
SELECT @Before AS Run1ForecastsBefore,@During AS Run1ForecastsInsideTransactionAfterDelete,
       (SELECT COUNT(*) FROM dbo.Prediction WHERE RunId=1) AS Run1ForecastsAfterRollback,
       (SELECT COUNT(*) FROM dbo.ImportBatch WHERE DatasetId=3) AS SandboxBatchesAfterRollback,
       (SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3) AS SandboxPricesAfterRollback;
END TRY
BEGIN CATCH
  IF XACT_STATE()<>0 ROLLBACK;
  THROW;
END CATCH;"""),
 dict(id="Q18", level="B", title="NOT IN so với NOT EXISTS khi cột con chứa NULL", sql="""
DECLARE @Seen TABLE(IndustryId int NULL);
INSERT @Seen VALUES(1),(NULL);
SELECT 'NOT IN' AS Method,COUNT(*) AS UnusedIndustriesReported
FROM dbo.Industry i WHERE i.IndustryId NOT IN(SELECT IndustryId FROM @Seen)
UNION ALL
SELECT 'NOT EXISTS',COUNT(*)
FROM dbo.Industry i WHERE NOT EXISTS(SELECT 1 FROM @Seen s WHERE s.IndustryId=i.IndustryId);"""),
 dict(id="Q19", level="B", title="Bán nối (semi-join) bằng EXISTS so với JOIN làm nhân đôi dòng", sql="""
DECLARE @RunCode varchar(70)='DEMO_MODEL1_H5';
SELECT (SELECT COUNT(*) FROM dbo.Stock s WHERE EXISTS(SELECT 1 FROM dbo.Prediction p JOIN dbo.ModelRun r ON r.RunId=p.RunId WHERE r.RunCode=@RunCode AND p.StockId=s.StockId)) AS StocksWithForecast_EXISTS,
       (SELECT COUNT(*) FROM dbo.Stock s JOIN dbo.Prediction p ON p.StockId=s.StockId JOIN dbo.ModelRun r ON r.RunId=p.RunId WHERE r.RunCode=@RunCode) AS RowsFromPlainJoin,
       (SELECT COUNT(DISTINCT s.StockId) FROM dbo.Stock s JOIN dbo.Prediction p ON p.StockId=s.StockId JOIN dbo.ModelRun r ON r.RunId=p.RunId WHERE r.RunCode=@RunCode) AS DistinctStocksFromJoin;"""),
 dict(id="Q20", level="B", title="Kế toán trạng thái đánh giá theo run tại một AsOfDate (tổng hợp có điều kiện)", sql="""
DECLARE @AsOf date='20250131';
SELECT r.RunCode,COUNT(*) AS Stored,
       SUM(CASE WHEN e.EvalStatus='ELIGIBLE' THEN 1 ELSE 0 END) AS Eligible,
       SUM(CASE WHEN e.EvalStatus='IMMATURE' THEN 1 ELSE 0 END) AS Immature,
       SUM(CASE WHEN e.EvalStatus='BEYOND_OBSERVED' THEN 1 ELSE 0 END) AS BeyondObserved,
       SUM(CASE WHEN e.EvalStatus='MISSING_ORIGIN_PRICE' THEN 1 ELSE 0 END) AS MissingOriginPrice,
       SUM(CASE WHEN e.EvalStatus='MISSING_TARGET_PRICE' THEN 1 ELSE 0 END) AS MissingTargetPrice
FROM dbo.fn_PredictionEvaluation(@AsOf) e JOIN dbo.ModelRun r ON r.RunId=e.RunId
GROUP BY r.RunCode
ORDER BY r.RunCode;"""),
 dict(id="Q21", level="C", title="Xếp hạng khối lượng theo tháng: RANK, DENSE_RANK, ROW_NUMBER", sql="""
WITH M AS(
  SELECT p.DatasetId,DATEFROMPARTS(YEAR(p.TradeDate),MONTH(p.TradeDate),1) AS MonthStart,p.StockId,SUM(p.Volume) AS TotalVolume
  FROM dbo.DailyPrice p GROUP BY p.DatasetId,DATEFROMPARTS(YEAR(p.TradeDate),MONTH(p.TradeDate),1),p.StockId),
R AS(
  SELECT M.*,RANK() OVER(PARTITION BY DatasetId,MonthStart ORDER BY TotalVolume DESC) AS VolumeRank,
         DENSE_RANK() OVER(PARTITION BY DatasetId,MonthStart ORDER BY TotalVolume DESC) AS VolumeDenseRank,
         ROW_NUMBER() OVER(PARTITION BY DatasetId,MonthStart ORDER BY TotalVolume DESC,StockId) AS RowNo
  FROM M)
SELECT d.DatasetCode,R.MonthStart,s.Ticker,R.TotalVolume,R.VolumeRank,R.VolumeDenseRank,R.RowNo
FROM R JOIN dbo.Dataset d ON d.DatasetId=R.DatasetId JOIN dbo.Stock s ON s.StockId=R.StockId
WHERE R.RowNo<=2
ORDER BY d.DatasetCode,R.MonthStart,R.RowNo;"""),
 dict(id="Q22", level="C", title="Biến động một phiên lớn nhất bằng LAG (phiên đầu là NULL, không phải 0)", sql="""
WITH L AS(
  SELECT p.DatasetId,p.StockId,p.TradeDate,p.ClosePrice,
         LAG(p.ClosePrice) OVER(PARTITION BY p.DatasetId,p.StockId ORDER BY p.TradeDate) AS PrevClose,
         LAG(p.TradeDate)  OVER(PARTITION BY p.DatasetId,p.StockId ORDER BY p.TradeDate) AS PrevDate
  FROM dbo.DailyPrice p),
X AS(SELECT L.*,dbo.fn_CalculateReturn(PrevClose,ClosePrice) AS ReturnPct FROM L)
SELECT TOP(6) d.DatasetCode,s.Ticker,X.PrevDate,X.TradeDate,DATEDIFF(day,X.PrevDate,X.TradeDate) AS CalendarDaysBetween,X.ReturnPct
FROM X JOIN dbo.Dataset d ON d.DatasetId=X.DatasetId JOIN dbo.Stock s ON s.StockId=X.StockId
WHERE X.ReturnPct IS NOT NULL
ORDER BY ABS(X.ReturnPct) DESC,d.DatasetCode,s.Ticker,X.TradeDate;"""),
 dict(id="Q23", level="C", title="So sánh cặp hai mô hình CHỈ trên tập quan sát chung (common support)", sql="""
DECLARE @RunA varchar(70)='DEMO_MODEL1_H5_ALT',@RunB varchar(70)='DEMO_MODEL2_H5_ALT',@AsOf date='20250219';
WITH E AS(
  SELECT r.RunCode,e.StockId,e.OriginDate,e.TargetDate,e.BrierContribution AS Brier,e.LogLossContribution AS LogLoss,
         CASE WHEN e.PredictedLabel=e.ActualLabel THEN 1.0 ELSE 0.0 END AS Hit
  FROM dbo.fn_EligiblePredictions(@AsOf) e JOIN dbo.ModelRun r ON r.RunId=e.RunId
  WHERE r.RunCode IN(@RunA,@RunB)),
C AS(SELECT StockId,OriginDate,TargetDate FROM E GROUP BY StockId,OriginDate,TargetDate HAVING COUNT(*)=2)
SELECT E.RunCode,(SELECT COUNT(*) FROM E E2 WHERE E2.RunCode=E.RunCode) AS EvaluableOwn,COUNT(*) AS CommonObservations,
       AVG(E.Hit) AS Accuracy,AVG(E.Brier) AS BrierScore,AVG(E.LogLoss) AS NaturalLogLoss
FROM E JOIN C ON C.StockId=E.StockId AND C.OriginDate=E.OriginDate AND C.TargetDate=E.TargetDate
GROUP BY E.RunCode
ORDER BY E.RunCode;"""),
 dict(id="Q24", level="C", title="Universe tại thời điểm so với danh sách cuối kỳ áp ngược (survivorship / look-ahead)", sql="""
WITH Dates AS(SELECT CONVERT(date,v.d) AS AsOfDate FROM(VALUES('20250103'),('20250120'),('20250205'),('20250219')) v(d)),
     Terminal AS(SELECT StockId FROM dbo.fn_IndexMembersAsOf(2,'20250219'))
SELECT dt.AsOfDate,
  (SELECT COUNT(*) FROM dbo.fn_IndexMembersAsOf(2,dt.AsOfDate)) AS PointInTimeMembers,
  (SELECT COUNT(*) FROM Terminal) AS TerminalRosterMembers,
  (SELECT COUNT(*) FROM Terminal t WHERE NOT EXISTS(SELECT 1 FROM dbo.fn_IndexMembersAsOf(2,dt.AsOfDate) m WHERE m.StockId=t.StockId)) AS NotYetMembers_InTerminalRoster,
  (SELECT COUNT(*) FROM dbo.fn_IndexMembersAsOf(2,dt.AsOfDate) m WHERE NOT EXISTS(SELECT 1 FROM Terminal t WHERE t.StockId=m.StockId)) AS RealMembers_MissingFromTerminalRoster
FROM Dates dt
ORDER BY dt.AsOfDate;"""),
 dict(id="Q25", level="C", title="Truy vết nguồn gốc của một dự báo tới lô nhập giá (provenance)", sql="""
DECLARE @RunCode varchar(70)='DEMO_MODEL1_H5',@Ticker varchar(40)='DEMO01',@Origin date='20250102';
SELECT r.RunCode,ds.DatasetCode,s.Ticker,p.OriginDate,fo.TargetDate,p.ProbabilityPositive,
       a.ClosePrice AS OriginClose,ba.BatchId AS OriginBatch,ba.SourceKind AS OriginSourceKind,LEFT(ba.SourceSha256,16) AS OriginSourceSha256Prefix,
       z.ClosePrice AS TargetClose,bz.BatchId AS TargetBatch,ds.RightsStatus
FROM dbo.Prediction p
JOIN dbo.ModelRun r ON r.RunId=p.RunId
JOIN dbo.Dataset ds ON ds.DatasetId=r.DatasetId
JOIN dbo.Stock s ON s.StockId=p.StockId
JOIN dbo.ForecastOrigin fo ON fo.RunId=p.RunId AND fo.OriginDate=p.OriginDate
JOIN dbo.DailyPrice a ON a.DatasetId=r.DatasetId AND a.StockId=p.StockId AND a.TradeDate=p.OriginDate
JOIN dbo.ImportBatch ba ON ba.DatasetId=a.DatasetId AND ba.BatchId=a.BatchId
JOIN dbo.DailyPrice z ON z.DatasetId=r.DatasetId AND z.StockId=p.StockId AND z.TradeDate=fo.TargetDate
JOIN dbo.ImportBatch bz ON bz.DatasetId=z.DatasetId AND bz.BatchId=z.BatchId
WHERE r.RunCode=@RunCode AND s.Ticker=@Ticker AND p.OriginDate=@Origin;"""),
 dict(id="Q26", level="C", title="Đối soát sổ cái nhập liệu với dữ liệu (LEFT JOIN, số 0 có nghĩa)", sql="""
SELECT d.DatasetCode,
       COUNT(DISTINCT b.BatchId) AS Batches,
       (SELECT COUNT_BIG(*) FROM dbo.DailyPrice p WHERE p.DatasetId=d.DatasetId) AS PriceRows,
       (SELECT COUNT_BIG(*) FROM dbo.DailyPrice p JOIN dbo.ImportBatch ib ON ib.DatasetId=p.DatasetId AND ib.BatchId=p.BatchId WHERE p.DatasetId=d.DatasetId) AS PriceRowsWithBatch,
       COALESCE(SUM(b.RowsAccepted),0) AS LedgerRowsAccepted,
       COALESCE(SUM(b.RowsRejected),0) AS LedgerRowsRejected,
       (SELECT COUNT(*) FROM dbo.ImportReject x JOIN dbo.ImportBatch ib ON ib.BatchId=x.BatchId WHERE ib.DatasetId=d.DatasetId) AS RejectDetailRows
FROM dbo.Dataset d LEFT JOIN dbo.ImportBatch b ON b.DatasetId=d.DatasetId
GROUP BY d.DatasetId,d.DatasetCode
ORDER BY d.DatasetCode;"""),
 dict(id="Q27", level="B", title="RIGHT JOIN với bảng tạm: lưới lịch x danh sách theo dõi (và cái bẫy bỏ qua membership)", sql="""
CREATE TABLE #Watch(StockId int NOT NULL PRIMARY KEY);
INSERT #Watch VALUES(2),(4),(6),(8);
SELECT s.Ticker,g.TradeDate AS SessionWithoutPrice
FROM dbo.DailyPrice p
RIGHT JOIN (SELECT td.TradeDate,w.StockId FROM dbo.TradingDay td CROSS JOIN #Watch w
            WHERE td.DatasetId=2 AND td.TradeDate BETWEEN '20250120' AND '20250214') g
       ON p.DatasetId=2 AND p.StockId=g.StockId AND p.TradeDate=g.TradeDate
JOIN dbo.Stock s ON s.StockId=g.StockId
WHERE p.StockId IS NULL
ORDER BY s.Ticker,g.TradeDate;
DROP TABLE #Watch;"""),
 dict(id="Q28", level="C", title="Ba loại thiếu dữ liệu: phân loại từng ô (mã x phiên) của lưới", sql="""
WITH G AS(
  SELECT d.DatasetId,d.ObservedThrough,s.StockId,t.TradeDate,
         CASE WHEN d.UniverseIndexId IS NULL THEN 1
              WHEN EXISTS(SELECT 1 FROM dbo.IndexMembership m WHERE m.IndexId=d.UniverseIndexId AND m.StockId=s.StockId AND t.TradeDate BETWEEN m.ValidFrom AND m.ValidTo) THEN 1
              ELSE 0 END AS IsMember
  FROM dbo.Dataset d JOIN dbo.TradingDay t ON t.DatasetId=d.DatasetId CROSS JOIN dbo.Stock s
  WHERE EXISTS(SELECT 1 FROM dbo.DailyPrice x WHERE x.DatasetId=d.DatasetId)),
C AS(
  SELECT G.DatasetId,
         CASE WHEN G.TradeDate>G.ObservedThrough THEN 'NOT_YET_OBSERVED'
              WHEN p.StockId IS NOT NULL AND G.IsMember=1 THEN 'OBSERVED_IN_UNIVERSE'
              WHEN p.StockId IS NOT NULL AND G.IsMember=0 THEN 'OBSERVED_OUTSIDE_UNIVERSE'
              WHEN G.IsMember=1 THEN 'MISSING_IN_UNIVERSE'
              ELSE 'NOT_EXPECTED_NOT_MEMBER' END AS CellClass
  FROM G LEFT JOIN dbo.DailyPrice p ON p.DatasetId=G.DatasetId AND p.StockId=G.StockId AND p.TradeDate=G.TradeDate)
SELECT d.DatasetCode,C.CellClass,COUNT(*) AS Cells
FROM C JOIN dbo.Dataset d ON d.DatasetId=C.DatasetId
GROUP BY d.DatasetCode,C.CellClass
ORDER BY d.DatasetCode,C.CellClass;"""),
 dict(id="Q29", level="C", title="Độ trưởng thành của dự báo theo thời gian: một run, nhiều AsOfDate (CROSS APPLY)", sql="""
SELECT a.AsOf,
       SUM(CASE WHEN e.EvalStatus='ELIGIBLE' THEN 1 ELSE 0 END) AS Eligible,
       SUM(CASE WHEN e.EvalStatus='IMMATURE' THEN 1 ELSE 0 END) AS Immature,
       SUM(CASE WHEN e.EvalStatus='BEYOND_OBSERVED' THEN 1 ELSE 0 END) AS BeyondObserved,
       COUNT(*) AS Stored
FROM(SELECT CONVERT(date,v.d) AS AsOf FROM(VALUES('20250110'),('20250115'),('20250131'),('20250210'),('20250219')) v(d)) a
CROSS APPLY dbo.fn_PredictionEvaluation(a.AsOf) e
WHERE e.RunId=(SELECT RunId FROM dbo.ModelRun WHERE RunCode='DEMO_MODEL1_H5')
GROUP BY a.AsOf
ORDER BY a.AsOf;"""),
 dict(id="Q30", level="C", title="Hiệu chỉnh xác suất theo nhóm 0,2 và cờ mẫu nhỏ", sql="""
DECLARE @RunCode varchar(70)='DEMO_MODEL1_H5_ALT',@AsOf date='20250219',@MinN int=20;
WITH B AS(
  SELECT CASE WHEN e.ProbabilityPositive>=1 THEN 4 ELSE CONVERT(int,FLOOR(e.ProbabilityPositive*5)) END AS Bucket,
         CONVERT(float,e.ProbabilityPositive) AS P,CONVERT(float,e.ActualLabel) AS Y
  FROM dbo.fn_EligiblePredictions(@AsOf) e JOIN dbo.ModelRun r ON r.RunId=e.RunId WHERE r.RunCode=@RunCode)
SELECT Bucket,Bucket*0.2 AS LowerBound,(Bucket+1)*0.2 AS UpperBound,COUNT(*) AS N,AVG(P) AS MeanPredicted,AVG(Y) AS ObservedUpRate,
       CASE WHEN COUNT(*)<@MinN THEN 'LOW_N' ELSE 'OK' END AS SampleFlag
FROM B GROUP BY Bucket ORDER BY Bucket;"""),
]
