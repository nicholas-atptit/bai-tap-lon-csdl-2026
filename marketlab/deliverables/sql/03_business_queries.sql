/* MarketLab - business queries. Identical to app.QueryCatalog, which SQL Lab executes. */
USE [MarketLab_t_bootstrap_261220064108];
GO
SET NOCOUNT ON;
GO

/* W01 - Danh mục mã chứng khoán theo mẫu mã
   Tìm mã theo mẫu mã và hiển thị sàn, ngành. Mã chưa có ngành vẫn được liệt kê.
   Concepts: SELECT, INNER JOIN, LEFT JOIN, LIKE, ORDER BY */
PRINT 'W01';
DECLARE @Pattern nvarchar(100) = N'V%';
SELECT i.Ticker, e.ExchangeCode AS Exchange, i.CompanyNameEn AS Company, n.NameEn AS Industry, i.ListedDate
FROM dbo.Instrument AS i
INNER JOIN dbo.Exchange AS e ON e.ExchangeId = i.ExchangeId
LEFT JOIN dbo.Industry AS n ON n.IndustryId = i.IndustryId
WHERE i.Ticker LIKE @Pattern
ORDER BY e.ExchangeCode, i.Ticker;
GO

/* W02 - Phiên gần nhất đã lưu của từng mã
   Trả về quan sát mới nhất của từng mã trong tập dữ liệu đã chọn.
   Concepts: CTE, hàm cửa sổ ROW_NUMBER, INNER JOIN */
PRINT 'W02';
DECLARE @DatasetId int = '1';
WITH Ranked AS (
  SELECT InstrumentId, TradeDate, OpenPrice, HighPrice, LowPrice, ClosePrice, Volume,
         ROW_NUMBER() OVER (PARTITION BY InstrumentId ORDER BY TradeDate DESC) AS Position
  FROM dbo.DailyPrice
  WHERE DatasetId = @DatasetId
)
SELECT i.Ticker, r.TradeDate, r.OpenPrice, r.HighPrice, r.LowPrice, r.ClosePrice, r.Volume
FROM Ranked AS r
INNER JOIN dbo.Instrument AS i ON i.InstrumentId = r.InstrumentId
WHERE r.Position = 1
ORDER BY i.Ticker;
GO

/* W03 - Phiên có khối lượng bất thường
   Các phiên có khối lượng vượt một bội số khối lượng trung bình của chính mã đó.
   Concepts: Truy vấn con tương quan, BETWEEN, TOP */
PRINT 'W03';
DECLARE @DatasetId int = '1';
DECLARE @Multiple decimal(18,4) = '3';
DECLARE @FromDate date = '2026-01-01';
DECLARE @ToDate date = '2026-12-31';
SELECT TOP (200) i.Ticker, p.TradeDate, p.ClosePrice, p.Volume,
  (SELECT CONVERT(bigint, AVG(CONVERT(decimal(25,2), q.Volume))) FROM dbo.DailyPrice AS q
    WHERE q.DatasetId = p.DatasetId AND q.InstrumentId = p.InstrumentId) AS AverageVolume
FROM dbo.DailyPrice AS p
INNER JOIN dbo.Instrument AS i ON i.InstrumentId = p.InstrumentId
WHERE p.DatasetId = @DatasetId
  AND p.TradeDate BETWEEN @FromDate AND @ToDate
  AND p.Volume > @Multiple * (SELECT AVG(CONVERT(decimal(25,2), q.Volume)) FROM dbo.DailyPrice AS q
                              WHERE q.DatasetId = p.DatasetId AND q.InstrumentId = p.InstrumentId)
ORDER BY p.Volume DESC;
GO

/* W04 - Thay đổi thành phần VN30 giữa hai đợt công bố
   Mã nào được thêm vào, loại khỏi hay vẫn thuộc VN30 giữa hai đợt công bố đã ghi.
   Concepts: FULL OUTER JOIN, hàm bảng, CASE, CTE */
PRINT 'W04';
DECLARE @EarlierDate date = '2026-01-31';
DECLARE @LaterDate date = '2026-12-31';
WITH Earlier AS (SELECT InstrumentId, Ticker FROM dbo.fn_IndexMembers('VN30', @EarlierDate)),
     Later   AS (SELECT InstrumentId, Ticker FROM dbo.fn_IndexMembers('VN30', @LaterDate))
SELECT COALESCE(l.Ticker, e.Ticker) AS Ticker,
       CASE WHEN e.InstrumentId IS NULL THEN N'Mới vào'
            WHEN l.InstrumentId IS NULL THEN N'Bị loại'
            ELSE N'Giữ nguyên' END AS Change
