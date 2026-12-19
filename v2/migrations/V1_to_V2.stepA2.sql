-- Step A2: give every existing price row a provenance batch. One transaction; V1 triggers are still in place and validate the UPDATE.
USE [CHANGE_ME_V1_DATABASE];
GO
SET XACT_ABORT ON; SET QUOTED_IDENTIFIER ON;
BEGIN TRY
 BEGIN TRANSACTION;
 IF COL_LENGTH(N'dbo.DailyPrice',N'BatchId') IS NULL
 BEGIN
  ALTER TABLE dbo.DailyPrice ADD BatchId int NULL;
  EXEC(N'INSERT dbo.ImportBatch(DatasetId,SourceKind,SourceLabel,RowsReceived,RowsAccepted)
         SELECT DatasetId,''LEGACY_MIGRATION'',N''Migrated from MarketLab 1.0: no import evidence existed'',COUNT(*),COUNT(*) FROM dbo.DailyPrice GROUP BY DatasetId;
         UPDATE p SET BatchId=b.BatchId FROM dbo.DailyPrice p JOIN dbo.ImportBatch b ON b.DatasetId=p.DatasetId AND b.SourceKind=''LEGACY_MIGRATION'';');
  EXEC(N'IF EXISTS(SELECT 1 FROM dbo.DailyPrice WHERE BatchId IS NULL) THROW 51901,N''Migration: DailyPrice row without batch'',1;
         ALTER TABLE dbo.DailyPrice ALTER COLUMN BatchId int NOT NULL;
         ALTER TABLE dbo.DailyPrice ADD CONSTRAINT FK_DailyPrice_Batch FOREIGN KEY(DatasetId,BatchId) REFERENCES dbo.ImportBatch(DatasetId,BatchId);
         UPDATE dbo.ImportBatch SET Status=''CLOSED'',FinishedAt=SYSUTCDATETIME() WHERE SourceKind=''LEGACY_MIGRATION'' AND Status=''OPEN'';');
 END;
 COMMIT;
END TRY
BEGIN CATCH
 IF XACT_STATE()<>0 ROLLBACK;
 THROW;
END CATCH;
GO
