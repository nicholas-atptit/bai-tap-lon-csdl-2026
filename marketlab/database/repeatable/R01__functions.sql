/* MarketLab - user-defined functions (one scalar, four inline table-valued). */
SET QUOTED_IDENTIFIER ON; SET ANSI_NULLS ON;
GO
CREATE OR ALTER FUNCTION dbo.fn_ReturnPct(@StartPrice decimal(18,4), @EndPrice decimal(18,4))
RETURNS decimal(19,6)
WITH SCHEMABINDING
AS
BEGIN
  RETURN CASE WHEN @StartPrice IS NULL OR @EndPrice IS NULL OR @StartPrice <= 0 THEN NULL
              ELSE CONVERT(decimal(19,6), (@EndPrice - @StartPrice) / @StartPrice * 100.0) END;
END;
GO
CREATE OR ALTER FUNCTION dbo.fn_PriceHistory(@DatasetId int, @InstrumentId int, @FromDate date, @ToDate date)
RETURNS TABLE
AS
RETURN
  WITH h AS (
    SELECT TradeDate, OpenPrice, HighPrice, LowPrice, ClosePrice, Volume,
           LAG(ClosePrice) OVER (ORDER BY TradeDate) AS PreviousClose,
           AVG(ClosePrice) OVER (ORDER BY TradeDate ROWS BETWEEN 19 PRECEDING AND CURRENT ROW) AS MovingAverage20,
           COUNT(*)        OVER (ORDER BY TradeDate ROWS BETWEEN 19 PRECEDING AND CURRENT ROW) AS AveragedSessions
    FROM dbo.DailyPrice
    WHERE DatasetId = @DatasetId AND InstrumentId = @InstrumentId
  )
  SELECT TradeDate, OpenPrice, HighPrice, LowPrice, ClosePrice, Volume, PreviousClose,
         ClosePrice - PreviousClose AS PriceChange,
         dbo.fn_ReturnPct(PreviousClose, ClosePrice) AS ReturnPct,
         CASE WHEN AveragedSessions = 20 THEN CONVERT(decimal(18,4), MovingAverage20) END AS MovingAverage20
  FROM h
  WHERE (@FromDate IS NULL OR TradeDate >= @FromDate) AND (@ToDate IS NULL OR TradeDate <= @ToDate);
GO
CREATE OR ALTER FUNCTION dbo.fn_PeriodStatistics(@DatasetId int, @FromDate date, @ToDate date, @InstrumentId int)   -- NULL = every instrument
RETURNS TABLE
AS
RETURN
  WITH w AS (
    SELECT InstrumentId, TradeDate, HighPrice, LowPrice, ClosePrice, Volume,
           LAG(ClosePrice) OVER (PARTITION BY InstrumentId ORDER BY TradeDate) AS PreviousClose,
           FIRST_VALUE(ClosePrice) OVER (PARTITION BY InstrumentId ORDER BY TradeDate) AS FirstClose,
           FIRST_VALUE(ClosePrice) OVER (PARTITION BY InstrumentId ORDER BY TradeDate DESC) AS LastClose
    FROM dbo.DailyPrice
    WHERE DatasetId = @DatasetId AND TradeDate >= ISNULL(@FromDate, '19000101') AND TradeDate <= ISNULL(@ToDate, '99991231')
      AND (@InstrumentId IS NULL OR InstrumentId = @InstrumentId)
  )
  SELECT InstrumentId,
         COUNT(*) AS Sessions,
         MIN(TradeDate) AS FirstDate,
         MAX(TradeDate) AS LastDate,
         MIN(FirstClose) AS FirstClose,
         MIN(LastClose) AS LastClose,
         dbo.fn_ReturnPct(MIN(FirstClose), MIN(LastClose)) AS PeriodReturnPct,
         MAX(HighPrice) AS PeriodHigh,
         MIN(LowPrice) AS PeriodLow,
         AVG(CONVERT(decimal(25,2), Volume)) AS AverageVolume,
         SUM(CONVERT(decimal(38,4), ClosePrice) * Volume) AS ApproxTurnover,
         CONVERT(decimal(19,6), STDEV(CONVERT(float, (ClosePrice - PreviousClose) / PreviousClose * 100))) AS DailyVolatilityPct
  FROM w
  GROUP BY InstrumentId;
GO
CREATE OR ALTER FUNCTION dbo.fn_IndexMembers(@IndexCode varchar(10), @AsOfDate date)
RETURNS TABLE
AS
RETURN
  SELECT i.InstrumentId, i.Ticker, i.CompanyNameEn, s.AsOfDate, src.SourceCode
  FROM dbo.IndexSnapshot s
  JOIN dbo.MarketIndex x ON x.IndexId = s.IndexId
  JOIN dbo.DataSource src ON src.SourceId = s.SourceId
  JOIN dbo.IndexSnapshotMember m ON m.SnapshotId = s.SnapshotId
  JOIN dbo.Instrument i ON i.InstrumentId = m.InstrumentId
  WHERE x.IndexCode = @IndexCode
    AND s.SnapshotId = (SELECT TOP (1) p.SnapshotId FROM dbo.IndexSnapshot p
                        WHERE p.IndexId = x.IndexId AND p.AsOfDate <= @AsOfDate
                        ORDER BY p.AsOfDate DESC, p.SnapshotId DESC);
GO
/* The single definition of the import rules: the preview and the load both read this function,
   so what the user sees before confirming is exactly what is written.
   Disposition: INSERT (new row), DUPLICATE (identical to a stored row or an earlier line),
   FLAG (provider restated a stored price; recorded for review), REJECT (with ReasonCode). */
