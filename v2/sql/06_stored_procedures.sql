-- 06 - Stored procedures. TRANSACTION CONTRACT (each write procedure repeats it in its header):
--   * Called with no open transaction  -> the procedure owns BEGIN/COMMIT; any failure rolls back everything it did.
--   * Called inside a caller transaction -> it SAVEs a savepoint. A failure raised by the procedure itself (validation, conflict, key
--     violation) rolls back to the savepoint and the caller's transaction stays usable (XACT_STATE()=1, earlier caller work kept).
--     A failure raised from a TRIGGER (or any error while the CALLER has SET XACT_ABORT ON) cannot be recovered: inside the caller's
--     TRY...CATCH it leaves XACT_STATE()=-1 (the caller MUST ROLLBACK); without TRY...CATCH the engine already rolled back the WHOLE
--     transaction, earlier caller work included. The procedures therefore re-check every trigger rule BEFORE their first write, so
--     rule violations surface as clean, recoverable errors.
--   * SET XACT_ABORT is OFF on purpose: XACT_ABORT ON dooms the transaction on ANY error and makes savepoints useless (measured on
--     SQL Server 17.0, see v2/docs/TRANSACTIONS_CONCURRENCY.md and tests PROC-12, PROC-14, PROC-17..PROC-20).
USE [MarketLabV2_Demo];
GO
-- Insert one OHLCV observation. Idempotent for an identical repeat, error for a conflicting repeat.
-- Correcting an existing value needs @AllowUpdate=1 AND a @Reason; the old and new values are written to PriceCorrectionLog.
-- @BatchId NULL = attach to the dataset's standing MANUAL_ENTRY batch (created on first use).
CREATE OR ALTER PROCEDURE dbo.usp_InsertDailyPrice
 @DatasetId int,@StockId int,@TradeDate date,@OpenPrice decimal(19,6),@HighPrice decimal(19,6),
 @LowPrice decimal(19,6),@ClosePrice decimal(19,6),@Volume bigint,@AllowUpdate bit=0,@BatchId int=NULL,@Reason nvarchar(400)=NULL