FROM Earlier AS e
FULL OUTER JOIN Later AS l ON l.InstrumentId = e.InstrumentId
ORDER BY Change, Ticker;
GO

/* W05 - Mã có đủ lịch sử và thanh khoản
   Chỉ giữ các mã có nhóm dòng đạt số phiên tối thiểu và khối lượng trung bình tối thiểu.
   Concepts: GROUP BY, HAVING, COUNT, AVG, MIN, MAX */
PRINT 'W05';
DECLARE @DatasetId int = '1';
DECLARE @MinSessions int = '500';
DECLARE @MinAverageVolume int = '5000000';
SELECT i.Ticker, COUNT(*) AS Sessions, MIN(p.TradeDate) AS FirstSession, MAX(p.TradeDate) AS LastSession,
       CONVERT(bigint, AVG(CONVERT(decimal(25,2), p.Volume))) AS AverageVolume
FROM dbo.DailyPrice AS p
INNER JOIN dbo.Instrument AS i ON i.InstrumentId = p.InstrumentId
WHERE p.DatasetId = @DatasetId
GROUP BY i.Ticker
HAVING COUNT(*) >= @MinSessions AND AVG(CONVERT(decimal(25,2), p.Volume)) >= @MinAverageVolume
ORDER BY AverageVolume DESC;
GO

/* W06 - Phiên của sàn chưa có quan sát nào
   Dựng lưới mã × phiên của sàn rồi giữ các tổ hợp chưa có dòng giá.
   Concepts: RIGHT JOIN, bảng dẫn xuất, CROSS APPLY, phản nối bằng IS NULL */
PRINT 'W06';
DECLARE @DatasetId int = '1';
DECLARE @FromDate date = '2023-01-01';
DECLARE @ToDate date = '2026-12-31';
SELECT g.Ticker, g.TradeDate
FROM dbo.DailyPrice AS p
RIGHT JOIN (
  SELECT i.InstrumentId, i.Ticker, t.TradeDate
  FROM dbo.Instrument AS i
  INNER JOIN dbo.TradingSession AS t ON t.ExchangeId = i.ExchangeId
  CROSS APPLY (SELECT MIN(f.TradeDate) AS FirstDate FROM dbo.DailyPrice AS f
               WHERE f.DatasetId = @DatasetId AND f.InstrumentId = i.InstrumentId) AS h
  WHERE t.TradeDate >= h.FirstDate AND t.TradeDate BETWEEN @FromDate AND @ToDate
) AS g ON p.DatasetId = @DatasetId AND p.InstrumentId = g.InstrumentId AND p.TradeDate = g.TradeDate
WHERE p.InstrumentId IS NULL
ORDER BY g.Ticker, g.TradeDate;
GO

/* W07 - Phiên biến động giá mạnh nhất
   Xếp hạng phiên theo mức thay đổi phần trăm tuyệt đối so với phiên đã lưu trước đó.
   Concepts: TOP (n), hàm cửa sổ LAG, hàm vô hướng, truy vấn con bảng */
PRINT 'W07';
DECLARE @DatasetId int = '1';
DECLARE @TopN int = '20';
DECLARE @FromDate date = '2026-01-01';
DECLARE @ToDate date = '2026-12-31';
SELECT TOP (@TopN) i.Ticker, m.TradeDate, m.PreviousClose, m.ClosePrice,
       dbo.fn_ReturnPct(m.PreviousClose, m.ClosePrice) AS ReturnPct
FROM (
  SELECT InstrumentId, TradeDate, ClosePrice,
         LAG(ClosePrice) OVER (PARTITION BY InstrumentId ORDER BY TradeDate) AS PreviousClose
  FROM dbo.DailyPrice
  WHERE DatasetId = @DatasetId
) AS m
INNER JOIN dbo.Instrument AS i ON i.InstrumentId = m.InstrumentId
WHERE m.PreviousClose IS NOT NULL AND m.TradeDate BETWEEN @FromDate AND @ToDate
ORDER BY ABS(dbo.fn_ReturnPct(m.PreviousClose, m.ClosePrice)) DESC, i.Ticker;
GO

/* W08 - 10% mã dẫn đầu theo giá trị giao dịch
   Một phần mười số mã có giá trị giao dịch (đóng cửa × khối lượng) lớn nhất trong kỳ.
   Concepts: TOP PERCENT, SUM, GROUP BY, ORDER BY theo tổng hợp */
PRINT 'W08';
DECLARE @DatasetId int = '1';
DECLARE @FromDate date = '2026-01-01';
DECLARE @ToDate date = '2026-12-31';
SELECT TOP (10) PERCENT i.Ticker, COUNT(*) AS Sessions, SUM(p.Volume) AS TotalVolume,
       SUM(CONVERT(decimal(38,4), p.ClosePrice) * p.Volume) AS TradedValue
