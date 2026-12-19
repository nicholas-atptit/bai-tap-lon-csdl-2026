/* MarketLab - the business query library. The application executes exactly these statements (stored here,
   parameter values bound with sp_executesql), so what is shown in SQL Lab is what runs. */
SET QUOTED_IDENTIFIER ON; SET ANSI_NULLS ON; SET XACT_ABORT ON; SET NOCOUNT ON;
GO
BEGIN TRANSACTION;
DELETE FROM app.QueryCatalog;

INSERT app.QueryCatalog(QueryId, Title, Objective, Concepts, SqlText, ParamsJson) VALUES
('W01', N'Danh mục mã chứng khoán theo mẫu mã',
 N'Tìm mã theo mẫu mã và hiển thị sàn, ngành. Mã chưa có ngành vẫn được liệt kê.',
 N'SELECT, INNER JOIN, LEFT JOIN, LIKE, ORDER BY',
 N'SELECT i.Ticker, e.ExchangeCode AS Exchange, i.CompanyNameEn AS Company, n.NameEn AS Industry, i.ListedDate
FROM dbo.Instrument AS i
INNER JOIN dbo.Exchange AS e ON e.ExchangeId = i.ExchangeId
LEFT JOIN dbo.Industry AS n ON n.IndustryId = i.IndustryId
WHERE i.Ticker LIKE @Pattern
ORDER BY e.ExchangeCode, i.Ticker;',
 N'[{"name":"Pattern","label":"Mẫu mã","type":"text","default":"V%"}]'),

('W02', N'Phiên gần nhất đã lưu của từng mã',
 N'Trả về quan sát mới nhất của từng mã trong tập dữ liệu đã chọn.',
 N'CTE, hàm cửa sổ ROW_NUMBER, INNER JOIN',
 N'WITH Ranked AS (
  SELECT InstrumentId, TradeDate, OpenPrice, HighPrice, LowPrice, ClosePrice, Volume,
         ROW_NUMBER() OVER (PARTITION BY InstrumentId ORDER BY TradeDate DESC) AS Position
  FROM dbo.DailyPrice
  WHERE DatasetId = @DatasetId
)
SELECT i.Ticker, r.TradeDate, r.OpenPrice, r.HighPrice, r.LowPrice, r.ClosePrice, r.Volume
FROM Ranked AS r
INNER JOIN dbo.Instrument AS i ON i.InstrumentId = r.InstrumentId
WHERE r.Position = 1
ORDER BY i.Ticker;',
 N'[{"name":"DatasetId","label":"Tập dữ liệu","type":"dataset","default":"1"}]'),

('W03', N'Phiên có khối lượng bất thường',
 N'Các phiên có khối lượng vượt một bội số khối lượng trung bình của chính mã đó.',
 N'Truy vấn con tương quan, BETWEEN, TOP',
 N'SELECT TOP (200) i.Ticker, p.TradeDate, p.ClosePrice, p.Volume,
  (SELECT CONVERT(bigint, AVG(CONVERT(decimal(25,2), q.Volume))) FROM dbo.DailyPrice AS q
    WHERE q.DatasetId = p.DatasetId AND q.InstrumentId = p.InstrumentId) AS AverageVolume
FROM dbo.DailyPrice AS p
INNER JOIN dbo.Instrument AS i ON i.InstrumentId = p.InstrumentId
WHERE p.DatasetId = @DatasetId
  AND p.TradeDate BETWEEN @FromDate AND @ToDate
  AND p.Volume > @Multiple * (SELECT AVG(CONVERT(decimal(25,2), q.Volume)) FROM dbo.DailyPrice AS q
                              WHERE q.DatasetId = p.DatasetId AND q.InstrumentId = p.InstrumentId)
ORDER BY p.Volume DESC;',
 N'[{"name":"DatasetId","label":"Tập dữ liệu","type":"dataset","default":"1"},{"name":"Multiple","label":"Bội số so với trung bình của chính mã","type":"decimal","default":"3"},{"name":"FromDate","label":"Từ ngày","type":"date","default":"2026-01-01"},{"name":"ToDate","label":"Đến ngày","type":"date","default":"2026-12-31"}]'),