AS
BEGIN
 SET NOCOUNT ON; SET XACT_ABORT OFF;
 IF @DatasetId IS NULL OR @StockId IS NULL OR @TradeDate IS NULL OR @OpenPrice IS NULL OR @HighPrice IS NULL OR @LowPrice IS NULL OR @ClosePrice IS NULL OR @Volume IS NULL
 OR @OpenPrice<=0 OR @ClosePrice<=0 OR @LowPrice<=0 OR @HighPrice<@OpenPrice OR @HighPrice<@ClosePrice OR @HighPrice<@LowPrice
 OR @LowPrice>@OpenPrice OR @LowPrice>@ClosePrice OR @Volume<0
  THROW 51010,N'OHLCV khong hop le.',1;
 IF NOT EXISTS(SELECT 1 FROM dbo.Dataset WHERE DatasetId=@DatasetId) OR NOT EXISTS(SELECT 1 FROM dbo.Stock WHERE StockId=@StockId)
  THROW 51014,N'Dataset hoac ma co phieu khong ton tai.',1;
 -- Re-check of tr_DailyPrice_Scope so the failure is recoverable (not a doomed transaction).
 IF EXISTS(SELECT 1 FROM dbo.Stock s JOIN dbo.Dataset d ON d.DatasetId=@DatasetId
  WHERE s.StockId=@StockId AND (s.MarketId<>d.MarketId OR s.IsSynthetic<>CASE WHEN d.DataKind='SYNTHETIC' THEN 1 ELSE 0 END))
  THROW 51001,N'Gia khong cung thi truong/loai du lieu.',1;
 IF NOT EXISTS(SELECT 1 FROM dbo.TradingDay WHERE DatasetId=@DatasetId AND TradeDate=@TradeDate)
  THROW 51011,N'Ngay khong thuoc lich phien cua dataset.',1;
 IF @TradeDate>(SELECT ObservedThrough FROM dbo.Dataset WHERE DatasetId=@DatasetId)
  THROW 51001,N'Ngay vuot ngay quan sat cua dataset.',1;
 DECLARE @Own bit=CASE WHEN @@TRANCOUNT=0 THEN 1 ELSE 0 END;
 BEGIN TRY
  IF @Own=1 BEGIN TRANSACTION; ELSE SAVE TRANSACTION PriceSave;
  IF @BatchId IS NULL
  BEGIN
   SELECT @BatchId=BatchId FROM dbo.ImportBatch WITH(UPDLOCK,HOLDLOCK) WHERE DatasetId=@DatasetId AND SourceKind='MANUAL_ENTRY' AND Status='OPEN';
   IF @BatchId IS NULL
   BEGIN
    INSERT dbo.ImportBatch(DatasetId,SourceKind,SourceLabel) VALUES(@DatasetId,'MANUAL_ENTRY',N'Nhap tay qua usp_InsertDailyPrice');
    SET @BatchId=SCOPE_IDENTITY();
   END;
  END
  ELSE IF NOT EXISTS(SELECT 1 FROM dbo.ImportBatch WITH(UPDLOCK) WHERE DatasetId=@DatasetId AND BatchId=@BatchId AND Status='OPEN')
   THROW 51044,N'Lo nhap khong ton tai, khac dataset hoac khong con OPEN.',1;
  IF EXISTS(SELECT 1 FROM dbo.DailyPrice WITH(UPDLOCK,HOLDLOCK) WHERE DatasetId=@DatasetId AND StockId=@StockId AND TradeDate=@TradeDate)
  BEGIN
   IF EXISTS(SELECT @OpenPrice,@HighPrice,@LowPrice,@ClosePrice,@Volume EXCEPT
    SELECT OpenPrice,HighPrice,LowPrice,ClosePrice,Volume FROM dbo.DailyPrice WHERE DatasetId=@DatasetId AND StockId=@StockId AND TradeDate=@TradeDate)
   BEGIN
    IF ISNULL(@AllowUpdate,0)=0 THROW 51012,N'Khoa gia da ton tai voi gia tri khac. Can @AllowUpdate=1 va @Reason.',1;
    IF NULLIF(LTRIM(RTRIM(@Reason)),N'') IS NULL THROW 51055,N'Hieu chinh gia can ly do (@Reason).',1;
    INSERT dbo.PriceCorrectionLog(DatasetId,StockId,TradeDate,OldOpen,OldHigh,OldLow,OldClose,OldVolume,NewOpen,NewHigh,NewLow,NewClose,NewVolume,Reason)
     SELECT DatasetId,StockId,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume,@OpenPrice,@HighPrice,@LowPrice,@ClosePrice,@Volume,LTRIM(RTRIM(@Reason))
     FROM dbo.DailyPrice WHERE DatasetId=@DatasetId AND StockId=@StockId AND TradeDate=@TradeDate;
    UPDATE dbo.DailyPrice SET OpenPrice=@OpenPrice,HighPrice=@HighPrice,LowPrice=@LowPrice,ClosePrice=@ClosePrice,Volume=@Volume
     WHERE DatasetId=@DatasetId AND StockId=@StockId AND TradeDate=@TradeDate;
   END
   ELSE UPDATE dbo.ImportBatch SET RowsReceived=RowsReceived+1,RowsAlreadyPresent=RowsAlreadyPresent+1 WHERE BatchId=@BatchId AND SourceKind='MANUAL_ENTRY';
  END
  ELSE
  BEGIN
   INSERT dbo.DailyPrice(DatasetId,StockId,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume,BatchId)
    VALUES(@DatasetId,@StockId,@TradeDate,@OpenPrice,@HighPrice,@LowPrice,@ClosePrice,@Volume,@BatchId);
   UPDATE dbo.ImportBatch SET RowsReceived=RowsReceived+1,RowsAccepted=RowsAccepted+1 WHERE BatchId=@BatchId AND SourceKind='MANUAL_ENTRY';
  END;
  IF @Own=1 COMMIT;
 END TRY
 BEGIN CATCH
  IF @Own=1 BEGIN IF XACT_STATE()<>0 ROLLBACK; END
  ELSE IF XACT_STATE()=1 ROLLBACK TRANSACTION PriceSave;
  THROW;
 END CATCH;