FROM dbo.DailyPrice AS p
INNER JOIN dbo.Instrument AS i ON i.InstrumentId = p.InstrumentId
WHERE p.DatasetId = @DatasetId AND p.TradeDate BETWEEN @FromDate AND @ToDate
GROUP BY i.Ticker
ORDER BY SUM(CONVERT(decimal(38,4), p.ClosePrice) * p.Volume) DESC;
GO

/* W09 - Mã thuộc VN30 ở cả hai ngày
   Các mã có mặt trong VN30 ở cả hai đợt công bố.
   Concepts: INTERSECT, hàm bảng */
PRINT 'W09';
DECLARE @EarlierDate date = '2026-01-31';
DECLARE @LaterDate date = '2026-12-31';
SELECT Ticker, CompanyNameEn FROM dbo.fn_IndexMembers('VN30', @EarlierDate)
INTERSECT
SELECT Ticker, CompanyNameEn FROM dbo.fn_IndexMembers('VN30', @LaterDate)
ORDER BY Ticker;
GO

/* W10 - Mã rời khỏi VN30
   Các mã có ở đợt trước nhưng không có ở đợt sau.
   Concepts: EXCEPT, hàm bảng */
PRINT 'W10';
DECLARE @EarlierDate date = '2026-01-31';
DECLARE @LaterDate date = '2026-12-31';
SELECT Ticker, CompanyNameEn FROM dbo.fn_IndexMembers('VN30', @EarlierDate)
EXCEPT
SELECT Ticker, CompanyNameEn FROM dbo.fn_IndexMembers('VN30', @LaterDate)
ORDER BY Ticker;
GO

/* W11 - UNION và UNION ALL trên hai tập chỉ số
   Đếm số dòng gộp VN30 và HNX30 khi có và không loại trùng.
   Concepts: UNION, UNION ALL, bảng dẫn xuất */
PRINT 'W11';
DECLARE @EarlierDate date = '2026-01-31';
DECLARE @LaterDate date = '2026-12-31';
SELECT N'UNION (loại dòng trùng)' AS SetOperator, COUNT(*) AS ResultRows
FROM (SELECT Ticker FROM dbo.fn_IndexMembers('VN30', @EarlierDate)
      UNION
      SELECT Ticker FROM dbo.fn_IndexMembers('VN30', @LaterDate)) AS u
UNION ALL
SELECT N'UNION ALL (giữ mọi dòng)', COUNT(*)
FROM (SELECT Ticker FROM dbo.fn_IndexMembers('VN30', @EarlierDate)
      UNION ALL
      SELECT Ticker FROM dbo.fn_IndexMembers('VN30', @LaterDate)) AS a;
GO

/* W12 - Mã có giá đóng cửa gần nhất trong khoảng giá
   Lọc giá đóng cửa mới nhất của từng mã nằm giữa hai mức giá (nghìn đồng).
   Concepts: View, BETWEEN, ORDER BY */
PRINT 'W12';
DECLARE @DatasetId int = '1';
DECLARE @MinPrice decimal(18,4) = '20';
DECLARE @MaxPrice decimal(18,4) = '50';
SELECT Ticker, ExchangeCode AS Exchange, TradeDate, ClosePrice, ReturnPct, Volume
FROM dbo.vw_LatestPrice
WHERE DatasetId = @DatasetId AND ClosePrice BETWEEN @MinPrice AND @MaxPrice
ORDER BY ClosePrice DESC;
GO

/* W13 - Hiệu suất ngành theo kỳ
   Tỷ suất trung bình theo kỳ của từng ngành, chỉ với ngành có ít nhất hai mã.
   Concepts: Truy vấn con bảng, hàm bảng nội tuyến, GROUP BY, HAVING, AVG */
PRINT 'W13';
DECLARE @DatasetId int = '1';
DECLARE @FromDate date = '2026-01-01';
DECLARE @ToDate date = '2026-12-31';
SELECT p.Sector, COUNT(*) AS Instruments, CONVERT(decimal(19,4), AVG(r.PeriodReturnPct)) AS AverageReturnPct,
       CONVERT(decimal(19,4), MIN(r.PeriodReturnPct)) AS WeakestPct, CONVERT(decimal(19,4), MAX(r.PeriodReturnPct)) AS StrongestPct
FROM (SELECT InstrumentId, PeriodReturnPct FROM dbo.fn_PeriodStatistics(@DatasetId, @FromDate, @ToDate, NULL)) AS r
INNER JOIN dbo.vw_InstrumentProfile AS p ON p.InstrumentId = r.InstrumentId
GROUP BY p.Sector
HAVING COUNT(*) >= 2
ORDER BY AverageReturnPct DESC;
GO