('W04', N'Thay đổi thành phần VN30 giữa hai đợt công bố',
 N'Mã nào được thêm vào, loại khỏi hay vẫn thuộc VN30 giữa hai đợt công bố đã ghi.',
 N'FULL OUTER JOIN, hàm bảng, CASE, CTE',
 N'WITH Earlier AS (SELECT InstrumentId, Ticker FROM dbo.fn_IndexMembers(''VN30'', @EarlierDate)),
     Later   AS (SELECT InstrumentId, Ticker FROM dbo.fn_IndexMembers(''VN30'', @LaterDate))
SELECT COALESCE(l.Ticker, e.Ticker) AS Ticker,
       CASE WHEN e.InstrumentId IS NULL THEN N''Mới vào''
            WHEN l.InstrumentId IS NULL THEN N''Bị loại''
            ELSE N''Giữ nguyên'' END AS Change
FROM Earlier AS e
FULL OUTER JOIN Later AS l ON l.InstrumentId = e.InstrumentId
ORDER BY Change, Ticker;',
 N'[{"name":"EarlierDate","label":"Ngày trước","type":"date","default":"2026-01-31"},{"name":"LaterDate","label":"Ngày sau","type":"date","default":"2026-12-31"}]'),

('W05', N'Mã có đủ lịch sử và thanh khoản',
 N'Chỉ giữ các mã có nhóm dòng đạt số phiên tối thiểu và khối lượng trung bình tối thiểu.',
 N'GROUP BY, HAVING, COUNT, AVG, MIN, MAX',
 N'SELECT i.Ticker, COUNT(*) AS Sessions, MIN(p.TradeDate) AS FirstSession, MAX(p.TradeDate) AS LastSession,
       CONVERT(bigint, AVG(CONVERT(decimal(25,2), p.Volume))) AS AverageVolume
FROM dbo.DailyPrice AS p
INNER JOIN dbo.Instrument AS i ON i.InstrumentId = p.InstrumentId
WHERE p.DatasetId = @DatasetId
GROUP BY i.Ticker
HAVING COUNT(*) >= @MinSessions AND AVG(CONVERT(decimal(25,2), p.Volume)) >= @MinAverageVolume
ORDER BY AverageVolume DESC;',
 N'[{"name":"DatasetId","label":"Tập dữ liệu","type":"dataset","default":"1"},{"name":"MinSessions","label":"Số phiên tối thiểu","type":"int","default":"500"},{"name":"MinAverageVolume","label":"Khối lượng trung bình tối thiểu","type":"int","default":"5000000"}]'),

('W06', N'Phiên của sàn chưa có quan sát nào',
 N'Dựng lưới mã × phiên của sàn rồi giữ các tổ hợp chưa có dòng giá.',
 N'RIGHT JOIN, bảng dẫn xuất, CROSS APPLY, phản nối bằng IS NULL',
 N'SELECT g.Ticker, g.TradeDate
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
ORDER BY g.Ticker, g.TradeDate;',
 N'[{"name":"DatasetId","label":"Tập dữ liệu","type":"dataset","default":"1"},{"name":"FromDate","label":"Từ ngày","type":"date","default":"2023-01-01"},{"name":"ToDate","label":"Đến ngày","type":"date","default":"2026-12-31"}]'),

('W07', N'Phiên biến động giá mạnh nhất',
 N'Xếp hạng phiên theo mức thay đổi phần trăm tuyệt đối so với phiên đã lưu trước đó.',
 N'TOP (n), hàm cửa sổ LAG, hàm vô hướng, truy vấn con bảng',
 N'SELECT TOP (@TopN) i.Ticker, m.TradeDate, m.PreviousClose, m.ClosePrice,
       dbo.fn_ReturnPct(m.PreviousClose, m.ClosePrice) AS ReturnPct
FROM (
  SELECT InstrumentId, TradeDate, ClosePrice,
         LAG(ClosePrice) OVER (PARTITION BY InstrumentId ORDER BY TradeDate) AS PreviousClose
  FROM dbo.DailyPrice
  WHERE DatasetId = @DatasetId
) AS m
INNER JOIN dbo.Instrument AS i ON i.InstrumentId = m.InstrumentId
WHERE m.PreviousClose IS NOT NULL AND m.TradeDate BETWEEN @FromDate AND @ToDate
ORDER BY ABS(dbo.fn_ReturnPct(m.PreviousClose, m.ClosePrice)) DESC, i.Ticker;',
 N'[{"name":"DatasetId","label":"Tập dữ liệu","type":"dataset","default":"1"},{"name":"TopN","label":"Số dòng","type":"int","default":"20"},{"name":"FromDate","label":"Từ ngày","type":"date","default":"2026-01-01"},{"name":"ToDate","label":"Đến ngày","type":"date","default":"2026-12-31"}]'),