END;
GO
-- Add one forecast. @TargetDate is part of the V1 signature; V2 VERIFIES it against the calendar (origin + HorizonSessions sessions)
-- and the stored ForecastOrigin instead of trusting it. Identical repeat = no-op; different probability / target = error.
-- A failure never leaves a ForecastOrigin behind: every rule is checked before the first write.
CREATE OR ALTER PROCEDURE dbo.usp_AddPrediction
 @RunId int,@StockId int,@OriginDate date,@TargetDate date,@ProbabilityPositive decimal(19,16)
AS
BEGIN
 SET NOCOUNT ON; SET XACT_ABORT OFF;
 IF @RunId IS NULL OR @StockId IS NULL OR @OriginDate IS NULL OR @TargetDate IS NULL OR @TargetDate<=@OriginDate OR @ProbabilityPositive IS NULL OR @ProbabilityPositive NOT BETWEEN 0 AND 1
  THROW 51013,N'Ngay hoac xac suat du bao khong hop le.',1;
 IF NOT EXISTS(SELECT 1 FROM dbo.ModelRun WHERE RunId=@RunId) OR NOT EXISTS(SELECT 1 FROM dbo.Stock WHERE StockId=@StockId)
  THROW 51014,N'Ma co phieu hoac model run khong ton tai.',1;
 DECLARE @DatasetId int,@Horizon int,@ValidationEnd date,@UniverseIndexId int;
 SELECT @DatasetId=r.DatasetId,@Horizon=t.HorizonSessions,@ValidationEnd=r.ValidationEnd,@UniverseIndexId=d.UniverseIndexId
 FROM dbo.ModelRun r JOIN dbo.TargetDefinition t ON t.TargetId=r.TargetId JOIN dbo.Dataset d ON d.DatasetId=r.DatasetId WHERE r.RunId=@RunId;
 -- Re-check of tr_Prediction_Eligibility / tr_ForecastOrigin_Eligibility (recoverable errors, no doomed transaction).
 IF EXISTS(SELECT 1 FROM dbo.Stock s JOIN dbo.Dataset d ON d.DatasetId=@DatasetId
  WHERE s.StockId=@StockId AND (s.MarketId<>d.MarketId OR s.IsSynthetic<>CASE WHEN d.DataKind='SYNTHETIC' THEN 1 ELSE 0 END))
  THROW 51002,N'Du bao sai thi truong hoac loai du lieu.',1;
 -- Order matters for the caller: calendar / out-of-sample / horizon (51002) is the more fundamental rule and is reported BEFORE the universe rule (51041).
 DECLARE @Derived date=(SELECT TradeDate FROM(SELECT TradeDate,ROW_NUMBER() OVER(ORDER BY TradeDate) AS rn FROM dbo.TradingDay
   WHERE DatasetId=@DatasetId AND TradeDate>@OriginDate) q WHERE rn=@Horizon);
 IF @OriginDate<=@ValidationEnd OR NOT EXISTS(SELECT 1 FROM dbo.TradingDay WHERE DatasetId=@DatasetId AND TradeDate=@OriginDate)
  OR @Derived IS NULL OR @Derived<>@TargetDate
  THROW 51002,N'Du bao sai lich phien, horizon, pham vi hoac khong ngoai mau.',1;
 IF @UniverseIndexId IS NOT NULL AND NOT EXISTS(SELECT 1 FROM dbo.IndexMembership WHERE IndexId=@UniverseIndexId AND StockId=@StockId AND @OriginDate BETWEEN ValidFrom AND ValidTo)
  THROW 51041,N'Ma khong thuoc universe cua dataset tai ngay goc (point-in-time).',1;
 DECLARE @Own bit=CASE WHEN @@TRANCOUNT=0 THEN 1 ELSE 0 END;
 BEGIN TRY
  IF @Own=1 BEGIN TRANSACTION; ELSE SAVE TRANSACTION PredictionSave;
  IF EXISTS(SELECT 1 FROM dbo.ForecastOrigin WITH(UPDLOCK,HOLDLOCK) WHERE RunId=@RunId AND OriginDate=@OriginDate)
  BEGIN
   IF EXISTS(SELECT 1 FROM dbo.ForecastOrigin WHERE RunId=@RunId AND OriginDate=@OriginDate AND TargetDate<>@TargetDate)
    THROW 51015,N'Ngay muc tieu khac ngay da luu cua lan chay.',1;
  END
  ELSE INSERT dbo.ForecastOrigin(RunId,OriginDate,TargetDate) VALUES(@RunId,@OriginDate,@TargetDate);
  IF EXISTS(SELECT 1 FROM dbo.Prediction WITH(UPDLOCK,HOLDLOCK) WHERE RunId=@RunId AND StockId=@StockId AND OriginDate=@OriginDate)
  BEGIN
   IF EXISTS(SELECT @ProbabilityPositive EXCEPT SELECT ProbabilityPositive FROM dbo.Prediction WHERE RunId=@RunId AND StockId=@StockId AND OriginDate=@OriginDate)
    THROW 51015,N'Du bao trung khoa nhung khac gia tri.',1;
  END
  ELSE INSERT dbo.Prediction(RunId,StockId,OriginDate,ProbabilityPositive) VALUES(@RunId,@StockId,@OriginDate,@ProbabilityPositive);
  IF @Own=1 COMMIT;
 END TRY
 BEGIN CATCH
  IF @Own=1 BEGIN IF XACT_STATE()<>0 ROLLBACK; END
  ELSE IF XACT_STATE()=1 ROLLBACK TRANSACTION PredictionSave;
  THROW;
 END CATCH;
