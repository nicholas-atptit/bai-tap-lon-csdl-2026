-- Final step: flip the schema version ONLY if everything above succeeded and all constraints are trusted.
USE [CHANGE_ME_V1_DATABASE];
GO
IF EXISTS(SELECT 1 FROM sys.foreign_keys WHERE is_disabled=1 OR is_not_trusted=1)
   OR EXISTS(SELECT 1 FROM sys.check_constraints WHERE is_disabled=1 OR is_not_trusted=1)
   OR EXISTS(SELECT 1 FROM sys.triggers WHERE is_ms_shipped=0 AND is_disabled=1)
   OR OBJECT_ID(N'dbo.fn_PredictionEvaluation') IS NULL OR OBJECT_ID(N'dbo.usp_ImportDailyPrices') IS NULL
    RAISERROR(N'Migration chua hoan tat: rang buoc/trigger/doi tuong bi thieu hoac khong tin cay. Chay lai script.',16,1);
ELSE
BEGIN
    EXEC sys.sp_updateextendedproperty @name=N'MarketLabSchema',@value=N'2.0';
    EXEC sys.sp_updateextendedproperty @name=N'MarketLabDeployState',@value=N'COMPLETE';
    SELECT N'MIGRATION_COMPLETE' AS Result,DB_NAME() AS DatabaseName,N'2.0' AS SchemaVersion;
END;
GO
SET NOEXEC OFF;