('W08', N'10% mã dẫn đầu theo giá trị giao dịch',
 N'Một phần mười số mã có giá trị giao dịch (đóng cửa × khối lượng) lớn nhất trong kỳ.',
 N'TOP PERCENT, SUM, GROUP BY, ORDER BY theo tổng hợp',
 N'SELECT TOP (10) PERCENT i.Ticker, COUNT(*) AS Sessions, SUM(p.Volume) AS TotalVolume,
       SUM(CONVERT(decimal(38,4), p.ClosePrice) * p.Volume) AS TradedValue
FROM dbo.DailyPrice AS p
INNER JOIN dbo.Instrument AS i ON i.InstrumentId = p.InstrumentId
WHERE p.DatasetId = @DatasetId AND p.TradeDate BETWEEN @FromDate AND @ToDate
GROUP BY i.Ticker
ORDER BY SUM(CONVERT(decimal(38,4), p.ClosePrice) * p.Volume) DESC;',
 N'[{"name":"DatasetId","label":"Tập dữ liệu","type":"dataset","default":"1"},{"name":"FromDate","label":"Từ ngày","type":"date","default":"2026-01-01"},{"name":"ToDate","label":"Đến ngày","type":"date","default":"2026-12-31"}]'),

('W09', N'Mã thuộc VN30 ở cả hai ngày',
 N'Các mã có mặt trong VN30 ở cả hai đợt công bố.',
 N'INTERSECT, hàm bảng',
 N'SELECT Ticker, CompanyNameEn FROM dbo.fn_IndexMembers(''VN30'', @EarlierDate)
INTERSECT
SELECT Ticker, CompanyNameEn FROM dbo.fn_IndexMembers(''VN30'', @LaterDate)
ORDER BY Ticker;',
 N'[{"name":"EarlierDate","label":"Ngày trước","type":"date","default":"2026-01-31"},{"name":"LaterDate","label":"Ngày sau","type":"date","default":"2026-12-31"}]'),

('W10', N'Mã rời khỏi VN30',
 N'Các mã có ở đợt trước nhưng không có ở đợt sau.',
 N'EXCEPT, hàm bảng',
 N'SELECT Ticker, CompanyNameEn FROM dbo.fn_IndexMembers(''VN30'', @EarlierDate)
EXCEPT
SELECT Ticker, CompanyNameEn FROM dbo.fn_IndexMembers(''VN30'', @LaterDate)
ORDER BY Ticker;',
 N'[{"name":"EarlierDate","label":"Ngày trước","type":"date","default":"2026-01-31"},{"name":"LaterDate","label":"Ngày sau","type":"date","default":"2026-12-31"}]'),

('W11', N'UNION và UNION ALL trên hai tập chỉ số',
 N'Đếm số dòng gộp VN30 và HNX30 khi có và không loại trùng.',
 N'UNION, UNION ALL, bảng dẫn xuất',
 N'SELECT N''UNION (loại dòng trùng)'' AS SetOperator, COUNT(*) AS ResultRows
FROM (SELECT Ticker FROM dbo.fn_IndexMembers(''VN30'', @EarlierDate)
      UNION
      SELECT Ticker FROM dbo.fn_IndexMembers(''VN30'', @LaterDate)) AS u
UNION ALL
SELECT N''UNION ALL (giữ mọi dòng)'', COUNT(*)
FROM (SELECT Ticker FROM dbo.fn_IndexMembers(''VN30'', @EarlierDate)
      UNION ALL
      SELECT Ticker FROM dbo.fn_IndexMembers(''VN30'', @LaterDate)) AS a;',
 N'[{"name":"EarlierDate","label":"Ngày trước","type":"date","default":"2026-01-31"},{"name":"LaterDate","label":"Ngày sau","type":"date","default":"2026-12-31"}]'),

('W12', N'Mã có giá đóng cửa gần nhất trong khoảng giá',
 N'Lọc giá đóng cửa mới nhất của từng mã nằm giữa hai mức giá (nghìn đồng).',
 N'View, BETWEEN, ORDER BY',
 N'SELECT Ticker, ExchangeCode AS Exchange, TradeDate, ClosePrice, ReturnPct, Volume
FROM dbo.vw_LatestPrice
WHERE DatasetId = @DatasetId AND ClosePrice BETWEEN @MinPrice AND @MaxPrice
ORDER BY ClosePrice DESC;',
 N'[{"name":"DatasetId","label":"Tập dữ liệu","type":"dataset","default":"1"},{"name":"MinPrice","label":"Giá đóng cửa thấp nhất","type":"decimal","default":"20"},{"name":"MaxPrice","label":"Giá đóng cửa cao nhất","type":"decimal","default":"50"}]'),