END;
GO
-- Read-only. One row per matching run, INCLUDING runs with zero evaluable forecasts (metrics NULL, EvaluatedRows 0).
-- An unknown model/dataset or a model with no run on that dataset/horizon is an ERROR, never a silent empty result.
CREATE OR ALTER PROCEDURE dbo.usp_GetModelPerformance
 @ModelCode varchar(70),@DatasetId int,@HorizonSessions int,@FromDate date,@ToDate date,@AsOfDate date
AS
BEGIN
 SET NOCOUNT ON;
 IF @FromDate IS NULL OR @ToDate IS NULL OR @AsOfDate IS NULL OR @FromDate>@ToDate OR @HorizonSessions IS NULL OR @HorizonSessions<=0
  THROW 51016,N'Bo loc ngay/horizon khong hop le.',1;
 IF NOT EXISTS(SELECT 1 FROM dbo.ForecastModel WHERE ModelCode=@ModelCode) OR NOT EXISTS(SELECT 1 FROM dbo.Dataset WHERE DatasetId=@DatasetId)
  THROW 51017,N'Model hoac dataset khong ton tai.',1;
 IF NOT EXISTS(SELECT 1 FROM dbo.ModelRun r JOIN dbo.ForecastModel m ON m.ModelId=r.ModelId JOIN dbo.TargetDefinition t ON t.TargetId=r.TargetId
  WHERE m.ModelCode=@ModelCode AND r.DatasetId=@DatasetId AND t.HorizonSessions=@HorizonSessions)
  THROW 51017,N'Khong co run nao khop model/dataset/horizon.',1;
 SELECT p.RunId,p.RunCode,m.ModelCode,p.DatasetId,p.HorizonSessions,p.EvaluationAsOf,p.StoredRows,p.EvaluatedRows,p.ExcludedRows,
  p.ImmatureRows,p.BeyondObservedRows,p.MissingOriginPriceRows,p.MissingTargetPriceRows,p.EvaluationCoverage,p.Accuracy,p.BrierScore,p.NaturalLogLoss
 FROM dbo.fn_ModelPerformance(@AsOfDate,@FromDate,@ToDate) p JOIN dbo.ForecastModel m ON m.ModelId=p.ModelId
 WHERE m.ModelCode=@ModelCode AND p.DatasetId=@DatasetId AND p.HorizonSessions=@HorizonSessions ORDER BY p.RunId;
END;
GO
-- Read-only. Fair paired comparison: every run is scored ONLY on the (stock, origin, target) observations that are
-- evaluable in ALL listed runs. @RunIds = comma list of 2..8 distinct positive integers (blanks around a number are allowed;
-- empty tokens, signs, decimals, duplicates are rejected with a precise message).
CREATE OR ALTER PROCEDURE dbo.usp_CompareModels
 @RunIds varchar(200),@FromDate date,@ToDate date,@AsOfDate date
