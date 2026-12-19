/* MarketLab - stored procedures. Error numbers 51001-51099 are business errors the application may show. */
SET QUOTED_IDENTIFIER ON; SET ANSI_NULLS ON;
GO
/* Transactional import of staged rows. One application lock per dataset serialises concurrent imports,
   so two sessions can never both decide that the same row is new. */
CREATE OR ALTER PROCEDURE dbo.usp_ImportDailyPrices
  @DatasetId     int,
  @StageKey      uniqueidentifier,
  @Channel       varchar(16),
  @SourceLabel   nvarchar(200),
  @ContentSha256 char(64),
  @OnReject      varchar(5) = 'ABORT'
AS
BEGIN
  SET NOCOUNT ON; SET XACT_ABORT ON;
  DECLARE @SourceKind varchar(20), @BatchId int, @Received int, @Accepted int = 0, @Duplicate int, @Flagged int, @Rejected int;
  DECLARE @Lock nvarchar(60) = CONCAT(N'MarketLab.Import.', @DatasetId), @LockResult int;

  SELECT @SourceKind = s.SourceKind FROM dbo.Dataset d JOIN dbo.DataSource s ON s.SourceId = d.SourceId WHERE d.DatasetId = @DatasetId;
  IF @SourceKind IS NULL THROW 51001, 'Không tìm thấy tập dữ liệu.', 1;
  IF @OnReject NOT IN ('ABORT', 'SKIP') THROW 51002, 'OnReject phải là ABORT hoặc SKIP.', 1;
  IF NOT ((@Channel = 'FILE_UPLOAD' AND @SourceKind = 'USER_UPLOAD') OR (@Channel = 'PROVIDER_SYNC' AND @SourceKind = 'PROVIDER'))
    THROW 51004, 'Tệp tải lên đi vào tập dữ liệu người dùng; dữ liệu nhà cung cấp đi vào tập dữ liệu nhà cung cấp.', 1;

  BEGIN TRY
    BEGIN TRANSACTION;

    EXEC @LockResult = sys.sp_getapplock @Resource = @Lock, @LockMode = 'Exclusive', @LockOwner = 'Transaction', @LockTimeout = 30000;
    IF @LockResult < 0 THROW 51007, 'Một lượt nhập khác vào tập dữ liệu này đang chạy. Hãy thử lại sau ít phút.', 1;

    SELECT @Received = COUNT(*) FROM stg.PriceImport WHERE StageKey = @StageKey;
    IF @Received = 0 THROW 51003, 'Không có dòng chờ nào cho lượt nhập này (có thể đã được xác nhận).', 1;
    IF @Channel = 'FILE_UPLOAD' AND EXISTS (SELECT 1 FROM ops.ImportBatch
         WHERE DatasetId = @DatasetId AND ContentSha256 = @ContentSha256 AND Status = 'LOADED' AND Channel = 'FILE_UPLOAD')
      THROW 51005, 'Tệp này đã được nhập trước đó.', 1;

    SELECT * INTO #c FROM dbo.fn_ClassifyImport(@DatasetId, @StageKey);
    SELECT @Duplicate = SUM(CASE WHEN Disposition = 'DUPLICATE' THEN 1 ELSE 0 END),
           @Flagged   = SUM(CASE WHEN Disposition = 'FLAG' THEN 1 ELSE 0 END),
           @Rejected  = SUM(CASE WHEN Disposition = 'REJECT' THEN 1 ELSE 0 END)
    FROM #c;

    IF @OnReject = 'ABORT' AND @Rejected > 0
    BEGIN
      INSERT ops.ImportBatch(DatasetId, Channel, SourceLabel, ContentSha256, RowsReceived, RowsDuplicate, RowsRejected, Status, FailureReason)
      VALUES (@DatasetId, @Channel, @SourceLabel, @ContentSha256, @Received, @Duplicate, @Rejected, 'FAILED',
              CONCAT(@Rejected, N' dòng bị từ chối; không nạp dòng nào (ABORT).'));
    END
    ELSE
    BEGIN
      INSERT ops.ImportBatch(DatasetId, Channel, SourceLabel, ContentSha256, Status)
      VALUES (@DatasetId, @Channel, @SourceLabel, @ContentSha256, 'LOADED');
    END;
    SET @BatchId = SCOPE_IDENTITY();

    INSERT ops.ImportReject(BatchId, RowNumber, ReasonCode, ReasonDetail, RawRecord)
    SELECT @BatchId, RowNumber, ReasonCode,
           CASE ReasonCode WHEN 'UNKNOWN_TICKER' THEN N'Mã không nằm trong danh mục đang theo dõi.'
                           WHEN 'BAD_DATE' THEN N'Ngày phải viết theo dạng YYYY-MM-DD.'
                           WHEN 'BAD_NUMBER' THEN N'Giá hoặc khối lượng bị thiếu hay không phải số.'
                           WHEN 'NEGATIVE_VOLUME' THEN N'Khối lượng không được âm.'
                           WHEN 'OHLC_INVALID' THEN N'Cần 0 < Thấp ≤ Mở, Đóng ≤ Cao.'
                           WHEN 'NOT_TRADING_DAY' THEN N'Ngày này không phải phiên giao dịch của sàn của mã.'
                           WHEN 'CONFLICT_IN_FILE' THEN N'Các dòng cùng mã và ngày trong tệp mâu thuẫn nhau.'
                           WHEN 'CONFLICT_EXISTING' THEN N'Khác với dòng đã lưu; dữ liệu đã lưu không bị ghi đè.' END,
           RawRecord
    FROM #c WHERE Disposition = 'REJECT';

    IF @OnReject = 'SKIP' OR @Rejected = 0
    BEGIN
      INSERT dbo.DailyPrice(DatasetId, InstrumentId, TradeDate, OpenPrice, HighPrice, LowPrice, ClosePrice, Volume, BatchId)
      SELECT @DatasetId, InstrumentId, TradeDate, OpenPrice, HighPrice, LowPrice, ClosePrice, Volume, @BatchId
      FROM #c WHERE Disposition = 'INSERT';
      SET @Accepted = @@ROWCOUNT;

      -- A provider restatement never overwrites history silently: it is queued for review.
      UPDATE r SET NewOpen = c.OpenPrice, NewHigh = c.HighPrice, NewLow = c.LowPrice, NewClose = c.ClosePrice, NewVolume = c.Volume
      FROM ops.PriceRevision r
      JOIN #c c ON c.Disposition = 'FLAG' AND c.InstrumentId = r.InstrumentId AND c.TradeDate = r.TradeDate
      WHERE r.DatasetId = @DatasetId AND r.Status = 'PENDING';

      INSERT ops.PriceRevision(DatasetId, InstrumentId, TradeDate, OldOpen, OldHigh, OldLow, OldClose, OldVolume,
                               NewOpen, NewHigh, NewLow, NewClose, NewVolume)
      SELECT @DatasetId, c.InstrumentId, c.TradeDate, p.OpenPrice, p.HighPrice, p.LowPrice, p.ClosePrice, p.Volume,
             c.OpenPrice, c.HighPrice, c.LowPrice, c.ClosePrice, c.Volume
      FROM #c c
      JOIN dbo.DailyPrice p ON p.DatasetId = @DatasetId AND p.InstrumentId = c.InstrumentId AND p.TradeDate = c.TradeDate
      WHERE c.Disposition = 'FLAG'
        AND NOT EXISTS (SELECT 1 FROM ops.PriceRevision r WHERE r.DatasetId = @DatasetId AND r.InstrumentId = c.InstrumentId
                        AND r.TradeDate = c.TradeDate AND r.Status = 'PENDING');

      UPDATE ops.ImportBatch
      SET RowsReceived = @Received, RowsAccepted = @Accepted, RowsDuplicate = @Duplicate, RowsFlagged = @Flagged, RowsRejected = @Rejected
      WHERE BatchId = @BatchId;
    END;

    DELETE FROM stg.PriceImport WHERE StageKey = @StageKey;
    COMMIT TRANSACTION;
  END TRY
  BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    THROW;
  END CATCH;

  SELECT BatchId, Status, RowsReceived, RowsAccepted, RowsDuplicate, RowsFlagged, RowsRejected, FailureReason
  FROM ops.ImportBatch WHERE BatchId = @BatchId;