CREATE OR ALTER FUNCTION dbo.fn_ClassifyImport(@DatasetId int, @StageKey uniqueidentifier)
RETURNS TABLE
AS
RETURN
  WITH parsed AS (
    SELECT g.RowNumber, i.InstrumentId, i.ExchangeId,
           TRY_CONVERT(date, LTRIM(RTRIM(g.TradeDate)), 23) AS TradeDate,
           TRY_CONVERT(decimal(18,4), g.OpenPrice)  AS OpenPrice,
           TRY_CONVERT(decimal(18,4), g.HighPrice)  AS HighPrice,
           TRY_CONVERT(decimal(18,4), g.LowPrice)   AS LowPrice,
           TRY_CONVERT(decimal(18,4), g.ClosePrice) AS ClosePrice,
           TRY_CONVERT(bigint, g.Volume) AS Volume,
           LEFT(CONCAT(g.Ticker, ',', g.TradeDate, ',', g.OpenPrice, ',', g.HighPrice, ',', g.LowPrice, ',', g.ClosePrice, ',', g.Volume), 500) AS RawRecord
    FROM stg.PriceImport g
    LEFT JOIN dbo.Instrument i ON i.Ticker = UPPER(LTRIM(RTRIM(g.Ticker)))
         AND i.InstrumentId = (SELECT MIN(x.InstrumentId) FROM dbo.Instrument x WHERE x.Ticker = i.Ticker)
    WHERE g.StageKey = @StageKey
  ),
  checked AS (
    SELECT p.*,
      CASE
        WHEN p.InstrumentId IS NULL THEN 'UNKNOWN_TICKER'
        WHEN p.TradeDate IS NULL THEN 'BAD_DATE'
        WHEN p.OpenPrice IS NULL OR p.HighPrice IS NULL OR p.LowPrice IS NULL OR p.ClosePrice IS NULL OR p.Volume IS NULL THEN 'BAD_NUMBER'
        WHEN p.Volume < 0 THEN 'NEGATIVE_VOLUME'
        WHEN p.LowPrice <= 0 OR p.HighPrice < p.OpenPrice OR p.HighPrice < p.ClosePrice OR p.LowPrice > p.OpenPrice OR p.LowPrice > p.ClosePrice THEN 'OHLC_INVALID'
        WHEN NOT EXISTS (SELECT 1 FROM dbo.TradingSession t WHERE t.ExchangeId = p.ExchangeId AND t.TradeDate = p.TradeDate) THEN 'NOT_TRADING_DAY'
      END AS RuleCode
    FROM parsed p
  ),
  keyed AS (
    SELECT c.*,
      ROW_NUMBER() OVER (PARTITION BY CASE WHEN RuleCode IS NULL THEN InstrumentId ELSE -RowNumber END, TradeDate ORDER BY RowNumber) AS Occurrence,
      MIN(CONCAT(OpenPrice, '|', HighPrice, '|', LowPrice, '|', ClosePrice, '|', Volume))
          OVER (PARTITION BY CASE WHEN RuleCode IS NULL THEN InstrumentId ELSE -RowNumber END, TradeDate) AS MinValues,
      MAX(CONCAT(OpenPrice, '|', HighPrice, '|', LowPrice, '|', ClosePrice, '|', Volume))
          OVER (PARTITION BY CASE WHEN RuleCode IS NULL THEN InstrumentId ELSE -RowNumber END, TradeDate) AS MaxValues
    FROM checked c
  ),
  compared AS (
    SELECT k.*, e.InstrumentId AS StoredInstrumentId,
      CASE WHEN e.OpenPrice = k.OpenPrice AND e.HighPrice = k.HighPrice AND e.LowPrice = k.LowPrice
                AND e.ClosePrice = k.ClosePrice AND e.Volume = k.Volume THEN 1 ELSE 0 END AS SameAsStored,
      s.SourceKind
    FROM keyed k
    CROSS JOIN (SELECT src.SourceKind FROM dbo.Dataset d JOIN dbo.DataSource src ON src.SourceId = d.SourceId WHERE d.DatasetId = @DatasetId) s
    LEFT JOIN dbo.DailyPrice e ON k.RuleCode IS NULL AND e.DatasetId = @DatasetId AND e.InstrumentId = k.InstrumentId AND e.TradeDate = k.TradeDate
  )
  SELECT RowNumber, InstrumentId, TradeDate, OpenPrice, HighPrice, LowPrice, ClosePrice, Volume, RawRecord,
    CASE
      WHEN RuleCode IS NOT NULL THEN RuleCode
      WHEN MinValues <> MaxValues THEN 'CONFLICT_IN_FILE'
      WHEN StoredInstrumentId IS NOT NULL AND SameAsStored = 0 AND SourceKind = 'USER_UPLOAD' THEN 'CONFLICT_EXISTING'
    END AS ReasonCode,
    CASE
      WHEN RuleCode IS NOT NULL OR MinValues <> MaxValues THEN 'REJECT'
      WHEN Occurrence > 1 THEN 'DUPLICATE'
      WHEN StoredInstrumentId IS NULL THEN 'INSERT'
      WHEN SameAsStored = 1 THEN 'DUPLICATE'
      WHEN SourceKind = 'USER_UPLOAD' THEN 'REJECT'
      ELSE 'FLAG'
    END AS Disposition
  FROM compared;
GO