('W13', N'Hiệu suất ngành theo kỳ',
 N'Tỷ suất trung bình theo kỳ của từng ngành, chỉ với ngành có ít nhất hai mã.',
 N'Truy vấn con bảng, hàm bảng nội tuyến, GROUP BY, HAVING, AVG',
 N'SELECT p.Sector, COUNT(*) AS Instruments, CONVERT(decimal(19,4), AVG(r.PeriodReturnPct)) AS AverageReturnPct,
       CONVERT(decimal(19,4), MIN(r.PeriodReturnPct)) AS WeakestPct, CONVERT(decimal(19,4), MAX(r.PeriodReturnPct)) AS StrongestPct
FROM (SELECT InstrumentId, PeriodReturnPct FROM dbo.fn_PeriodStatistics(@DatasetId, @FromDate, @ToDate, NULL)) AS r
INNER JOIN dbo.vw_InstrumentProfile AS p ON p.InstrumentId = r.InstrumentId
GROUP BY p.Sector
HAVING COUNT(*) >= 2
ORDER BY AverageReturnPct DESC;',
 N'[{"name":"DatasetId","label":"Tập dữ liệu","type":"dataset","default":"1"},{"name":"FromDate","label":"Từ ngày","type":"date","default":"2026-01-01"},{"name":"ToDate","label":"Đến ngày","type":"date","default":"2026-12-31"}]'),

('W14', N'Mã có giá trị giao dịch trên mức trung bình',
 N'Các mã có giá trị giao dịch trong kỳ vượt mức trung bình toàn bộ mã, kèm thứ hạng.',
 N'CTE, truy vấn con vô hướng, hàm cửa sổ RANK',
 N'WITH Value AS (
  SELECT InstrumentId, ApproxTurnover AS TradedValue
  FROM dbo.fn_PeriodStatistics(@DatasetId, @FromDate, @ToDate, NULL)
)
SELECT RANK() OVER (ORDER BY v.TradedValue DESC) AS ValueRank, i.Ticker, v.TradedValue,
       (SELECT AVG(TradedValue) FROM Value) AS MarketAverage
FROM Value AS v
INNER JOIN dbo.Instrument AS i ON i.InstrumentId = v.InstrumentId
WHERE v.TradedValue > (SELECT AVG(TradedValue) FROM Value)
ORDER BY ValueRank;',
 N'[{"name":"DatasetId","label":"Tập dữ liệu","type":"dataset","default":"1"},{"name":"FromDate","label":"Từ ngày","type":"date","default":"2026-01-01"},{"name":"ToDate","label":"Đến ngày","type":"date","default":"2026-12-31"}]'),

('W15', N'Tỷ suất từng mã so với chỉ số của sàn',
 N'So tỷ suất theo kỳ của từng mã trên sàn với tỷ suất của chính chỉ số đó.',
 N'Truy vấn con vô hướng với TOP (1), CROSS JOIN, INNER JOIN',
 N'SELECT i.Ticker, s.PeriodReturnPct, x.IndexReturnPct, s.PeriodReturnPct - x.IndexReturnPct AS ExcessReturnPct
FROM dbo.fn_PeriodStatistics(@DatasetId, @FromDate, @ToDate, NULL) AS s
INNER JOIN dbo.Instrument AS i ON i.InstrumentId = s.InstrumentId
INNER JOIN dbo.MarketIndex AS m ON m.ExchangeId = i.ExchangeId AND m.IndexCode = @IndexCode
CROSS JOIN (SELECT dbo.fn_ReturnPct(
   (SELECT TOP (1) q.CloseValue FROM dbo.IndexPrice AS q INNER JOIN dbo.MarketIndex AS k ON k.IndexId = q.IndexId
     WHERE k.IndexCode = @IndexCode AND q.TradeDate BETWEEN @FromDate AND @ToDate ORDER BY q.TradeDate),
   (SELECT TOP (1) q.CloseValue FROM dbo.IndexPrice AS q INNER JOIN dbo.MarketIndex AS k ON k.IndexId = q.IndexId
     WHERE k.IndexCode = @IndexCode AND q.TradeDate BETWEEN @FromDate AND @ToDate ORDER BY q.TradeDate DESC)) AS IndexReturnPct) AS x
ORDER BY ExcessReturnPct DESC;',
 N'[{"name":"DatasetId","label":"Tập dữ liệu","type":"dataset","default":"1"},{"name":"IndexCode","label":"Chỉ số","type":"index","default":"VNINDEX"},{"name":"FromDate","label":"Từ ngày","type":"date","default":"2026-01-01"},{"name":"ToDate","label":"Đến ngày","type":"date","default":"2026-12-31"}]'),

('W16', N'Giá mở, cao, thấp, đóng và khối lượng theo tháng',
 N'Gộp các dòng theo ngày của một mã thành nến tháng.',
 N'CTE, FIRST_VALUE, GROUP BY, EOMONTH',
 N'WITH Daily AS (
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
ORDER BY MonthEnd DESC;',
 N'[{"name":"DatasetId","label":"Tập dữ liệu","type":"dataset","default":"1"},{"name":"Ticker","label":"Mã","type":"ticker","default":"FPT"}]');

COMMIT;
GO