END;
GO
CREATE OR ALTER PROCEDURE dbo.usp_GetInstrumentSummary
  @DatasetId int, @Ticker varchar(10)
AS
BEGIN
  SET NOCOUNT ON;
  DECLARE @InstrumentId int = (SELECT TOP (1) InstrumentId FROM dbo.Instrument WHERE Ticker = @Ticker ORDER BY InstrumentId);
  IF @InstrumentId IS NULL THROW 51010, 'Không tìm thấy mã chứng khoán.', 1;

  SELECT * FROM dbo.vw_InstrumentProfile WHERE InstrumentId = @InstrumentId;

  SELECT w.PeriodName, s.Sessions, s.FirstDate, s.LastDate, s.FirstClose, s.LastClose, s.PeriodReturnPct,
         s.PeriodHigh, s.PeriodLow, s.AverageVolume, s.DailyVolatilityPct
  FROM (SELECT MAX(TradeDate) AS LastDate FROM dbo.DailyPrice WHERE DatasetId = @DatasetId AND InstrumentId = @InstrumentId) m
  CROSS APPLY (VALUES (N'1 tháng', DATEADD(month, -1, m.LastDate), 1), (N'3 tháng', DATEADD(month, -3, m.LastDate), 2),
                      (N'1 năm', DATEADD(year, -1, m.LastDate), 3), (N'Toàn bộ', CONVERT(date, '19000101'), 4)) w(PeriodName, FromDate, SortOrder)
  CROSS APPLY dbo.fn_PeriodStatistics(@DatasetId, w.FromDate, m.LastDate, @InstrumentId) s
  ORDER BY w.SortOrder
  OPTION (RECOMPILE);   -- optimise for the actual instrument, not for the NULL branch of the filter

  SELECT IndexCode, AsOfDate, SourceCode FROM dbo.vw_IndexConstituents WHERE InstrumentId = @InstrumentId ORDER BY IndexCode, AsOfDate;