AS
BEGIN
 SET NOCOUNT ON;
 IF @FromDate IS NULL OR @ToDate IS NULL OR @AsOfDate IS NULL OR @FromDate>@ToDate OR NULLIF(LTRIM(RTRIM(@RunIds)),'') IS NULL
  THROW 51018,N'Danh sach run hoac khoang ngay khong hop le.',1;
 DECLARE @Tok TABLE(Tok varchar(200) NOT NULL);
 INSERT @Tok SELECT LTRIM(RTRIM(value)) FROM STRING_SPLIT(@RunIds,',');
 IF EXISTS(SELECT 1 FROM @Tok WHERE Tok='') THROW 51018,N'Danh sach run co phan tu rong (dau phay thua).',1;
 IF EXISTS(SELECT 1 FROM @Tok WHERE Tok LIKE '%[^0-9]%' OR LEN(Tok)>9) THROW 51018,N'RunId phai la so nguyen duong (khong dau, khong thap phan).',1;
 IF EXISTS(SELECT 1 FROM @Tok GROUP BY CONVERT(int,Tok) HAVING COUNT(*)>1) THROW 51018,N'RunId bi lap trong danh sach.',1;
 DECLARE @Runs TABLE(RunId int PRIMARY KEY);
 INSERT @Runs SELECT CONVERT(int,Tok) FROM @Tok;
 DECLARE @N int=(SELECT COUNT(*) FROM @Runs);
 IF @N<2 OR @N>8 OR EXISTS(SELECT 1 FROM @Runs q LEFT JOIN dbo.ModelRun r ON r.RunId=q.RunId WHERE r.RunId IS NULL)
  THROW 51019,N'Can 2 den 8 run ton tai.',1;
 IF (SELECT COUNT(*) FROM(SELECT r.DatasetId,r.TargetId FROM dbo.ModelRun r JOIN @Runs q ON q.RunId=r.RunId GROUP BY r.DatasetId,r.TargetId) t)<>1
  THROW 51020,N'Khong so sanh khac dataset hoac dinh nghia bien muc tieu.',1;
 DECLARE @E TABLE(RunId int NOT NULL,StockId int NOT NULL,OriginDate date NOT NULL,TargetDate date NOT NULL,ModelId int NOT NULL,
  Pred bit NOT NULL,Act bit NOT NULL,Brier float NOT NULL,LogLoss float NOT NULL,PRIMARY KEY(RunId,StockId,OriginDate));
 INSERT @E SELECT e.RunId,e.StockId,e.OriginDate,e.TargetDate,e.ModelId,e.PredictedLabel,e.ActualLabel,e.BrierContribution,e.LogLossContribution
  FROM dbo.fn_PredictionEvaluation(@AsOfDate) e JOIN @Runs q ON q.RunId=e.RunId
  WHERE e.EvalStatus='ELIGIBLE' AND e.OriginDate BETWEEN @FromDate AND @ToDate;
 DECLARE @C TABLE(StockId int NOT NULL,OriginDate date NOT NULL,TargetDate date NOT NULL,PRIMARY KEY(StockId,OriginDate,TargetDate));
 INSERT @C SELECT StockId,OriginDate,TargetDate FROM @E GROUP BY StockId,OriginDate,TargetDate HAVING COUNT(*)=@N;
 IF NOT EXISTS(SELECT 1 FROM @C) THROW 51021,N'Khong co quan sat da truong thanh chung cho tat ca run.',1;
 SELECT r.RunId,r.RunCode,m.ModelCode,
  (SELECT COUNT_BIG(*) FROM @E o WHERE o.RunId=r.RunId) AS EvaluableOwn,
  COUNT_BIG(*) AS CommonObservations,@AsOfDate AS EvaluationAsOf,
  AVG(CONVERT(decimal(19,10),CASE WHEN e.Act=e.Pred THEN 1.0 ELSE 0.0 END)) AS Accuracy,
  AVG(e.Brier) AS BrierScore,AVG(e.LogLoss) AS NaturalLogLoss
 FROM @E e JOIN @C c ON c.StockId=e.StockId AND c.OriginDate=e.OriginDate AND c.TargetDate=e.TargetDate
 JOIN dbo.ModelRun r ON r.RunId=e.RunId JOIN dbo.ForecastModel m ON m.ModelId=e.ModelId
 GROUP BY r.RunId,r.RunCode,m.ModelCode ORDER BY r.RunId;