/* W14 - Mã có giá trị giao dịch trên mức trung bình
   Các mã có giá trị giao dịch trong kỳ vượt mức trung bình toàn bộ mã, kèm thứ hạng.
   Concepts: CTE, truy vấn con vô hướng, hàm cửa sổ RANK */
PRINT 'W14';
DECLARE @DatasetId int = '1';
DECLARE @FromDate date = '2026-01-01';
DECLARE @ToDate date = '2026-12-31';
WITH Value AS (
  SELECT InstrumentId, ApproxTurnover AS TradedValue
  FROM dbo.fn_PeriodStatistics(@DatasetId, @FromDate, @ToDate, NULL)
)
SELECT RANK() OVER (ORDER BY v.TradedValue DESC) AS ValueRank, i.Ticker, v.TradedValue,
       (SELECT AVG(TradedValue) FROM Value) AS MarketAverage
FROM Value AS v
INNER JOIN dbo.Instrument AS i ON i.InstrumentId = v.InstrumentId
WHERE v.TradedValue > (SELECT AVG(TradedValue) FROM Value)
ORDER BY ValueRank;
GO

/* W15 - Tỷ suất từng mã so với chỉ số của sàn
   So tỷ suất theo kỳ của từng mã trên sàn với tỷ suất của chính chỉ số đó.
   Concepts: Truy vấn con vô hướng với TOP (1), CROSS JOIN, INNER JOIN */
PRINT 'W15';
DECLARE @DatasetId int = '1';
DECLARE @IndexCode varchar(10) = 'VNINDEX';
DECLARE @FromDate date = '2026-01-01';
DECLARE @ToDate date = '2026-12-31';
SELECT i.Ticker, s.PeriodReturnPct, x.IndexReturnPct, s.PeriodReturnPct - x.IndexReturnPct AS ExcessReturnPct
FROM dbo.fn_PeriodStatistics(@DatasetId, @FromDate, @ToDate, NULL) AS s
INNER JOIN dbo.Instrument AS i ON i.InstrumentId = s.InstrumentId
INNER JOIN dbo.MarketIndex AS m ON m.ExchangeId = i.ExchangeId AND m.IndexCode = @IndexCode
CROSS JOIN (SELECT dbo.fn_ReturnPct(
   (SELECT TOP (1) q.CloseValue FROM dbo.IndexPrice AS q INNER JOIN dbo.MarketIndex AS k ON k.IndexId = q.IndexId
     WHERE k.IndexCode = @IndexCode AND q.TradeDate BETWEEN @FromDate AND @ToDate ORDER BY q.TradeDate),
   (SELECT TOP (1) q.CloseValue FROM dbo.IndexPrice AS q INNER JOIN dbo.MarketIndex AS k ON k.IndexId = q.IndexId
     WHERE k.IndexCode = @IndexCode AND q.TradeDate BETWEEN @FromDate AND @ToDate ORDER BY q.TradeDate DESC)) AS IndexReturnPct) AS x
ORDER BY ExcessReturnPct DESC;
GO

/* W16 - Giá mở, cao, thấp, đóng và khối lượng theo tháng
   Gộp các dòng theo ngày của một mã thành nến tháng.
   Concepts: CTE, FIRST_VALUE, GROUP BY, EOMONTH */
PRINT 'W16';
DECLARE @DatasetId int = '1';
DECLARE @Ticker varchar(10) = 'FPT';
WITH Daily AS (
  SELECT EOMONTH(p.TradeDate) AS MonthEnd, p.HighPrice, p.LowPrice, p.Volume,
         FIRST_VALUE(p.OpenPrice) OVER (PARTITION BY EOMONTH(p.TradeDate) ORDER BY p.TradeDate) AS MonthOpen,
         FIRST_VALUE(p.ClosePrice) OVER (PARTITION BY EOMONTH(p.TradeDate) ORDER BY p.TradeDate DESC) AS MonthClose
  FROM dbo.DailyPrice AS p
  INNER JOIN dbo.Instrument AS i ON i.InstrumentId = p.InstrumentId
  WHERE p.DatasetId = @DatasetId AND i.Ticker = @Ticker
)
SELECT MonthEnd, MIN(MonthOpen) AS OpenPrice, MAX(HighPrice) AS HighPrice, MIN(LowPrice) AS LowPrice,
       MIN(MonthClose) AS ClosePrice, SUM(Volume) AS Volume, COUNT(*) AS Sessions
FROM Daily
GROUP BY MonthEnd
ORDER BY MonthEnd DESC;
GO