END;
GO
/* Compares 2-5 instruments on the sessions they ALL traded, so no series is interpolated. */
CREATE OR ALTER PROCEDURE dbo.usp_CompareInstruments
  @DatasetId int, @Tickers varchar(100), @FromDate date = NULL, @ToDate date = NULL
AS
BEGIN
  SET NOCOUNT ON;
  IF @FromDate > @ToDate THROW 51012, 'Ngày bắt đầu lớn hơn ngày kết thúc.', 1;
  CREATE TABLE #t(InstrumentId int NOT NULL PRIMARY KEY, Ticker varchar(10) NOT NULL);
  DECLARE @Requested int = (SELECT COUNT(DISTINCT UPPER(LTRIM(RTRIM(value)))) FROM STRING_SPLIT(@Tickers, ',') WHERE LTRIM(RTRIM(value)) <> '');
  IF @Requested NOT BETWEEN 2 AND 5 THROW 51013, 'Hãy chọn từ hai đến năm mã khác nhau.', 1;
  INSERT #t(InstrumentId, Ticker)
  SELECT MIN(i.InstrumentId), i.Ticker FROM dbo.Instrument i
  WHERE i.Ticker IN (SELECT UPPER(LTRIM(RTRIM(value))) FROM STRING_SPLIT(@Tickers, ','))
  GROUP BY i.Ticker;
  IF (SELECT COUNT(*) FROM #t) <> @Requested THROW 51010, 'Không tìm thấy mã chứng khoán.', 1;

  SELECT p.TradeDate INTO #common
  FROM dbo.DailyPrice p JOIN #t t ON t.InstrumentId = p.InstrumentId
  WHERE p.DatasetId = @DatasetId AND p.TradeDate >= ISNULL(@FromDate, '19000101') AND p.TradeDate <= ISNULL(@ToDate, '99991231')
  GROUP BY p.TradeDate
  HAVING COUNT(*) = @Requested;
  IF NOT EXISTS (SELECT 1 FROM #common) THROW 51014, 'Các mã đã chọn không có phiên chung nào trong khoảng này.', 1;

  SELECT t.Ticker, p.TradeDate, p.ClosePrice, p.Volume,
         LAG(p.ClosePrice) OVER (PARTITION BY t.Ticker ORDER BY p.TradeDate) AS PreviousClose,
         FIRST_VALUE(p.ClosePrice) OVER (PARTITION BY t.Ticker ORDER BY p.TradeDate) AS BaseClose
  INTO #s
  FROM dbo.DailyPrice p
  JOIN #t t ON t.InstrumentId = p.InstrumentId
  JOIN #common c ON c.TradeDate = p.TradeDate
  WHERE p.DatasetId = @DatasetId;

  SELECT Ticker, COUNT(*) AS CommonSessions, MIN(TradeDate) AS FirstDate, MAX(TradeDate) AS LastDate,
         MIN(BaseClose) AS FirstClose,
         (SELECT x.ClosePrice FROM #s x WHERE x.Ticker = s.Ticker AND x.TradeDate = (SELECT MAX(TradeDate) FROM #common)) AS LastClose,
         dbo.fn_ReturnPct(MIN(BaseClose), (SELECT x.ClosePrice FROM #s x WHERE x.Ticker = s.Ticker AND x.TradeDate = (SELECT MAX(TradeDate) FROM #common))) AS PeriodReturnPct,
         CONVERT(decimal(19,6), STDEV(CONVERT(float, (ClosePrice - PreviousClose) / PreviousClose * 100))) AS DailyVolatilityPct,
         AVG(CONVERT(decimal(25,2), Volume)) AS AverageVolume
  FROM #s s GROUP BY Ticker ORDER BY Ticker;

  SELECT Ticker, TradeDate, ClosePrice, CONVERT(decimal(19,4), ClosePrice / BaseClose * 100) AS IndexedTo100
  FROM #s ORDER BY Ticker, TradeDate;
END;
GO
/* Opens a synchronization job. A job left RUNNING by a crashed process is closed first, and the filtered
   unique index UX_SyncJob_Running guarantees that only one job per dataset can be running. */
CREATE OR ALTER PROCEDURE ops.usp_StartSyncJob
  @DatasetId int, @Mode varchar(12), @RequestedFrom date, @RequestedTo date, @StaleMinutes int = 30
AS
BEGIN
  SET NOCOUNT ON; SET XACT_ABORT ON;
  DECLARE @JobId int;
  BEGIN TRY
    BEGIN TRANSACTION;
    UPDATE ops.SyncJob
    SET Status = 'FAILED', FinishedAt = SYSUTCDATETIME(), ErrorMessage = N'Bị ngắt: tiến trình dừng trước khi lượt đồng bộ hoàn tất.'
    WHERE DatasetId = @DatasetId AND Status = 'RUNNING' AND StartedAt <= DATEADD(minute, -@StaleMinutes, SYSUTCDATETIME());
    IF EXISTS (SELECT 1 FROM ops.SyncJob WITH (UPDLOCK, HOLDLOCK) WHERE DatasetId = @DatasetId AND Status = 'RUNNING')
      THROW 51020, 'Tập dữ liệu này đang có một lượt đồng bộ chạy.', 1;
    INSERT ops.SyncJob(DatasetId, Mode, RequestedFrom, RequestedTo) VALUES (@DatasetId, @Mode, @RequestedFrom, @RequestedTo);
    SET @JobId = SCOPE_IDENTITY();
    COMMIT TRANSACTION;
  END TRY
  BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    THROW;
  END CATCH;
  SELECT @JobId AS JobId;
END;
GO
CREATE OR ALTER PROCEDURE ops.usp_FinishSyncJob
  @JobId int, @BatchId int = NULL, @ErrorMessage nvarchar(1000) = NULL
AS
BEGIN
  SET NOCOUNT ON; SET XACT_ABORT ON;
  DECLARE @Items int, @Failed int, @Rejected int;
  SELECT @Items = COUNT(*), @Failed = SUM(CASE WHEN Status = 'FAILED' THEN 1 ELSE 0 END), @Rejected = SUM(RowsRejected)
  FROM ops.SyncJobItem WHERE JobId = @JobId;

  UPDATE ops.SyncJob
  SET Status = CASE WHEN @ErrorMessage IS NOT NULL OR @Items = 0 OR @Failed = @Items THEN 'FAILED'
                    WHEN @Failed > 0 OR @Rejected > 0 THEN 'PARTIAL'
                    ELSE 'SUCCEEDED' END,
      FinishedAt = SYSUTCDATETIME(), BatchId = @BatchId, ErrorMessage = @ErrorMessage
  WHERE JobId = @JobId AND Status = 'RUNNING';
  IF @@ROWCOUNT = 0 THROW 51021, 'Lượt đồng bộ không ở trạng thái đang chạy.', 1;

  SELECT * FROM dbo.vw_SyncJobSummary WHERE JobId = @JobId;
END;
GO
/* Applies or dismisses a provider restatement: price and review record change together or not at all. */
CREATE OR ALTER PROCEDURE ops.usp_ResolvePriceRevision
  @RevisionId int, @Action varchar(10)
AS
BEGIN
  SET NOCOUNT ON; SET XACT_ABORT ON;
  IF @Action NOT IN ('APPLIED', 'DISMISSED') THROW 51030, 'Hành động phải là APPLIED hoặc DISMISSED.', 1;
  BEGIN TRY
    BEGIN TRANSACTION;
    IF NOT EXISTS (SELECT 1 FROM ops.PriceRevision WITH (UPDLOCK, HOLDLOCK) WHERE RevisionId = @RevisionId AND Status = 'PENDING')
      THROW 51031, 'Bản điều chỉnh không tồn tại hoặc đã được xử lý.', 1;
    IF @Action = 'APPLIED'
      UPDATE p SET OpenPrice = r.NewOpen, HighPrice = r.NewHigh, LowPrice = r.NewLow, ClosePrice = r.NewClose, Volume = r.NewVolume
      FROM dbo.DailyPrice p
      JOIN ops.PriceRevision r ON r.DatasetId = p.DatasetId AND r.InstrumentId = p.InstrumentId AND r.TradeDate = p.TradeDate
      WHERE r.RevisionId = @RevisionId;
    UPDATE ops.PriceRevision SET Status = @Action, ResolvedAt = SYSUTCDATETIME(), ResolvedBy = ORIGINAL_LOGIN() WHERE RevisionId = @RevisionId;
    COMMIT TRANSACTION;
  END TRY
  BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    THROW;
  END CATCH;
  SELECT * FROM ops.PriceRevision WHERE RevisionId = @RevisionId;
END;
GO
/* Set-based upsert of provider reference data (industries, instruments, index snapshots) in one transaction. */
CREATE OR ALTER PROCEDURE ops.usp_LoadReferenceData
  @Json nvarchar(max)
AS
BEGIN
  SET NOCOUNT ON; SET XACT_ABORT ON;
  IF ISJSON(@Json) <> 1 THROW 51040, 'Dữ liệu danh mục không phải JSON hợp lệ.', 1;
  BEGIN TRY
    BEGIN TRANSACTION;

    SELECT * INTO #industry FROM OPENJSON(@Json, '$.industries')
      WITH (code char(4), nameEn nvarchar(100), nameVi nvarchar(100), parent char(4));
    UPDATE i SET NameEn = s.nameEn, NameVi = s.nameVi FROM dbo.Industry i JOIN #industry s ON s.code = i.IcbCode;
    INSERT dbo.Industry(IcbCode, NameEn, NameVi)
    SELECT s.code, s.nameEn, s.nameVi FROM #industry s WHERE NOT EXISTS (SELECT 1 FROM dbo.Industry i WHERE i.IcbCode = s.code);
    UPDATE c SET ParentIndustryId = p.IndustryId
    FROM dbo.Industry c JOIN #industry s ON s.code = c.IcbCode LEFT JOIN dbo.Industry p ON p.IcbCode = s.parent;

    SELECT * INTO #instrument FROM OPENJSON(@Json, '$.instruments')
      WITH (exchange varchar(10), ticker varchar(10), nameVi nvarchar(200), nameEn nvarchar(200), shortName nvarchar(100),
            isin char(12), listed date, industry char(4));
    MERGE dbo.Instrument WITH (HOLDLOCK) AS t
    USING (SELECT e.ExchangeId, s.ticker, s.nameVi, s.nameEn, s.shortName, s.isin, s.listed, n.IndustryId
           FROM #instrument s
           JOIN dbo.Exchange e ON e.ExchangeCode = s.exchange
           LEFT JOIN dbo.Industry n ON n.IcbCode = s.industry) AS s
    ON t.ExchangeId = s.ExchangeId AND t.Ticker = s.ticker
    WHEN MATCHED THEN UPDATE SET CompanyNameVi = s.nameVi, CompanyNameEn = s.nameEn, ShortName = s.shortName,
                                 Isin = s.isin, ListedDate = s.listed, IndustryId = s.IndustryId
    WHEN NOT MATCHED THEN INSERT (ExchangeId, Ticker, CompanyNameVi, CompanyNameEn, ShortName, Isin, ListedDate, IndustryId)
                          VALUES (s.ExchangeId, s.ticker, s.nameVi, s.nameEn, s.shortName, s.isin, s.listed, s.IndustryId);

    -- A snapshot is immutable once recorded: a new date creates a new snapshot.
    SELECT * INTO #snapshot FROM OPENJSON(@Json, '$.snapshots')
      WITH (indexCode varchar(10), asOf date, source varchar(20), note nvarchar(500), tickers nvarchar(max) AS JSON);
    DECLARE @New TABLE(SnapshotId int, IndexId int, AsOfDate date, SourceId int);
    INSERT dbo.IndexSnapshot(IndexId, AsOfDate, SourceId, EvidenceNote)
    OUTPUT inserted.SnapshotId, inserted.IndexId, inserted.AsOfDate, inserted.SourceId INTO @New
    SELECT x.IndexId, s.asOf, d.SourceId, s.note
    FROM #snapshot s
    JOIN dbo.MarketIndex x ON x.IndexCode = s.indexCode
    JOIN dbo.DataSource d ON d.SourceCode = s.source
    WHERE NOT EXISTS (SELECT 1 FROM dbo.IndexSnapshot o WHERE o.IndexId = x.IndexId AND o.AsOfDate = s.asOf AND o.SourceId = d.SourceId);
    INSERT dbo.IndexSnapshotMember(SnapshotId, InstrumentId)
    SELECT n.SnapshotId, i.InstrumentId
    FROM @New n
    JOIN dbo.MarketIndex x ON x.IndexId = n.IndexId
    JOIN dbo.DataSource d ON d.SourceId = n.SourceId
    JOIN #snapshot s ON s.indexCode = x.IndexCode AND s.source = d.SourceCode AND s.asOf = n.AsOfDate
    CROSS APPLY OPENJSON(s.tickers) m
    JOIN dbo.Instrument i ON i.ExchangeId = x.ExchangeId AND i.Ticker = m.value;

    COMMIT TRANSACTION;
  END TRY
  BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    THROW;
  END CATCH;
  SELECT (SELECT COUNT(*) FROM dbo.Industry) AS Industries, (SELECT COUNT(*) FROM dbo.Instrument) AS Instruments,
         (SELECT COUNT(*) FROM dbo.IndexSnapshot) AS Snapshots, (SELECT COUNT(*) FROM dbo.IndexSnapshotMember) AS Members;
END;
GO
/* Instrument management: an untracked instrument keeps its history but is no longer synchronized. */
CREATE OR ALTER PROCEDURE ops.usp_SetInstrumentTracking
  @Ticker varchar(10), @IsTracked bit
AS
BEGIN
  SET NOCOUNT ON; SET XACT_ABORT ON;
  IF @IsTracked IS NULL THROW 51041, 'Cần nêu rõ mã có được theo dõi hay không.', 1;
  UPDATE dbo.Instrument SET IsTracked = @IsTracked WHERE Ticker = @Ticker;
  IF @@ROWCOUNT = 0 THROW 51010, 'Không tìm thấy mã chứng khoán.', 1;
  SELECT Ticker, IsTracked FROM dbo.Instrument WHERE Ticker = @Ticker;
END;
GO
/* Adds newly observed sessions and index bars. Stored index bars are refreshed only for the same date. */
CREATE OR ALTER PROCEDURE ops.usp_LoadMarketSeries
  @Json nvarchar(max)
AS
BEGIN
  SET NOCOUNT ON; SET XACT_ABORT ON;
  IF ISJSON(@Json) <> 1 THROW 51040, 'Dữ liệu chuỗi giá không phải JSON hợp lệ.', 1;
  DECLARE @SourceId int = (SELECT SourceId FROM dbo.DataSource WHERE SourceCode = 'DNSE');
  BEGIN TRY
    BEGIN TRANSACTION;
    INSERT dbo.TradingSession(ExchangeId, TradeDate, SourceId)
    SELECT e.ExchangeId, s.d, @SourceId
    FROM OPENJSON(@Json, '$.sessions') WITH (exchange varchar(10), d date) s
    JOIN dbo.Exchange e ON e.ExchangeCode = s.exchange
    WHERE NOT EXISTS (SELECT 1 FROM dbo.TradingSession t WHERE t.ExchangeId = e.ExchangeId AND t.TradeDate = s.d)
    GROUP BY e.ExchangeId, s.d;

    SELECT x.IndexId, s.d, s.o, s.h, s.l, s.c, s.v INTO #bar
    FROM OPENJSON(@Json, '$.indexBars') WITH (code varchar(10), d date, o decimal(18,4), h decimal(18,4), l decimal(18,4), c decimal(18,4), v bigint) s
    JOIN dbo.MarketIndex x ON x.IndexCode = s.code;
    UPDATE p SET OpenValue = b.o, HighValue = b.h, LowValue = b.l, CloseValue = b.c, Volume = b.v
    FROM dbo.IndexPrice p JOIN #bar b ON b.IndexId = p.IndexId AND b.d = p.TradeDate;
    INSERT dbo.IndexPrice(IndexId, TradeDate, OpenValue, HighValue, LowValue, CloseValue, Volume)
    SELECT b.IndexId, b.d, b.o, b.h, b.l, b.c, b.v FROM #bar b
    WHERE NOT EXISTS (SELECT 1 FROM dbo.IndexPrice p WHERE p.IndexId = b.IndexId AND p.TradeDate = b.d);
    COMMIT TRANSACTION;
  END TRY
  BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    THROW;
  END CATCH;
END;
GO
/* Teaching procedure for COMMIT, ROLLBACK and error handling. It writes only to app.TransactionDemo. */
CREATE OR ALTER PROCEDURE app.usp_RunTransactionDemo
  @Scenario varchar(10)
AS
BEGIN
  SET NOCOUNT ON;
  IF @Scenario NOT IN ('COMMIT', 'ROLLBACK', 'ERROR') THROW 51050, 'Kịch bản phải là COMMIT, ROLLBACK hoặc ERROR.', 1;
  DECLARE @Before int = (SELECT COUNT(*) FROM app.TransactionDemo), @Inside int, @Message nvarchar(400);
  BEGIN TRY
    BEGIN TRANSACTION;
    INSERT app.TransactionDemo(Note) VALUES (CONCAT(N'dòng thứ nhất của ', @Scenario));
    IF @Scenario = 'ERROR'
      INSERT app.TransactionDemo(Note) VALUES (NULL);          -- violates NOT NULL
    ELSE
      INSERT app.TransactionDemo(Note) VALUES (CONCAT(N'dòng thứ hai của ', @Scenario));
    SET @Inside = (SELECT COUNT(*) FROM app.TransactionDemo);
    IF @Scenario = 'ROLLBACK'
    BEGIN
      ROLLBACK TRANSACTION;
      SET @Message = N'Đã phát ROLLBACK: cả hai dòng vừa thêm đều biến mất.';
    END
    ELSE
    BEGIN
      COMMIT TRANSACTION;
      SET @Message = N'Đã phát COMMIT: cả hai dòng vừa thêm được giữ vĩnh viễn.';
    END
  END TRY
  BEGIN CATCH
    SET @Message = CONCAT(N'Lỗi ', ERROR_NUMBER(), N' được bắt; toàn bộ giao dịch đã được hoàn tác. ', LEFT(ERROR_MESSAGE(), 250));
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
  END CATCH;
  SELECT @Scenario AS Scenario, @Before AS RowsBefore, @Inside AS RowsInsideTransaction,
         (SELECT COUNT(*) FROM app.TransactionDemo) AS RowsAfter, @Message AS Outcome;
END;
GO
/* Attempts one forbidden (or default-filled) change inside a transaction that is ALWAYS rolled back, and
   reports what the database engine did. No stored row can change. */
CREATE OR ALTER PROCEDURE app.usp_IntegrityDemo
  @Case varchar(10)
AS
BEGIN
  SET NOCOUNT ON;
  IF @Case NOT IN ('PK', 'FK', 'UNIQUE', 'NOTNULL', 'CHECK', 'DEFAULT', 'TRIGGER') THROW 51051, 'Không tìm thấy ca kiểm tra ràng buộc.', 1;
  DECLARE @Statement nvarchar(600), @Error int, @Message nvarchar(600), @Value nvarchar(100);
  DECLARE @Price TABLE(DatasetId int, InstrumentId int, TradeDate date, BatchId int);
  INSERT @Price SELECT TOP (1) DatasetId, InstrumentId, TradeDate, BatchId FROM dbo.DailyPrice ORDER BY DatasetId, InstrumentId, TradeDate;
  IF @Case IN ('PK', 'CHECK', 'TRIGGER') AND NOT EXISTS (SELECT 1 FROM @Price) THROW 51052, 'Chưa có dòng giá nào được lưu.', 1;

  BEGIN TRY
    BEGIN TRANSACTION;
    IF @Case = 'PK'
    BEGIN
      SET @Statement = N'INSERT dbo.DailyPrice (...) SELECT ... trùng dòng đã có (cùng DatasetId, InstrumentId, TradeDate)';
      INSERT dbo.DailyPrice(DatasetId, InstrumentId, TradeDate, OpenPrice, HighPrice, LowPrice, ClosePrice, Volume, BatchId)
      SELECT p.DatasetId, p.InstrumentId, p.TradeDate, p.OpenPrice, p.HighPrice, p.LowPrice, p.ClosePrice, p.Volume, p.BatchId
      FROM dbo.DailyPrice p JOIN @Price k ON k.DatasetId = p.DatasetId AND k.InstrumentId = p.InstrumentId AND k.TradeDate = p.TradeDate;
    END
    ELSE IF @Case = 'FK'
    BEGIN
      SET @Statement = N'UPDATE dbo.Instrument SET IndustryId = -1 (không có ngành này)';
      UPDATE TOP (1) dbo.Instrument SET IndustryId = -1;
    END
    ELSE IF @Case = 'UNIQUE'
    BEGIN
      SET @Statement = N'INSERT dbo.Instrument với mã đã tồn tại trên cùng sàn';
      INSERT dbo.Instrument(ExchangeId, Ticker, CompanyNameVi)
      SELECT TOP (1) ExchangeId, Ticker, CompanyNameVi FROM dbo.Instrument ORDER BY InstrumentId;
    END
    ELSE IF @Case = 'NOTNULL'
    BEGIN
      SET @Statement = N'UPDATE dbo.Instrument SET CompanyNameVi = NULL';
      UPDATE TOP (1) dbo.Instrument SET CompanyNameVi = NULL;
    END
    ELSE IF @Case = 'CHECK'
    BEGIN
      SET @Statement = N'UPDATE dbo.DailyPrice SET HighPrice = LowPrice / 2 (giá cao thấp hơn giá thấp)';
      UPDATE p SET HighPrice = p.LowPrice / 2
      FROM dbo.DailyPrice p JOIN @Price k ON k.DatasetId = p.DatasetId AND k.InstrumentId = p.InstrumentId AND k.TradeDate = p.TradeDate;
    END
    ELSE IF @Case = 'TRIGGER'
    BEGIN
      SET @Statement = N'INSERT dbo.DailyPrice ngày thứ Bảy 2000-01-01 (không phải phiên giao dịch)';
      INSERT dbo.DailyPrice(DatasetId, InstrumentId, TradeDate, OpenPrice, HighPrice, LowPrice, ClosePrice, Volume, BatchId)
      SELECT p.DatasetId, p.InstrumentId, '2000-01-01', p.OpenPrice, p.HighPrice, p.LowPrice, p.ClosePrice, p.Volume, p.BatchId
      FROM dbo.DailyPrice p JOIN @Price k ON k.DatasetId = p.DatasetId AND k.InstrumentId = p.InstrumentId AND k.TradeDate = p.TradeDate;
    END
    ELSE
    BEGIN
      SET @Statement = N'INSERT app.TransactionDemo (Note) VALUES (...)  -- không cung cấp CreatedAt';
      INSERT app.TransactionDemo(Note) VALUES (N'minh họa giá trị mặc định');
      SET @Value = (SELECT CONVERT(nvarchar(30), CreatedAt, 126) FROM app.TransactionDemo WHERE DemoId = SCOPE_IDENTITY());
    END;
    ROLLBACK TRANSACTION;
  END TRY
  BEGIN CATCH
    SELECT @Error = ERROR_NUMBER(), @Message = ERROR_MESSAGE();
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
  END CATCH;

  SELECT @Case AS DemoCase, @Statement AS Attempted,
         CASE WHEN @Case = 'DEFAULT' AND @Error IS NULL THEN 'DEFAULT_APPLIED'
              WHEN @Error IS NULL THEN 'NOT_BLOCKED' ELSE 'BLOCKED' END AS Outcome,
         @Error AS ErrorNumber, @Message AS ErrorMessage, @Value AS DefaultValue;
END;
GO
