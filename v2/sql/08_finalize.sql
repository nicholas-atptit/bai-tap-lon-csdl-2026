-- 08 - Mark deployment complete ONLY if every constraint is enabled and trusted and no business trigger is disabled.
USE [MarketLabV2_Demo];
GO
IF EXISTS(SELECT 1 FROM sys.foreign_keys WHERE is_disabled=1 OR is_not_trusted=1)
   OR EXISTS(SELECT 1 FROM sys.check_constraints WHERE is_disabled=1 OR is_not_trusted=1)
   OR EXISTS(SELECT 1 FROM sys.triggers WHERE is_ms_shipped=0 AND is_disabled=1)
    RAISERROR(N'Trien khai chua hoan tat: co rang buoc/trigger bi tat hoac khong tin cay.',16,1);
ELSE
BEGIN
    EXEC sys.sp_updateextendedproperty @name=N'MarketLabDeployState',@value=N'COMPLETE';
    SELECT N'DEPLOY_COMPLETE' AS Result,DB_NAME() AS DatabaseName,CONVERT(nvarchar(50),(SELECT value FROM sys.extended_properties WHERE class=0 AND name=N'MarketLabSchema')) AS SchemaVersion;
END;
GO