END;
GO
-- Import staged rows (stg.DailyPriceImport, key = @StageKey) into DailyPrice with a full ledger entry.
-- CONTRACT: must be called with NO open transaction (error 51050) so the ledger outlives a rolled-back load.
--   Success: data + ledger row (CLOSED) commit together.
--   Failure: data rolls back completely; a separate FAILED ledger row (and ImportReject rows) is committed afterwards.
--   @OnReject='ABORT' (default): any rejected row cancels the whole file.   'SKIP': load the valid rows, record the rejects.
--   Exact duplicate rows (in the file or already stored) count as RowsAlreadyPresent; conflicting values are rejected, never overwritten.
--   The same SHA-256 cannot be imported twice into one dataset (filtered unique index UX_ImportBatch_Source).
CREATE OR ALTER PROCEDURE dbo.usp_ImportDailyPrices
 @DatasetId int,@StageKey uniqueidentifier,@SourceLabel nvarchar(200),@SourceSha256 char(64),@OnReject varchar(5)='ABORT'
AS
BEGIN
 SET NOCOUNT ON; SET XACT_ABORT ON;
 IF @@TRANCOUNT<>0 THROW 51050,N'usp_ImportDailyPrices phai chay ngoai transaction (so cai can ben vung).',1;
 SET @SourceSha256=LOWER(@SourceSha256);
 IF @DatasetId IS NULL OR @StageKey IS NULL OR NULLIF(LTRIM(RTRIM(@SourceLabel)),N'') IS NULL OR @SourceSha256 IS NULL OR LEN(@SourceSha256)<>64
  OR @SourceSha256 LIKE '%[^0-9a-f]%' OR @OnReject IS NULL OR @OnReject NOT IN('ABORT','SKIP')
  THROW 51051,N'Tham so nhap khong hop le.',1;
 IF NOT EXISTS(SELECT 1 FROM dbo.Dataset WHERE DatasetId=@DatasetId) THROW 51014,N'Dataset khong ton tai.',1;
 DECLARE @Received int=(SELECT COUNT(*) FROM stg.DailyPriceImport WHERE StageKey=@StageKey);
 IF @Received=0 THROW 51051,N'Khong co dong staging cho StageKey nay.',1;
 DECLARE @MarketId int,@Observed date;
 SELECT @MarketId=MarketId,@Observed=ObservedThrough FROM dbo.Dataset WHERE DatasetId=@DatasetId;
 DECLARE @C TABLE(RowNumber int NOT NULL PRIMARY KEY,StockId int NULL,TradeDate date NULL,O decimal(38,12) NULL,H decimal(38,12) NULL,L decimal(38,12) NULL,
  C decimal(38,12) NULL,V bigint NULL,Reason varchar(24) NULL,Detail nvarchar(400) NULL,Disp varchar(7) NULL,Raw nvarchar(1000) NOT NULL);
 DECLARE @BatchId int,@Failure nvarchar(400)=NULL,@ErrNo int=51054,@Acc int=0,@Pres int=0,@Rej int=0,@Fid int;
 BEGIN TRY
  BEGIN TRANSACTION;
  INSERT dbo.ImportBatch(DatasetId,SourceKind,SourceLabel,SourceSha256,RowsReceived,Status)
   VALUES(@DatasetId,'CSV_STAGING',@SourceLabel,@SourceSha256,@Received,'OPEN');
  SET @BatchId=SCOPE_IDENTITY();
  -- 1) parse text -> typed values (TRY_CONVERT never throws); ticker is resolved INSIDE the dataset's market.
  INSERT @C(RowNumber,StockId,TradeDate,O,H,L,C,V,Raw)
  SELECT g.RowNumber,s.StockId,TRY_CONVERT(date,LTRIM(RTRIM(g.TradeDate)),23),
   TRY_CONVERT(decimal(38,12),LTRIM(RTRIM(g.OpenPrice))),TRY_CONVERT(decimal(38,12),LTRIM(RTRIM(g.HighPrice))),
   TRY_CONVERT(decimal(38,12),LTRIM(RTRIM(g.LowPrice))),TRY_CONVERT(decimal(38,12),LTRIM(RTRIM(g.ClosePrice))),TRY_CONVERT(bigint,LTRIM(RTRIM(g.Volume))),
   LEFT(CONCAT(g.Ticker,N'|',g.TradeDate,N'|',g.OpenPrice,N'|',g.HighPrice,N'|',g.LowPrice,N'|',g.ClosePrice,N'|',g.Volume),1000)
  FROM stg.DailyPriceImport g LEFT JOIN dbo.Stock s ON s.MarketId=@MarketId AND s.Ticker=LTRIM(RTRIM(g.Ticker))
  WHERE g.StageKey=@StageKey;
  -- 2) first applicable rejection reason per row
  UPDATE @C SET Reason='UNKNOWN_TICKER' WHERE Reason IS NULL AND StockId IS NULL;
  UPDATE @C SET Reason='BAD_DATE' WHERE Reason IS NULL AND TradeDate IS NULL;
  UPDATE @C SET Reason='BAD_NUMBER',Detail=N'Gia/khoi luong khong phai so, vuot mien gia tri, hoac co hon 6 chu so thap phan.'
   WHERE Reason IS NULL AND (O IS NULL OR H IS NULL OR L IS NULL OR C IS NULL OR V IS NULL
    OR ROUND(O,6)<>O OR ROUND(H,6)<>H OR ROUND(L,6)<>L OR ROUND(C,6)<>C
    OR ABS(O)>9999999999999.999999 OR ABS(H)>9999999999999.999999 OR ABS(L)>9999999999999.999999 OR ABS(C)>9999999999999.999999);
  UPDATE @C SET Reason='NEGATIVE_VOLUME' WHERE Reason IS NULL AND V<0;
  UPDATE @C SET Reason='OHLC_INVALID' WHERE Reason IS NULL AND (O<=0 OR H<=0 OR L<=0 OR C<=0 OR H<O OR H<C OR H<L OR L>O OR L>C);
  UPDATE c SET Reason='NOT_TRADING_DAY' FROM @C c WHERE c.Reason IS NULL AND NOT EXISTS(SELECT 1 FROM dbo.TradingDay td WHERE td.DatasetId=@DatasetId AND td.TradeDate=c.TradeDate);
  UPDATE @C SET Reason='BEYOND_OBSERVED' WHERE Reason IS NULL AND TradeDate>@Observed;
  -- 3) duplicates inside the file: conflicting values reject the whole key; identical copies are harmless repeats
  UPDATE c SET Reason='CONFLICT_IN_FILE',Detail=N'Cung khoa (ma,ngay) nhung gia tri khac nhau trong file.'
   FROM @C c JOIN (SELECT StockId,TradeDate FROM @C WHERE Reason IS NULL GROUP BY StockId,TradeDate
     HAVING COUNT(*)>1 AND (MIN(O)<>MAX(O) OR MIN(H)<>MAX(H) OR MIN(L)<>MAX(L) OR MIN(C)<>MAX(C) OR MIN(V)<>MAX(V))) k
   ON k.StockId=c.StockId AND k.TradeDate=c.TradeDate WHERE c.Reason IS NULL;
  UPDATE c SET Disp='PRESENT' FROM @C c WHERE c.Reason IS NULL AND c.RowNumber>
   (SELECT MIN(x.RowNumber) FROM @C x WHERE x.Reason IS NULL AND x.StockId=c.StockId AND x.TradeDate=c.TradeDate);
  -- 4) versus rows already stored (range locks held until commit: a concurrent import of the same keys waits, then sees our rows)
  UPDATE c SET Reason=CASE WHEN e.OpenPrice=c.O AND e.HighPrice=c.H AND e.LowPrice=c.L AND e.ClosePrice=c.C AND e.Volume=c.V THEN NULL ELSE 'CONFLICT_EXISTING' END,
   Detail=CASE WHEN e.OpenPrice=c.O AND e.HighPrice=c.H AND e.LowPrice=c.L AND e.ClosePrice=c.C AND e.Volume=c.V THEN NULL ELSE N'Khoa da ton tai voi gia tri khac; khong ghi de.' END,
   Disp=CASE WHEN e.OpenPrice=c.O AND e.HighPrice=c.H AND e.LowPrice=c.L AND e.ClosePrice=c.C AND e.Volume=c.V THEN 'PRESENT' END
   FROM @C c JOIN dbo.DailyPrice e WITH(UPDLOCK,HOLDLOCK) ON e.DatasetId=@DatasetId AND e.StockId=c.StockId AND e.TradeDate=c.TradeDate
   WHERE c.Reason IS NULL AND c.Disp IS NULL;
  UPDATE @C SET Disp='ACCEPT' WHERE Reason IS NULL AND Disp IS NULL;
  UPDATE @C SET Disp='REJECT' WHERE Reason IS NOT NULL;
  SELECT @Acc=COUNT(*) FROM @C WHERE Disp='ACCEPT';
  SELECT @Pres=COUNT(*) FROM @C WHERE Disp='PRESENT';
  SELECT @Rej=COUNT(*) FROM @C WHERE Disp='REJECT';
  IF @Rej>0 AND @OnReject='ABORT'
  BEGIN
   ROLLBACK;
   SET @ErrNo=51053; SET @Failure=CONCAT(N'Nhap bi huy (ABORT): ',@Rej,N' dong bi tu choi. Khong dong nao duoc ghi.');
  END
  ELSE
  BEGIN
   INSERT dbo.DailyPrice(DatasetId,StockId,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume,BatchId)
    SELECT @DatasetId,StockId,TradeDate,O,H,L,C,V,@BatchId FROM @C WHERE Disp='ACCEPT';
   INSERT dbo.ImportReject(BatchId,RowNumber,ReasonCode,ReasonDetail,RawRecord) SELECT @BatchId,RowNumber,Reason,Detail,Raw FROM @C WHERE Disp='REJECT';
   UPDATE dbo.ImportBatch SET RowsAccepted=@Acc,RowsAlreadyPresent=@Pres,RowsRejected=@Rej,Status='CLOSED',FinishedAt=SYSUTCDATETIME() WHERE BatchId=@BatchId;
   DELETE stg.DailyPriceImport WHERE StageKey=@StageKey;
   COMMIT;
  END;
 END TRY
 BEGIN CATCH
  IF XACT_STATE()<>0 ROLLBACK;
  IF ERROR_NUMBER() IN(2601,2627) AND ERROR_MESSAGE() LIKE N'%UX_ImportBatch_Source%'
   BEGIN SET @ErrNo=51052; SET @Failure=N'Nguon co cung SHA-256 da duoc nhap vao dataset nay.'; END
  ELSE IF ERROR_NUMBER() IN(2601,2627)
   BEGIN SET @ErrNo=51054; SET @Failure=N'Xung dot khoa dong thoi; thu lai.'; END
  ELSE SET @Failure=LEFT(CONCAT(N'Loi ',ERROR_NUMBER(),N': ',ERROR_MESSAGE()),400);
 END CATCH;
 IF @Failure IS NOT NULL
 BEGIN
  -- The load rolled back. Record the attempt durably (table variable @C survived the rollback).
  BEGIN TRY
   BEGIN TRANSACTION;
   INSERT dbo.ImportBatch(DatasetId,SourceKind,SourceLabel,SourceSha256,RowsReceived,RowsRejected,Status,FailureReason,FinishedAt)
    VALUES(@DatasetId,'CSV_STAGING',@SourceLabel,@SourceSha256,@Received,@Rej,'FAILED',@Failure,SYSUTCDATETIME());
   SET @Fid=SCOPE_IDENTITY();
   INSERT dbo.ImportReject(BatchId,RowNumber,ReasonCode,ReasonDetail,RawRecord) SELECT @Fid,RowNumber,Reason,Detail,Raw FROM @C WHERE Disp='REJECT';
   COMMIT;
  END TRY
  BEGIN CATCH
   IF XACT_STATE()<>0 ROLLBACK;
   SET @Failure=LEFT(CONCAT(@Failure,N' (khong ghi duoc so cai that bai: ',ERROR_MESSAGE(),N')'),400);
  END CATCH;
  THROW @ErrNo,@Failure,1;
 END;
END;
GO
