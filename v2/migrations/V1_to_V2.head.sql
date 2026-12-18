-- ============================================================================
-- MarketLab V1 (schema 1.0, 13 tables)  ->  MarketLab V2 (schema 2.0).   GENERATED file: V1_to_V2.sql (see v2/scripts/build_v2.py)
-- BEFORE YOU RUN:  1) take a BACKUP of the V1 database;  2) edit the USE line below to the V1 database you want to upgrade.
-- Safe by construction:
--   * refuses any database that is not MarketLab schema 1.0 (and does nothing, silently, if it is already 2.0);
--   * keeps every existing row (nothing is deleted, LoadedAt is untouched); existing prices are attached to a LEGACY_MIGRATION batch;
--   * unknown facts stay unknown: AdjustmentBasis='UNKNOWN', UniverseIndexId=NULL, RightsStatus='WITHHELD_RIGHTS_UNESTABLISHED'
--     (synthetic datasets become 'SYNTHETIC_OWN');
--   * resumable: the schema version flips to 2.0 only at the very end; a failed run can simply be run again.
-- ============================================================================
USE [CHANGE_ME_V1_DATABASE];
GO
SET NOCOUNT ON; SET QUOTED_IDENTIFIER ON; SET ANSI_NULLS ON;
GO
DECLARE @v nvarchar(50)=(SELECT CONVERT(nvarchar(50),value) FROM sys.extended_properties WHERE class=0 AND name=N'MarketLabSchema');
DECLARE @s nvarchar(50)=(SELECT CONVERT(nvarchar(50),value) FROM sys.extended_properties WHERE class=0 AND name=N'MarketLabDeployState');
DECLARE @v1tables int=(SELECT COUNT(*) FROM sys.tables WHERE is_ms_shipped=0 AND name IN(N'Market',N'Industry',N'Stock',N'Dataset',N'TradingDay',N'DailyPrice',N'StockIndex',N'IndexMembership',N'ForecastModel',N'TargetDefinition',N'ModelRun',N'ForecastOrigin',N'Prediction'));
DECLARE @miss nvarchar(1800)=(SELECT STRING_AGG(CONVERT(nvarchar(max),x.n),N', ') FROM (VALUES @@V1_CONSTRAINT_VALUES@@) x(n) WHERE NOT EXISTS(SELECT 1 FROM sys.objects o WHERE o.name=x.n AND o.type IN('PK','UQ','F','C')));
IF @v=N'2.0' AND ISNULL(@s,N'COMPLETE')=N'COMPLETE'
BEGIN
    PRINT N'Database da la MarketLab 2.0: khong co gi can lam.';
    SET NOEXEC ON;
END
ELSE IF @@TRANCOUNT<>0
BEGIN
    RAISERROR(N'Dong transaction dang mo truoc khi migrate.',16,1);
    SET NOEXEC ON;
END
ELSE IF ISNULL(@v,N'')<>N'1.0' OR @v1tables<>13
BEGIN
    RAISERROR(N'Khong phai database MarketLab 1.0 day du 13 bang. Khong migrate.',16,1);
    SET NOEXEC ON;
END
ELSE IF EXISTS(SELECT 1 FROM sys.triggers WHERE is_ms_shipped=0 AND is_disabled=1)
BEGIN
    RAISERROR(N'Co trigger nghiep vu bi tat. Bat lai truoc khi migrate.',16,1);
    SET NOEXEC ON;
END
ELSE IF @miss IS NOT NULL
BEGIN
    RAISERROR(N'Schema 1.0 bi thay doi: thieu rang buoc goc: %s. Khong migrate.',16,1,@miss);
    SET NOEXEC ON;
END
ELSE
BEGIN
    IF NOT EXISTS(SELECT 1 FROM sys.extended_properties WHERE class=0 AND name=N'MarketLabDeployState')
        EXEC sys.sp_addextendedproperty @name=N'MarketLabDeployState',@value=N'MIGRATING';
    ELSE
        EXEC sys.sp_updateextendedproperty @name=N'MarketLabDeployState',@value=N'MIGRATING';
END;
GO
-- Step A1: widen existing tables that the new tables reference (one transaction).
SET XACT_ABORT ON;
BEGIN TRY
 BEGIN TRANSACTION;
 IF NOT EXISTS(SELECT 1 FROM sys.key_constraints WHERE name=N'UQ_StockIndex_IdMarket')
  ALTER TABLE dbo.StockIndex ADD CONSTRAINT UQ_StockIndex_IdMarket UNIQUE(IndexId,MarketId);
 IF COL_LENGTH(N'dbo.Dataset',N'RightsStatus') IS NULL
 BEGIN
  ALTER TABLE dbo.Dataset ADD
   AdjustmentBasis varchar(12) NOT NULL CONSTRAINT DF_Dataset_Adjustment DEFAULT('UNKNOWN'),
   RightsStatus varchar(40) NOT NULL CONSTRAINT DF_Dataset_Rights DEFAULT('WITHHELD_RIGHTS_UNESTABLISHED'),
   UniverseIndexId int NULL;
  EXEC(N'UPDATE dbo.Dataset SET RightsStatus=CASE WHEN DataKind=''SYNTHETIC'' THEN ''SYNTHETIC_OWN'' ELSE RightsStatus END;
   ALTER TABLE dbo.Dataset ADD CONSTRAINT CK_Dataset_Adjustment CHECK(AdjustmentBasis IN (''UNKNOWN'',''UNADJUSTED'',''ADJUSTED''));
   ALTER TABLE dbo.Dataset ADD CONSTRAINT CK_Dataset_Rights CHECK((DataKind=''SYNTHETIC'' AND RightsStatus=''SYNTHETIC_OWN'')
     OR (DataKind=''REAL_PRIVATE'' AND RightsStatus IN (''WITHHELD_RIGHTS_UNESTABLISHED'',''AUTHORIZED_PRIVATE_USE'')));
   ALTER TABLE dbo.Dataset ADD CONSTRAINT FK_Dataset_UniverseIndex FOREIGN KEY(UniverseIndexId,MarketId) REFERENCES dbo.StockIndex(IndexId,MarketId);');
 END;
 COMMIT;
END TRY
BEGIN CATCH
 IF XACT_STATE()<>0 ROLLBACK;
 THROW;
END CATCH;
GO
