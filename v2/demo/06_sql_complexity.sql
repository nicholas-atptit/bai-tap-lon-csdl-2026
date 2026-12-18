-- DEMO 2 - SQL QUERY COMPLEXITY (2 minutes). Read only.
-- Business question: "Which (dataset, industry) groups are large enough to report, which sessions are unusually busy for their own stock,
--                      and why must a set-membership test be written with NOT EXISTS?"
SET NOCOUNT ON;
USE [MarketLabV2_Demo];
GO
PRINT '--- A. FOUR-table JOIN + GROUP BY + HAVING: report only groups with at least 120 price rows (one group is dropped by HAVING, not by WHERE)';
SELECT d.DatasetCode,COALESCE(i.IndustryName,N'(chua biet nganh)') AS Industry,COUNT(DISTINCT s.StockId) AS Stocks,COUNT_BIG(*) AS PriceRows,
       AVG(CONVERT(decimal(25,2),p.Volume)) AS AverageVolume
FROM dbo.DailyPrice p
JOIN dbo.Dataset d ON d.DatasetId=p.DatasetId
JOIN dbo.Stock s   ON s.StockId=p.StockId
LEFT JOIN dbo.Industry i ON i.IndustryId=s.IndustryId
WHERE p.DatasetId IN(1,2)       -- the two full demo datasets; dataset 3 is the sandbox that the import demo writes to
GROUP BY d.DatasetCode,i.IndustryName
HAVING COUNT_BIG(*)>=120
ORDER BY d.DatasetCode,Industry;
GO
PRINT '--- A2. The same query WITHOUT the HAVING, to see what HAVING removed';
SELECT d.DatasetCode,COALESCE(i.IndustryName,N'(chua biet nganh)') AS Industry,COUNT_BIG(*) AS PriceRows
FROM dbo.DailyPrice p JOIN dbo.Dataset d ON d.DatasetId=p.DatasetId JOIN dbo.Stock s ON s.StockId=p.StockId LEFT JOIN dbo.Industry i ON i.IndustryId=s.IndustryId WHERE p.DatasetId IN(1,2)
GROUP BY d.DatasetCode,i.IndustryName ORDER BY d.DatasetCode,Industry;
GO
PRINT '--- B. CORRELATED SUBQUERY: sessions whose volume exceeds 1.2 x the average of the SAME stock in the SAME dataset (first 6 rows)';
DECLARE @Factor decimal(5,2)=1.20;
SELECT TOP(6) d.DatasetCode,s.Ticker,p.TradeDate,p.Volume,
       CONVERT(decimal(25,2),(SELECT AVG(CONVERT(decimal(25,2),q.Volume)) FROM dbo.DailyPrice q WHERE q.DatasetId=p.DatasetId AND q.StockId=p.StockId)) AS AverageVolume
FROM dbo.DailyPrice p JOIN dbo.Dataset d ON d.DatasetId=p.DatasetId JOIN dbo.Stock s ON s.StockId=p.StockId
WHERE p.Volume>@Factor*(SELECT AVG(CONVERT(decimal(25,2),q.Volume)) FROM dbo.DailyPrice q WHERE q.DatasetId=p.DatasetId AND q.StockId=p.StockId)
ORDER BY d.DatasetCode,s.Ticker,p.TradeDate;
GO
PRINT '--- C. SET OPERATORS: UNION removes duplicates, UNION ALL keeps them (16 distinct keys, 32 rows)';
WITH P AS(SELECT DISTINCT DatasetId,StockId FROM dbo.DailyPrice WHERE DatasetId IN(1,2)),
     F AS(SELECT DISTINCT r.DatasetId,p.StockId FROM dbo.Prediction p JOIN dbo.ModelRun r ON r.RunId=p.RunId WHERE r.DatasetId IN(1,2))
SELECT 'UNION' AS SetOperator,COUNT(*) AS KeyRows FROM (SELECT DatasetId,StockId FROM P UNION SELECT DatasetId,StockId FROM F) u
UNION ALL
SELECT 'UNION ALL',COUNT(*) FROM (SELECT DatasetId,StockId FROM P UNION ALL SELECT DatasetId,StockId FROM F) ua;
GO
PRINT '--- D. The NULL trap: NOT IN returns 0 rows when the subquery contains a NULL; NOT EXISTS answers correctly (1)';
DECLARE @Seen TABLE(IndustryId int NULL);
INSERT @Seen VALUES(1),(NULL);
SELECT 'NOT IN' AS Method,COUNT(*) AS UnusedIndustriesReported FROM dbo.Industry i WHERE i.IndustryId NOT IN(SELECT IndustryId FROM @Seen)
UNION ALL
SELECT 'NOT EXISTS',COUNT(*) FROM dbo.Industry i WHERE NOT EXISTS(SELECT 1 FROM @Seen s WHERE s.IndustryId=i.IndustryId);
GO
