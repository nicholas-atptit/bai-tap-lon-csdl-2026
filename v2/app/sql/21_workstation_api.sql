-- 21 - MarketLab Workstation API objects (schema [app]).
-- Additive: the verified core (v2/sql/*) and the V2 API layer (v2/app/sql/10_api_layer.sql) are NOT modified.
-- Every object here is owned by dbo, so ownership chaining lets the least-privilege roles read/write through
-- them without base-table permission. Installed after 20_workstation_schema.sql. Re-runnable.
USE [MarketLabV2_Demo];
GO
SET NOCOUNT ON;
GO
IF NOT EXISTS(SELECT 1 FROM sys.extended_properties WHERE class=0 AND name=N'MarketLabWorkstation')
    THROW 52901,N'Install 20_workstation_schema.sql before 21_workstation_api.sql.',1;
GO
------------------------------------------------------------------ 1. Dashboard summary (every number is a COUNT on a base table)
CREATE OR ALTER VIEW app.vw_Dashboard AS
SELECT
 (SELECT COUNT(*) FROM dbo.Stock) AS Instruments,
 (SELECT COUNT(*) FROM dbo.Stock WHERE IsSynthetic=0) AS MarketInstruments,
 (SELECT COUNT(*) FROM dbo.Dataset) AS Datasets,
 (SELECT COUNT(*) FROM dbo.Dataset WHERE DataKind='REAL_MARKET') AS MarketDatasets,
 (SELECT COUNT_BIG(*) FROM dbo.DailyPrice) AS PriceObservations,
 (SELECT COUNT_BIG(*) FROM dbo.DailyPrice p JOIN dbo.Dataset d ON d.DatasetId=p.DatasetId WHERE d.DataKind='REAL_MARKET') AS MarketObservations,
 (SELECT COUNT(DISTINCT TradeDate) FROM dbo.DailyPrice) AS TradingDaysRepresented,
 (SELECT COUNT(DISTINCT TradeDate) FROM dbo.DailyPrice p JOIN dbo.Dataset d ON d.DatasetId=p.DatasetId WHERE d.DataKind='REAL_MARKET') AS MarketTradingDays,
 (SELECT COUNT(*) FROM dbo.ModelRun) AS ModelRuns,
 (SELECT COUNT_BIG(*) FROM dbo.Prediction) AS Predictions,
 (SELECT COUNT(*) FROM dbo.ImportBatch) AS ImportBatches,
 (SELECT COUNT(*) FROM dbo.ImportBatch WHERE Status='FAILED') AS FailedImportBatches,
 (SELECT COUNT(*) FROM dbo.ImportBatch WHERE Status='OPEN') AS OpenImportBatches,
 (SELECT COUNT_BIG(*) FROM dbo.ImportReject) AS RejectedRows,
 (SELECT MAX(TradeDate) FROM dbo.DailyPrice) AS LastObservationDate,
 (SELECT MAX(p.TradeDate) FROM dbo.DailyPrice p JOIN dbo.Dataset d ON d.DatasetId=p.DatasetId WHERE d.DataKind='REAL_MARKET') AS MarketLastObservationDate,
 (SELECT MAX(StartedAt) FROM dbo.ImportBatch) AS LastImportAt,
 (SELECT MAX(FinishedAt) FROM dbo.ImportBatch WHERE Status='CLOSED') AS LastSuccessfulImportAt,
 (SELECT COUNT(*) FROM dbo.Dataset d WHERE d.DataKind='REAL_MARKET'
   AND NOT EXISTS(SELECT 1 FROM dbo.DailyPrice p WHERE p.DatasetId=d.DatasetId)) AS EmptyMarketDatasets;
GO
------------------------------------------------------------------ 2. Market data explorer
-- One row per instrument of a dataset: latest session, previous close, change, coverage, provenance.
CREATE OR ALTER FUNCTION app.fn_MarketInstruments(@DatasetId int)
RETURNS TABLE AS RETURN
 WITH A AS(
   SELECT p.StockId,COUNT_BIG(*) AS PriceRows,MIN(p.TradeDate) AS FirstTradeDate,MAX(p.TradeDate) AS LastTradeDate
   FROM dbo.DailyPrice p WHERE p.DatasetId=@DatasetId GROUP BY p.StockId)
 SELECT d.DatasetId,d.DatasetCode,d.DataKind,d.PriceUnit,s.StockId,s.Ticker,s.CompanyName,
   m.MarketCode AS Exchange,m.MarketName,i.IndustryName,
   A.FirstTradeDate,A.LastTradeDate,COALESCE(A.PriceRows,0) AS PriceRows,
   L.TradeDate AS LastSessionDate,L.ClosePrice AS LastClose,P0.ClosePrice AS PrevClose,
   CONVERT(decimal(19,6),L.ClosePrice-P0.ClosePrice) AS ChangeAbs,
   CONVERT(decimal(19,6),CASE WHEN P0.ClosePrice IS NULL OR P0.ClosePrice=0 THEN NULL ELSE (L.ClosePrice-P0.ClosePrice)/P0.ClosePrice*100.0 END) AS ChangePct,
   L.Volume AS LastVolume,L.BatchId AS LastBatchId,b.SourceKind AS LastSourceKind,b.SourceLabel AS LastSourceLabel,b.FinishedAt AS LastSourceLoadedAt
 FROM dbo.Dataset d
 JOIN dbo.Stock s ON s.MarketId=d.MarketId
 JOIN dbo.Market m ON m.MarketId=s.MarketId
 LEFT JOIN dbo.Industry i ON i.IndustryId=s.IndustryId
 LEFT JOIN A ON A.StockId=s.StockId
 OUTER APPLY (SELECT TOP(1) p.TradeDate,p.ClosePrice,p.Volume,p.BatchId FROM dbo.DailyPrice p
              WHERE p.DatasetId=@DatasetId AND p.StockId=s.StockId ORDER BY p.TradeDate DESC) L
 OUTER APPLY (SELECT TOP(1) q.ClosePrice FROM dbo.DailyPrice q
              WHERE q.DatasetId=@DatasetId AND q.StockId=s.StockId AND q.TradeDate<L.TradeDate ORDER BY q.TradeDate DESC) P0
 LEFT JOIN dbo.ImportBatch b ON b.DatasetId=d.DatasetId AND b.BatchId=L.BatchId
 WHERE d.DatasetId=@DatasetId;
GO
-- OHLCV history with the previous session's close (LAG) and per-row provenance.
CREATE OR ALTER FUNCTION app.fn_PriceHistory(@DatasetId int,@Ticker varchar(20))
RETURNS TABLE AS RETURN
 WITH P AS(
   SELECT p.StockId,p.TradeDate,p.OpenPrice,p.HighPrice,p.LowPrice,p.ClosePrice,p.Volume,p.BatchId,p.LoadedAt,
     LAG(p.ClosePrice) OVER(PARTITION BY p.StockId ORDER BY p.TradeDate) AS PrevClose
   FROM dbo.DailyPrice p WHERE p.DatasetId=@DatasetId)
 SELECT d.DatasetId,d.DatasetCode,s.StockId,s.Ticker,s.CompanyName,
   P.TradeDate,P.OpenPrice,P.HighPrice,P.LowPrice,P.ClosePrice,P.Volume,P.PrevClose,
   CONVERT(decimal(19,6),P.ClosePrice-P.PrevClose) AS ChangeAbs,
   CONVERT(decimal(19,6),CASE WHEN P.PrevClose IS NULL OR P.PrevClose=0 THEN NULL ELSE (P.ClosePrice-P.PrevClose)/P.PrevClose*100.0 END) AS ChangePct,
   P.BatchId,P.LoadedAt,b.SourceKind,b.SourceLabel
 FROM P
 JOIN dbo.Stock s ON s.StockId=P.StockId
 JOIN dbo.Dataset d ON d.DatasetId=@DatasetId
 LEFT JOIN dbo.ImportBatch b ON b.DatasetId=@DatasetId AND b.BatchId=P.BatchId
 WHERE (@Ticker IS NULL OR s.Ticker=@Ticker);
GO
-- Daily market breadth and turnover for one dataset (the dashboard market chart).
CREATE OR ALTER FUNCTION app.fn_MarketBreadth(@DatasetId int)
RETURNS TABLE AS RETURN
 WITH P AS(
   SELECT p.TradeDate,p.StockId,p.ClosePrice,p.Volume,
     LAG(p.ClosePrice) OVER(PARTITION BY p.StockId ORDER BY p.TradeDate) AS PrevClose
   FROM dbo.DailyPrice p WHERE p.DatasetId=@DatasetId)
 SELECT P.TradeDate,
   COUNT(*) AS InstrumentsTraded,
   SUM(CASE WHEN P.ClosePrice>P.PrevClose THEN 1 ELSE 0 END) AS Advancers,
   SUM(CASE WHEN P.ClosePrice<P.PrevClose THEN 1 ELSE 0 END) AS Decliners,
   SUM(CASE WHEN P.PrevClose IS NOT NULL AND P.ClosePrice=P.PrevClose THEN 1 ELSE 0 END) AS Unchanged,
   SUM(CASE WHEN P.PrevClose IS NULL THEN 1 ELSE 0 END) AS WithoutPreviousSession,
   SUM(CONVERT(decimal(38,0),P.Volume)) AS TotalVolume,
   CONVERT(decimal(19,6),AVG(CONVERT(decimal(19,6),P.ClosePrice))) AS AverageClose
 FROM P GROUP BY P.TradeDate;
GO
------------------------------------------------------------------ 3. Metadata catalog (metadata only; VIEW DEFINITION grants no data access)
CREATE OR ALTER VIEW app.vw_TableCatalog AS
SELECT s.name AS SchemaName,t.name AS TableName,
  ISNULL((SELECT SUM(p.rows) FROM sys.partitions p WHERE p.object_id=t.object_id AND p.index_id IN(0,1)),0) AS EstimatedRows,
  (SELECT COUNT(*) FROM sys.columns c WHERE c.object_id=t.object_id) AS ColumnCount,
  (SELECT COUNT(*) FROM sys.foreign_keys f WHERE f.parent_object_id=t.object_id) AS ForeignKeyCount,
  (SELECT COUNT(*) FROM sys.indexes i WHERE i.object_id=t.object_id AND i.index_id>0) AS IndexCount,
  CONVERT(bit,CASE WHEN EXISTS(SELECT 1 FROM sys.indexes i WHERE i.object_id=t.object_id AND i.is_primary_key=1) THEN 1 ELSE 0 END) AS HasPrimaryKey,
  CONVERT(bit,CASE WHEN EXISTS(SELECT 1 FROM sys.triggers g WHERE g.parent_id=t.object_id) THEN 1 ELSE 0 END) AS HasTriggers,
  CONVERT(bit,CASE WHEN s.name IN('dbo','app') AND t.name NOT IN('ImportPreview','TransactionDemoLog') THEN 1 ELSE 0 END) AS AllowsRowBrowse
FROM sys.tables t JOIN sys.schemas s ON s.schema_id=t.schema_id
WHERE t.is_ms_shipped=0 AND s.name IN ('dbo','app','stg');
GO
CREATE OR ALTER VIEW app.vw_ColumnCatalog AS
SELECT s.name AS SchemaName,t.name AS TableName,c.column_id AS OrdinalPosition,c.name AS ColumnName,
  CASE WHEN ty.name IN ('varchar','char','varbinary','binary') THEN ty.name+'('+CASE WHEN c.max_length=-1 THEN 'max' ELSE CONVERT(varchar(10),c.max_length) END+')'
       WHEN ty.name IN ('nvarchar','nchar') THEN ty.name+'('+CASE WHEN c.max_length=-1 THEN 'max' ELSE CONVERT(varchar(10),c.max_length/2) END+')'
       WHEN ty.name IN ('decimal','numeric') THEN ty.name+'('+CONVERT(varchar(10),c.precision)+','+CONVERT(varchar(10),c.scale)+')'
       WHEN ty.name IN ('datetime2','time','datetimeoffset') THEN ty.name+'('+CONVERT(varchar(10),c.scale)+')'
       ELSE ty.name END AS DataType,
  CONVERT(bit,c.is_nullable) AS IsNullable,CONVERT(bit,c.is_identity) AS IsIdentity,CONVERT(bit,c.is_computed) AS IsComputed,
  dc.definition AS DefaultDefinition,
  CONVERT(bit,CASE WHEN EXISTS(SELECT 1 FROM sys.index_columns ic JOIN sys.indexes i2 ON i2.object_id=ic.object_id AND i2.index_id=ic.index_id
                               WHERE ic.object_id=c.object_id AND ic.column_id=c.column_id AND i2.is_primary_key=1) THEN 1 ELSE 0 END) AS IsPrimaryKey,
  CONVERT(bit,CASE WHEN EXISTS(SELECT 1 FROM sys.index_columns ic JOIN sys.indexes i2 ON i2.object_id=ic.object_id AND i2.index_id=ic.index_id
                               WHERE ic.object_id=c.object_id AND ic.column_id=c.column_id AND i2.is_unique=1 AND i2.is_primary_key=0) THEN 1 ELSE 0 END) AS InUniqueConstraint,
  CONVERT(bit,CASE WHEN EXISTS(SELECT 1 FROM sys.foreign_key_columns fc WHERE fc.parent_object_id=c.object_id AND fc.parent_column_id=c.column_id) THEN 1 ELSE 0 END) AS IsForeignKey,
  CONVERT(bit,CASE WHEN EXISTS(SELECT 1 FROM sys.index_columns ic WHERE ic.object_id=c.object_id AND ic.column_id=c.column_id) THEN 1 ELSE 0 END) AS IsIndexed
FROM sys.columns c JOIN sys.tables t ON t.object_id=c.object_id JOIN sys.schemas s ON s.schema_id=t.schema_id
JOIN sys.types ty ON ty.user_type_id=c.user_type_id
LEFT JOIN sys.default_constraints dc ON dc.parent_object_id=c.object_id AND dc.parent_column_id=c.column_id
WHERE t.is_ms_shipped=0 AND s.name IN ('dbo','app','stg');
GO
CREATE OR ALTER VIEW app.vw_ConstraintCatalog AS
SELECT s.name AS SchemaName,t.name AS TableName,k.name AS ConstraintName,'PRIMARY KEY' AS ConstraintType,
  (SELECT STRING_AGG(QUOTENAME(c.name),', ') WITHIN GROUP(ORDER BY ic.key_ordinal)
     FROM sys.index_columns ic JOIN sys.columns c ON c.object_id=ic.object_id AND c.column_id=ic.column_id
     WHERE ic.object_id=k.parent_object_id AND ic.index_id=k.unique_index_id AND ic.is_included_column=0) AS Definition,
  CAST(NULL AS nvarchar(200)) AS ReferencedTable
FROM sys.key_constraints k JOIN sys.tables t ON t.object_id=k.parent_object_id JOIN sys.schemas s ON s.schema_id=t.schema_id
WHERE k.type='PK' AND t.is_ms_shipped=0
UNION ALL
SELECT s.name,t.name,k.name,'UNIQUE',
  (SELECT STRING_AGG(QUOTENAME(c.name),', ') WITHIN GROUP(ORDER BY ic.key_ordinal)
     FROM sys.index_columns ic JOIN sys.columns c ON c.object_id=ic.object_id AND c.column_id=ic.column_id
     WHERE ic.object_id=k.parent_object_id AND ic.index_id=k.unique_index_id AND ic.is_included_column=0),NULL
FROM sys.key_constraints k JOIN sys.tables t ON t.object_id=k.parent_object_id JOIN sys.schemas s ON s.schema_id=t.schema_id
WHERE k.type='UQ' AND t.is_ms_shipped=0
UNION ALL
SELECT s.name,t.name,f.name,'FOREIGN KEY',
  N'FOREIGN KEY ('+(SELECT STRING_AGG(QUOTENAME(pc.name),', ') WITHIN GROUP(ORDER BY fc.constraint_column_id)
     FROM sys.foreign_key_columns fc JOIN sys.columns pc ON pc.object_id=fc.parent_object_id AND pc.column_id=fc.parent_column_id
     WHERE fc.constraint_object_id=f.object_id)+N') REFERENCES '+rs.name+'.'+rt.name+N' ('+
  (SELECT STRING_AGG(QUOTENAME(rc.name),', ') WITHIN GROUP(ORDER BY fc.constraint_column_id)
     FROM sys.foreign_key_columns fc JOIN sys.columns rc ON rc.object_id=fc.referenced_object_id AND rc.column_id=fc.referenced_column_id
     WHERE fc.constraint_object_id=f.object_id)+N')',rs.name+'.'+rt.name
FROM sys.foreign_keys f JOIN sys.tables t ON t.object_id=f.parent_object_id JOIN sys.schemas s ON s.schema_id=t.schema_id
JOIN sys.tables rt ON rt.object_id=f.referenced_object_id JOIN sys.schemas rs ON rs.schema_id=rt.schema_id
WHERE t.is_ms_shipped=0
UNION ALL
SELECT s.name,t.name,ck.name,'CHECK',ck.definition,NULL
FROM sys.check_constraints ck JOIN sys.tables t ON t.object_id=ck.parent_object_id JOIN sys.schemas s ON s.schema_id=t.schema_id
WHERE t.is_ms_shipped=0
UNION ALL
SELECT s.name,t.name,dc.name,'DEFAULT',dc.definition,NULL
FROM sys.default_constraints dc JOIN sys.tables t ON t.object_id=dc.parent_object_id JOIN sys.schemas s ON s.schema_id=t.schema_id
WHERE t.is_ms_shipped=0;
GO
CREATE OR ALTER VIEW app.vw_IndexCatalog AS
SELECT s.name AS SchemaName,t.name AS TableName,i.name AS IndexName,i.type_desc AS IndexType,
  CONVERT(bit,i.is_unique) AS IsUnique,CONVERT(bit,i.is_primary_key) AS IsPrimaryKey,CONVERT(bit,i.has_filter) AS HasFilter,i.filter_definition AS FilterDefinition,
  (SELECT STRING_AGG(QUOTENAME(c.name)+(CASE WHEN ic.is_descending_key=1 THEN ' DESC' ELSE ' ASC' END),', ') WITHIN GROUP(ORDER BY ic.key_ordinal)
     FROM sys.index_columns ic JOIN sys.columns c ON c.object_id=ic.object_id AND c.column_id=ic.column_id
     WHERE ic.object_id=i.object_id AND ic.index_id=i.index_id AND ic.is_included_column=0) AS KeyColumns,
  (SELECT STRING_AGG(QUOTENAME(c.name),', ') WITHIN GROUP(ORDER BY ic.index_column_id)
     FROM sys.index_columns ic JOIN sys.columns c ON c.object_id=ic.object_id AND c.column_id=ic.column_id
     WHERE ic.object_id=i.object_id AND ic.index_id=i.index_id AND ic.is_included_column=1) AS IncludedColumns
FROM sys.indexes i JOIN sys.tables t ON t.object_id=i.object_id JOIN sys.schemas s ON s.schema_id=t.schema_id
WHERE i.index_id>0 AND t.is_ms_shipped=0;
GO
CREATE OR ALTER VIEW app.vw_RelationshipCatalog AS
SELECT fk.name AS ForeignKeyName,
  CONVERT(varchar(70),ps.name+'.'+pt.name) AS ParentTable,CONVERT(varchar(70),rs.name+'.'+rt.name) AS ReferencedTable,
  (SELECT STRING_AGG(QUOTENAME(pc.name),', ') WITHIN GROUP(ORDER BY fc.constraint_column_id)
     FROM sys.foreign_key_columns fc JOIN sys.columns pc ON pc.object_id=fc.parent_object_id AND pc.column_id=fc.parent_column_id
     WHERE fc.constraint_object_id=fk.object_id) AS ParentColumns,
  (SELECT STRING_AGG(QUOTENAME(rc.name),', ') WITHIN GROUP(ORDER BY fc.constraint_column_id)
     FROM sys.foreign_key_columns fc JOIN sys.columns rc ON rc.object_id=fc.referenced_object_id AND rc.column_id=fc.referenced_column_id
     WHERE fc.constraint_object_id=fk.object_id) AS ReferencedColumns,
  fk.delete_referential_action_desc AS OnDelete,fk.update_referential_action_desc AS OnUpdate,
  CONVERT(bit,fk.is_disabled) AS IsDisabled,CONVERT(bit,fk.is_not_trusted) AS IsNotTrusted
FROM sys.foreign_keys fk JOIN sys.tables pt ON pt.object_id=fk.parent_object_id JOIN sys.schemas ps ON ps.schema_id=pt.schema_id
JOIN sys.tables rt ON rt.object_id=fk.referenced_object_id JOIN sys.schemas rs ON rs.schema_id=rt.schema_id
WHERE pt.is_ms_shipped=0;
GO
CREATE OR ALTER VIEW app.vw_ObjectCatalog AS
SELECT s.name AS SchemaName,o.name AS ObjectName,o.type_desc AS ObjectType,
  CONVERT(bit,CASE WHEN o.type IN ('P','PC') THEN 1 ELSE 0 END) AS IsProcedure,
  CONVERT(bit,CASE WHEN o.type IN ('FN','IF','TF') THEN 1 ELSE 0 END) AS IsFunction,
  CONVERT(bit,CASE WHEN o.type='V' THEN 1 ELSE 0 END) AS IsView,
  o.create_date AS CreatedAt,o.modify_date AS ModifiedAt,m.definition AS Definition
FROM sys.objects o JOIN sys.schemas s ON s.schema_id=o.schema_id
LEFT JOIN sys.sql_modules m ON m.object_id=o.object_id
WHERE o.is_ms_shipped=0 AND o.type IN ('V','P','FN','IF','TF') AND s.name IN ('dbo','app');
GO
------------------------------------------------------------------ 4. Catalogues behind the workstation pages
CREATE OR ALTER VIEW app.vw_QueryLibrary AS
SELECT QueryId,Category,Title,Objective,Concepts,SqlText,ParamsJson,SourceRef,SortOrder FROM app.QueryLibrary;
GO
CREATE OR ALTER VIEW app.vw_ProcedureCatalog AS
SELECT p.ProcedureName,p.Title,p.Purpose,p.ParametersNote,p.ResultNote,p.TransactionNote,p.ErrorNote,p.SortOrder,
  (SELECT STRING_AGG(pm.name+':'+t2.name+CASE WHEN pm.is_output=1 THEN ' OUTPUT' ELSE '' END,', ') WITHIN GROUP(ORDER BY pm.parameter_id)
     FROM sys.parameters pm JOIN sys.types t2 ON t2.user_type_id=pm.user_type_id
     WHERE pm.object_id=OBJECT_ID(p.ProcedureName) AND pm.parameter_id>0) AS LiveParameters
FROM app.ProcedureInfo p;
GO
CREATE OR ALTER VIEW app.vw_FunctionCatalog AS
SELECT f.FunctionName,f.Title,f.Purpose,f.ParametersNote,f.ResultNote,f.ExampleSql,f.SortOrder,
  (SELECT STRING_AGG(pm.name+':'+t2.name+CASE WHEN pm.is_output=1 THEN ' OUTPUT' ELSE '' END,', ') WITHIN GROUP(ORDER BY pm.parameter_id)
     FROM sys.parameters pm JOIN sys.types t2 ON t2.user_type_id=pm.user_type_id
     WHERE pm.object_id=OBJECT_ID(f.FunctionName)) AS LiveParameters
FROM app.FunctionInfo f;
GO
CREATE OR ALTER VIEW app.vw_ViewCatalog AS
SELECT v.ViewName,v.Title,v.Purpose,v.SupportsDatasetFilter,v.SortOrder,m.definition AS Definition
FROM app.ViewInfo v LEFT JOIN sys.sql_modules m ON m.object_id=OBJECT_ID(v.ViewName);
GO
------------------------------------------------------------------ 5. Synchronization and worker bookkeeping
CREATE OR ALTER VIEW app.vw_SyncRun AS
SELECT r.SyncRunId,r.DatasetId,d.DatasetCode,r.Mode,r.Status,r.Provider,r.RequestedFrom,r.RequestedTo,
  r.TickersRequested,r.TickersSucceeded,r.RowsFetched,r.RowsInserted,r.RowsAlreadyPresent,r.RowsRejected,
  r.BatchId,r.StartedAt,r.FinishedAt,DATEDIFF(second,r.StartedAt,COALESCE(r.FinishedAt,SYSUTCDATETIME())) AS DurationSeconds,
  r.ErrorMessage,r.TriggeredBy
FROM app.SyncRun r JOIN dbo.Dataset d ON d.DatasetId=r.DatasetId;
GO
CREATE OR ALTER VIEW app.vw_SyncStatus AS
SELECT d.DatasetId,d.DatasetCode,d.DataKind,d.ObservedThrough,
  (SELECT MAX(p.TradeDate) FROM dbo.DailyPrice p WHERE p.DatasetId=d.DatasetId) AS LastStoredSession,
  (SELECT COUNT_BIG(*) FROM dbo.DailyPrice p WHERE p.DatasetId=d.DatasetId) AS StoredObservations,
  (SELECT COUNT(DISTINCT p.StockId) FROM dbo.DailyPrice p WHERE p.DatasetId=d.DatasetId) AS InstrumentsStored,
  s.AutoEnabled,s.IntervalMinutes,s.BackfillStartDate,s.UpdatedAt AS SettingsUpdatedAt,
  (SELECT TOP(1) r.SyncRunId FROM app.SyncRun r WHERE r.DatasetId=d.DatasetId ORDER BY r.SyncRunId DESC) AS LastSyncRunId,
  (SELECT TOP(1) r.Status FROM app.SyncRun r WHERE r.DatasetId=d.DatasetId ORDER BY r.SyncRunId DESC) AS LastSyncStatus,
  (SELECT MAX(r.FinishedAt) FROM app.SyncRun r WHERE r.DatasetId=d.DatasetId AND r.Status IN('SUCCESS','PARTIAL')) AS LastSuccessfulSyncAt,
  (SELECT COUNT(*) FROM app.SyncRun r WHERE r.DatasetId=d.DatasetId AND r.Status='RUNNING') AS RunningSyncs,
  (SELECT COUNT(*) FROM app.ProviderInstrument WHERE IsEnabled=1) AS EnabledTickers
FROM dbo.Dataset d LEFT JOIN app.SyncSettings s ON s.DatasetId=d.DatasetId
WHERE d.DataKind='REAL_MARKET';
GO
CREATE OR ALTER VIEW app.vw_WorkerStatus AS
SELECT WorkerName,LastSeenAt,Status,Note,DATEDIFF(second,LastSeenAt,SYSUTCDATETIME()) AS SecondsSinceHeartbeat FROM app.WorkerHeartbeat;
GO
------------------------------------------------------------------ 6. Query-library runner (allowlisted, parameterised, owner context for dynamic SQL)
-- SQL text comes from app.QueryLibrary (DBA-seeded, CHECK-restricted to SELECT/WITH). The client sends only a
-- QueryId and typed parameter values; values reach sp_executesql as parameters and are never concatenated.
CREATE OR ALTER PROCEDURE app.usp_RunLibraryQuery
 @QueryId varchar(10),@ParamsJson nvarchar(max)=NULL,@MaxRows int=1000
WITH EXECUTE AS OWNER
AS
BEGIN
 SET NOCOUNT ON;
 IF @MaxRows IS NULL OR @MaxRows<1 OR @MaxRows>20000 THROW 53001,N'MaxRows must be between 1 and 20000.',1;
 DECLARE @sql nvarchar(max);
 SELECT @sql=SqlText FROM app.QueryLibrary WHERE QueryId=@QueryId;
 IF @sql IS NULL THROW 53002,N'Unknown query id.',1;
 DECLARE @DatasetId int=NULL,@Ticker varchar(20)=NULL,@FromDate date=NULL,@ToDate date=NULL,@AsOf date=NULL,
   @MinSessions int=NULL,@Factor decimal(9,4)=NULL,@RunCodeA varchar(70)=NULL,@RunCodeB varchar(70)=NULL,
   @MatchPattern varchar(40)=NULL,@Limit int=NULL;
 IF @ParamsJson IS NOT NULL AND LTRIM(RTRIM(@ParamsJson))<>N''
 BEGIN
  IF ISJSON(@ParamsJson)<>1 THROW 53001,N'ParamsJson must be a JSON object.',1;
  SELECT
   @DatasetId   = COALESCE((SELECT TRY_CONVERT(int,j.value) FROM OPENJSON(@ParamsJson) j WHERE j.[key]='dataset_id'),@DatasetId),
   @Ticker      = COALESCE((SELECT LEFT(LTRIM(RTRIM(j.value)),20) FROM OPENJSON(@ParamsJson) j WHERE j.[key]='ticker'),@Ticker),
   @FromDate    = COALESCE((SELECT TRY_CONVERT(date,j.value) FROM OPENJSON(@ParamsJson) j WHERE j.[key]='from_date'),@FromDate),
   @ToDate      = COALESCE((SELECT TRY_CONVERT(date,j.value) FROM OPENJSON(@ParamsJson) j WHERE j.[key]='to_date'),@ToDate),
   @AsOf        = COALESCE((SELECT TRY_CONVERT(date,j.value) FROM OPENJSON(@ParamsJson) j WHERE j.[key]='as_of'),@AsOf),
   @MinSessions = COALESCE((SELECT TRY_CONVERT(int,j.value) FROM OPENJSON(@ParamsJson) j WHERE j.[key]='min_sessions'),@MinSessions),
   @Factor      = COALESCE((SELECT TRY_CONVERT(decimal(9,4),j.value) FROM OPENJSON(@ParamsJson) j WHERE j.[key]='factor'),@Factor),
   @RunCodeA    = COALESCE((SELECT LEFT(LTRIM(RTRIM(j.value)),70) FROM OPENJSON(@ParamsJson) j WHERE j.[key]='run_code_a'),@RunCodeA),
   @RunCodeB    = COALESCE((SELECT LEFT(LTRIM(RTRIM(j.value)),70) FROM OPENJSON(@ParamsJson) j WHERE j.[key]='run_code_b'),@RunCodeB),
   @MatchPattern= COALESCE((SELECT LEFT(LTRIM(RTRIM(j.value)),40) FROM OPENJSON(@ParamsJson) j WHERE j.[key]='match_pattern'),@MatchPattern),
   @Limit       = COALESCE((SELECT TRY_CONVERT(int,j.value) FROM OPENJSON(@ParamsJson) j WHERE j.[key]='limit'),@Limit);
 END
 IF @Limit IS NULL OR @Limit<1 OR @Limit>1000 SET @Limit=50;
 SET ROWCOUNT @MaxRows;
 BEGIN TRY
   EXEC sp_executesql @sql,
     N'@DatasetId int,@Ticker varchar(20),@FromDate date,@ToDate date,@AsOf date,@MinSessions int,@Factor decimal(9,4),@RunCodeA varchar(70),@RunCodeB varchar(70),@MatchPattern varchar(40),@Limit int',
     @DatasetId=@DatasetId,@Ticker=@Ticker,@FromDate=@FromDate,@ToDate=@ToDate,@AsOf=@AsOf,@MinSessions=@MinSessions,
     @Factor=@Factor,@RunCodeA=@RunCodeA,@RunCodeB=@RunCodeB,@MatchPattern=@MatchPattern,@Limit=@Limit;
 END TRY
 BEGIN CATCH
   SET ROWCOUNT 0;
   BEGIN TRY EXEC sp_executesql N'IF @@TRANCOUNT>0 ROLLBACK TRANSACTION;' END TRY BEGIN CATCH END CATCH;
   THROW;
 END CATCH
 SET ROWCOUNT 0;
END
GO
------------------------------------------------------------------ 7. Read-only table and view browsers (metadata-driven, allowlisted)
CREATE OR ALTER PROCEDURE app.usp_BrowseTable
 @SchemaName sysname,@TableName sysname,@Offset int=0,@Limit int=50,@Search nvarchar(200)=NULL,
 @SortColumn sysname=NULL,@SortDesc bit=0
WITH EXECUTE AS OWNER
AS
BEGIN
 SET NOCOUNT ON;
 IF @Offset IS NULL OR @Offset<0 THROW 53003,N'Offset must be >= 0.',1;
 IF @Limit IS NULL OR @Limit<1 OR @Limit>200 SET @Limit=50;
 IF @SchemaName NOT IN('dbo','app') OR OBJECT_ID(QUOTENAME(@SchemaName)+'.'+QUOTENAME(@TableName),'U') IS NULL
   OR (@SchemaName='app' AND @TableName IN('ImportPreview','TransactionDemoLog'))
   THROW 53004,N'Table is not browsable through this interface.',1;
 IF @Search IS NOT NULL AND LEN(@Search)>200 THROW 53005,N'Search text is too long.',1;
 DECLARE @object nvarchar(300)=QUOTENAME(@SchemaName)+'.'+QUOTENAME(@TableName);
 DECLARE @cols TABLE(ColumnName sysname NOT NULL PRIMARY KEY,DataType sysname NOT NULL);
 INSERT @cols SELECT c.name,ty.name FROM sys.columns c JOIN sys.types ty ON ty.user_type_id=c.user_type_id
   WHERE c.object_id=OBJECT_ID(@object) AND c.is_computed=0 ORDER BY c.column_id;
 IF NOT EXISTS(SELECT 1 FROM @cols) THROW 53004,N'Table has no readable columns.',1;
 IF @SortColumn IS NOT NULL AND NOT EXISTS(SELECT 1 FROM @cols WHERE ColumnName=@SortColumn)
   THROW 53006,N'Unknown sort column.',1;
 DECLARE @pk TABLE(ColumnName sysname NOT NULL PRIMARY KEY,Ordinal int NOT NULL);
 INSERT @pk SELECT c.name,ic.key_ordinal FROM sys.index_columns ic
   JOIN sys.indexes i ON i.object_id=ic.object_id AND i.index_id=ic.index_id
   JOIN sys.columns c ON c.object_id=ic.object_id AND c.column_id=ic.column_id
   WHERE i.object_id=OBJECT_ID(@object) AND i.is_primary_key=1 AND ic.is_included_column=0;
 DECLARE @order nvarchar(max)=
   CASE WHEN @SortColumn IS NOT NULL THEN QUOTENAME(@SortColumn)+CASE WHEN @SortDesc=1 THEN N' DESC' ELSE N' ASC' END
        WHEN EXISTS(SELECT 1 FROM @pk) THEN (SELECT STRING_AGG(QUOTENAME(ColumnName),N',') WITHIN GROUP(ORDER BY Ordinal) FROM @pk)
        ELSE N'(SELECT NULL)' END;
 DECLARE @where nvarchar(max)=N'';
 IF @Search IS NOT NULL AND LTRIM(RTRIM(@Search))<>N''
   SELECT @where=N' WHERE ('+STRING_AGG('CONVERT(nvarchar(4000),'+QUOTENAME(ColumnName)+N') LIKE @p ESCAPE ''\''',N' OR ')+N')'
   FROM @cols WHERE DataType IN('varchar','nvarchar','char','nchar','int','bigint','smallint','tinyint','decimal','numeric','date','datetime','datetime2','bit','uniqueidentifier');
 DECLARE @select nvarchar(max)=(SELECT STRING_AGG(QUOTENAME(ColumnName),N',') WITHIN GROUP(ORDER BY ColumnName) FROM @cols);
 DECLARE @sql nvarchar(max)=N'SELECT @total=COUNT_BIG(*) FROM '+@object+@where+N';'+
   N'SELECT '+@select+N' FROM '+@object+@where+N' ORDER BY '+@order+N' OFFSET @offset ROWS FETCH NEXT @limit ROWS ONLY;';
 DECLARE @total bigint=0;
 DECLARE @pattern nvarchar(400)=N'%'+REPLACE(REPLACE(REPLACE(@Search,N'\',N'\\'),N'%',N'\%'),N'_',N'\_')+N'%';
 EXEC sp_executesql @sql,N'@total bigint OUTPUT,@p nvarchar(400),@offset int,@limit int',
   @total=@total OUTPUT,@p=@pattern,@offset=@Offset,@limit=@Limit;
 SELECT @total AS TotalRows;
END
GO
-- Preview a reporting view listed in app.ViewInfo (optional dataset filter when the view has a DatasetId column).
CREATE OR ALTER PROCEDURE app.usp_PreviewView
 @ViewName sysname,@Offset int=0,@Limit int=50,@DatasetId int=NULL
WITH EXECUTE AS OWNER
AS
BEGIN
 SET NOCOUNT ON;
 IF @Offset IS NULL OR @Offset<0 THROW 53003,N'Offset must be >= 0.',1;
 IF @Limit IS NULL OR @Limit<1 OR @Limit>200 SET @Limit=50;
 IF NOT EXISTS(SELECT 1 FROM app.ViewInfo WHERE ViewName=@ViewName) THROW 53007,N'View is not exposed for preview.',1;
 IF OBJECT_ID(@ViewName,'V') IS NULL THROW 53007,N'View does not exist.',1;
 DECLARE @cols TABLE(ColumnName sysname NOT NULL PRIMARY KEY);
 INSERT @cols SELECT name FROM sys.columns WHERE object_id=OBJECT_ID(@ViewName);
 DECLARE @filters nvarchar(max)=N'';
 IF @DatasetId IS NOT NULL AND EXISTS(SELECT 1 FROM @cols WHERE ColumnName='DatasetId')
    AND (SELECT SupportsDatasetFilter FROM app.ViewInfo WHERE ViewName=@ViewName)=1
    SET @filters=N' WHERE DatasetId=@ds';
 DECLARE @total bigint;
 DECLARE @target nvarchar(300)=QUOTENAME(PARSENAME(@ViewName,2))+N'.'+QUOTENAME(PARSENAME(@ViewName,1));
 DECLARE @sql nvarchar(max)=N'SELECT @total=COUNT_BIG(*) FROM '+@target+@filters+N';'+
   N'SELECT * FROM '+@target+@filters+N' ORDER BY (SELECT NULL) OFFSET @offset ROWS FETCH NEXT @limit ROWS ONLY;';
 EXEC sp_executesql @sql,N'@total bigint OUTPUT,@ds int,@offset int,@limit int',@total=@total OUTPUT,@ds=@DatasetId,@offset=@Offset,@limit=@Limit;
 SELECT @total AS TotalRows;
END
GO
-- Execute a curated user-defined function through SQL Server and return its scalar value or row count.
CREATE OR ALTER PROCEDURE app.usp_EvaluateFunction @FunctionName sysname,@ArgsJson nvarchar(max)=NULL
WITH EXECUTE AS OWNER
AS
BEGIN
 SET NOCOUNT ON;
 IF NOT EXISTS(SELECT 1 FROM app.FunctionInfo WHERE FunctionName=@FunctionName) THROW 53009,N'Function is not exposed.',1;
 IF @ArgsJson IS NOT NULL AND ISJSON(@ArgsJson)<>1 THROW 53001,N'ArgsJson must be a JSON object.',1;
 DECLARE @startPrice decimal(19,6)=NULL,@endPrice decimal(19,6)=NULL,@predReturn decimal(19,6)=NULL,@actualReturn decimal(19,6)=NULL,
   @indexId int=NULL,@datasetId int=NULL,@asOf date=NULL,@fromDate date=NULL,@toDate date=NULL,@result nvarchar(400)=NULL;
 SELECT @startPrice=TRY_CONVERT(decimal(19,6),j.value) FROM OPENJSON(@ArgsJson) j WHERE j.[key]='start_price';
 SELECT @endPrice=TRY_CONVERT(decimal(19,6),j.value) FROM OPENJSON(@ArgsJson) j WHERE j.[key]='end_price';
 SELECT @predReturn=TRY_CONVERT(decimal(19,6),j.value) FROM OPENJSON(@ArgsJson) j WHERE j.[key]='predicted_return';
 SELECT @actualReturn=TRY_CONVERT(decimal(19,6),j.value) FROM OPENJSON(@ArgsJson) j WHERE j.[key]='actual_return';
 SELECT @indexId=TRY_CONVERT(int,j.value) FROM OPENJSON(@ArgsJson) j WHERE j.[key]='index_id';
 SELECT @datasetId=TRY_CONVERT(int,j.value) FROM OPENJSON(@ArgsJson) j WHERE j.[key]='dataset_id';
 SELECT @asOf=TRY_CONVERT(date,j.value) FROM OPENJSON(@ArgsJson) j WHERE j.[key]='as_of';
 SELECT @fromDate=TRY_CONVERT(date,j.value) FROM OPENJSON(@ArgsJson) j WHERE j.[key]='from_date';
 SELECT @toDate=TRY_CONVERT(date,j.value) FROM OPENJSON(@ArgsJson) j WHERE j.[key]='to_date';
 IF @FunctionName='dbo.fn_CalculateReturn'
  SET @result=CONVERT(nvarchar(400),dbo.fn_CalculateReturn(@startPrice,@endPrice));
 ELSE IF @FunctionName='dbo.fn_CheckPredictionDirection'
  SET @result=CONVERT(nvarchar(400),dbo.fn_CheckPredictionDirection(@predReturn,@actualReturn));
 ELSE IF @FunctionName='dbo.fn_IndexMembersAsOf'
  SELECT @result=CONVERT(nvarchar(400),COUNT(*)) FROM dbo.fn_IndexMembersAsOf(@indexId,@asOf);
 ELSE IF @FunctionName='dbo.fn_PredictionEvaluation'
  SELECT @result=CONVERT(nvarchar(400),COUNT(*)) FROM dbo.fn_PredictionEvaluation(@asOf);
 ELSE IF @FunctionName='dbo.fn_ModelPerformance'
  SELECT @result=CONVERT(nvarchar(400),COUNT(*)) FROM dbo.fn_ModelPerformance(@asOf,@fromDate,@toDate);
 ELSE IF @FunctionName='app.fn_MarketInstruments'
  SELECT @result=CONVERT(nvarchar(400),COUNT(*)) FROM app.fn_MarketInstruments(@datasetId);
 ELSE IF @FunctionName='app.fn_PriceHistory'
  SELECT @result=CONVERT(nvarchar(400),COUNT(*)) FROM app.fn_PriceHistory(@datasetId,NULL);
 ELSE IF @FunctionName='app.fn_MarketBreadth'
  SELECT @result=CONVERT(nvarchar(400),COUNT(*)) FROM app.fn_MarketBreadth(@datasetId);
 ELSE THROW 53009,N'Function has no execution handler.',1;
 SELECT @FunctionName AS FunctionName,@ArgsJson AS ArgumentsJson,@result AS ScalarResult,
   N'Computed by SQL Server; the browser only formats the returned value.' AS Note;
END
GO
------------------------------------------------------------------ 8. Integrity and transaction demonstrations (every write is rolled back)
-- Each negative case provokes a real constraint on the real table inside a transaction, records the
-- SQL Server error number, and rolls back. The only durable write is @Case='COMMIT' into
-- app.TransactionDemoLog, an explicitly designated sandbox table.
CREATE OR ALTER PROCEDURE app.usp_IntegrityDemo @Case varchar(20)
AS
BEGIN
 SET NOCOUNT ON; SET XACT_ABORT OFF;
 IF @Case NOT IN('PK','FK','UNIQUE','NOTNULL','CHECK','DEFAULT','COMMIT','ROLLBACK')
   THROW 53008,N'Unknown integrity demonstration.',1;
 DECLARE @Expected int=NULL,@Observed int=NULL,@Detail nvarchar(800)=NULL,@Committed int=0;
 IF @Case='PK'
 BEGIN
  SET @Expected=2627;
  BEGIN TRY
    BEGIN TRANSACTION;
      INSERT dbo.Market(MarketId,MarketCode,MarketName,CurrencyCode) VALUES(1,'PK_DEMO',N'Duplicate primary key','VND');
    ROLLBACK TRANSACTION;
    SET @Observed=0; SET @Detail=N'The insert unexpectedly succeeded.';
  END TRY
  BEGIN CATCH
    SET @Observed=ERROR_NUMBER(); SET @Detail=ERROR_MESSAGE();
    IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
  END CATCH
  SET @Detail=N'PRIMARY KEY PK_Market rejects a second row with MarketId = 1. ' + COALESCE(@Detail,N'');
 END
 ELSE IF @Case='FK'
 BEGIN
  SET @Expected=547;
  BEGIN TRY
    BEGIN TRANSACTION;
      INSERT dbo.Stock(StockId,MarketId,Ticker,CompanyName,IsSynthetic) VALUES(90001,999999,'NO_MARKET',NULL,1);
    ROLLBACK TRANSACTION;
    SET @Observed=0; SET @Detail=N'The insert unexpectedly succeeded.';
  END TRY
  BEGIN CATCH
    SET @Observed=ERROR_NUMBER(); SET @Detail=ERROR_MESSAGE();
    IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
  END CATCH
  SET @Detail=N'FOREIGN KEY FK_Stock_Market rejects a MarketId that does not exist. ' + COALESCE(@Detail,N'');
 END
 ELSE IF @Case='UNIQUE'
 BEGIN
  SET @Expected=2627;
  BEGIN TRY
    BEGIN TRANSACTION;
      INSERT dbo.Market(MarketId,MarketCode,MarketName,CurrencyCode) VALUES(90002,'DEMO',N'Duplicate market code','VND');
    ROLLBACK TRANSACTION;
    SET @Observed=0; SET @Detail=N'The insert unexpectedly succeeded.';
  END TRY
  BEGIN CATCH
    SET @Observed=ERROR_NUMBER(); SET @Detail=ERROR_MESSAGE();
    IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
  END CATCH
  SET @Detail=N'UNIQUE constraint UQ_Market_Code rejects a duplicated market code. ' + COALESCE(@Detail,N'');
 END
 ELSE IF @Case='NOTNULL'
 BEGIN
  SET @Expected=515;
  BEGIN TRY
    BEGIN TRANSACTION;
      INSERT dbo.Market(MarketId,MarketCode,MarketName,CurrencyCode) VALUES(90003,'NN_DEMO',NULL,'VND');
    ROLLBACK TRANSACTION;
    SET @Observed=0; SET @Detail=N'The insert unexpectedly succeeded.';
  END TRY
  BEGIN CATCH
    SET @Observed=ERROR_NUMBER(); SET @Detail=ERROR_MESSAGE();
    IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
  END CATCH
  SET @Detail=N'NOT NULL on dbo.Market.MarketName rejects a missing name. ' + COALESCE(@Detail,N'');
 END
 ELSE IF @Case='CHECK'
 BEGIN
  SET @Expected=547;
  BEGIN TRY
    BEGIN TRANSACTION;
      INSERT dbo.Dataset(DatasetId,DatasetCode,MarketId,DataKind,PriceBasis,PriceUnit,ObservedThrough,ManifestPath,ProvenanceNote,AdjustmentBasis,RightsStatus)
      VALUES(90010,'CHECK_DEMO',1,'NOT_A_KIND','SOURCE_CLOSE',N'x','2025-01-01',N'm',N'check demo','UNADJUSTED','SYNTHETIC_OWN');
    ROLLBACK TRANSACTION;
    SET @Observed=0; SET @Detail=N'The insert unexpectedly succeeded.';
  END TRY
  BEGIN CATCH
    SET @Observed=ERROR_NUMBER(); SET @Detail=ERROR_MESSAGE();
    IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
  END CATCH
  SET @Detail=N'CHECK constraint CK_Dataset_Kind rejects an unsupported data kind. ' + COALESCE(@Detail,N'');
 END
 ELSE IF @Case='DEFAULT'
 BEGIN
  SET @Expected=0;
  DECLARE @status varchar(6),@received int,@started datetime2(0);
  BEGIN TRY
    BEGIN TRANSACTION;
      INSERT dbo.ImportBatch(DatasetId,SourceKind,SourceLabel) VALUES(1,'LEGACY_MIGRATION',N'DEFAULT demonstration');
      SELECT TOP(1) @status=Status,@received=RowsReceived,@started=StartedAt FROM dbo.ImportBatch WHERE DatasetId=1 AND SourceLabel=N'DEFAULT demonstration';
    ROLLBACK TRANSACTION;
    SET @Observed=0;
    SET @Detail=CONCAT(N'DEFAULT values applied: Status=',@status,N', RowsReceived=',@received,N', StartedAt=',CONVERT(varchar(19),@started,120),N'. The row was rolled back.');
  END TRY
  BEGIN CATCH
    SET @Observed=ERROR_NUMBER(); SET @Detail=ERROR_MESSAGE();
    IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
  END CATCH
 END
 ELSE IF @Case='COMMIT'
 BEGIN
  SET @Expected=0;
  BEGIN TRY
    BEGIN TRANSACTION;
      INSERT app.TransactionDemoLog(DemoKey,Note) VALUES('WORKSTATION-DEMO',N'Committed by the integrity screen');
      SET @Committed=SCOPE_IDENTITY();
    COMMIT TRANSACTION;
    SET @Observed=0;
    SET @Detail=CONCAT(N'TRANSACTION committed: demo row ',@Committed,N' exists durably in app.TransactionDemoLog.');
  END TRY
  BEGIN CATCH
    SET @Observed=ERROR_NUMBER(); SET @Detail=ERROR_MESSAGE();
    IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
  END CATCH
 END
 ELSE IF @Case='ROLLBACK'
 BEGIN
  SET @Expected=0;
  DECLARE @before int=(SELECT COUNT(*) FROM app.TransactionDemoLog);
  BEGIN TRY
    BEGIN TRANSACTION;
      INSERT app.TransactionDemoLog(DemoKey,Note) VALUES('WORKSTATION-ROLLBACK',N'This row must never persist');
    ROLLBACK TRANSACTION;
    SET @Observed=0;
    SET @Detail=CONCAT(N'TRANSACTION rolled back: the inserted row was discarded; rows before=',@before,N', rows after=',(SELECT COUNT(*) FROM app.TransactionDemoLog),N'.');
  END TRY
  BEGIN CATCH
    SET @Observed=ERROR_NUMBER(); SET @Detail=ERROR_MESSAGE();
    IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
  END CATCH
 END
 SELECT @Case AS DemoCase,@Expected AS ExpectedErrorNumber,@Observed AS ObservedErrorNumber,
   CONVERT(bit,CASE WHEN @Observed=@Expected THEN 1 ELSE 0 END) AS OutcomeAsExpected,
   @Detail AS Detail;
END
GO
------------------------------------------------------------------ 8b. Row-level pre-validation for the two-step import
-- Mirrors the rejection rules of dbo.usp_ImportDailyPrices so the preview shows what the authoritative load
-- will do. The authoritative enforcement remains in dbo.usp_ImportDailyPrices; this procedure never writes data.
CREATE OR ALTER PROCEDURE app.usp_PreviewImport @DatasetId int,@StageKey uniqueidentifier
AS
BEGIN
 SET NOCOUNT ON;
 IF NOT EXISTS(SELECT 1 FROM dbo.Dataset WHERE DatasetId=@DatasetId) THROW 53012,N'Dataset does not exist.',1;
 DECLARE @MarketId int,@Observed date;
 SELECT @MarketId=MarketId,@Observed=ObservedThrough FROM dbo.Dataset WHERE DatasetId=@DatasetId;
 DECLARE @C TABLE(RowNumber int NOT NULL PRIMARY KEY,StockId int NULL,TradeDate date NULL,O decimal(38,12) NULL,
   H decimal(38,12) NULL,L decimal(38,12) NULL,Cn decimal(38,12) NULL,V bigint NULL,Reason varchar(24) NULL,
   Detail nvarchar(400) NULL,Raw nvarchar(1000) NOT NULL);
 INSERT @C(RowNumber,StockId,TradeDate,O,H,L,Cn,V,Raw)
 SELECT g.RowNumber,s.StockId,TRY_CONVERT(date,LTRIM(RTRIM(g.TradeDate)),23),
   TRY_CONVERT(decimal(38,12),LTRIM(RTRIM(g.OpenPrice))),TRY_CONVERT(decimal(38,12),LTRIM(RTRIM(g.HighPrice))),
   TRY_CONVERT(decimal(38,12),LTRIM(RTRIM(g.LowPrice))),TRY_CONVERT(decimal(38,12),LTRIM(RTRIM(g.ClosePrice))),
   TRY_CONVERT(bigint,LTRIM(RTRIM(g.Volume))),
   LEFT(CONCAT(g.Ticker,N'|',g.TradeDate,N'|',g.OpenPrice,N'|',g.HighPrice,N'|',g.LowPrice,N'|',g.ClosePrice,N'|',g.Volume),1000)
 FROM stg.DailyPriceImport g LEFT JOIN dbo.Stock s ON s.MarketId=@MarketId AND s.Ticker=LTRIM(RTRIM(g.Ticker))
 WHERE g.StageKey=@StageKey;
 UPDATE @C SET Reason='UNKNOWN_TICKER' WHERE Reason IS NULL AND StockId IS NULL;
 UPDATE @C SET Reason='BAD_DATE' WHERE Reason IS NULL AND TradeDate IS NULL;
 UPDATE @C SET Reason='BAD_NUMBER',Detail=N'Price or volume is not a number, out of range, or has more than 6 decimals.'
  WHERE Reason IS NULL AND (O IS NULL OR H IS NULL OR L IS NULL OR Cn IS NULL OR V IS NULL
   OR ROUND(O,6)<>O OR ROUND(H,6)<>H OR ROUND(L,6)<>L OR ROUND(Cn,6)<>Cn
   OR ABS(O)>9999999999999.999999 OR ABS(H)>9999999999999.999999 OR ABS(L)>9999999999999.999999 OR ABS(Cn)>9999999999999.999999);
 UPDATE @C SET Reason='NEGATIVE_VOLUME' WHERE Reason IS NULL AND V<0;
 UPDATE @C SET Reason='OHLC_INVALID' WHERE Reason IS NULL AND (O<=0 OR H<=0 OR L<=0 OR Cn<=0 OR H<O OR H<Cn OR H<L OR L>O OR L>Cn);
 UPDATE c SET Reason='NOT_TRADING_DAY' FROM @C c WHERE c.Reason IS NULL
   AND NOT EXISTS(SELECT 1 FROM dbo.TradingDay td WHERE td.DatasetId=@DatasetId AND td.TradeDate=c.TradeDate);
 UPDATE @C SET Reason='BEYOND_OBSERVED' WHERE Reason IS NULL AND TradeDate>@Observed;
 UPDATE c SET Reason='CONFLICT_IN_FILE',Detail=N'The same (ticker, date) key appears with different values.'
  FROM @C c JOIN (SELECT StockId,TradeDate FROM @C WHERE Reason IS NULL GROUP BY StockId,TradeDate
    HAVING COUNT(*)>1 AND (MIN(O)<>MAX(O) OR MIN(H)<>MAX(H) OR MIN(L)<>MAX(L) OR MIN(Cn)<>MAX(Cn) OR MIN(V)<>MAX(V))) k
    ON k.StockId=c.StockId AND k.TradeDate=c.TradeDate WHERE c.Reason IS NULL;
 UPDATE c SET Reason='CONFLICT_EXISTING',Detail=N'The (ticker, date) key already exists with different values.'
  FROM @C c JOIN dbo.DailyPrice e ON e.DatasetId=@DatasetId AND e.StockId=c.StockId AND e.TradeDate=c.TradeDate
  WHERE c.Reason IS NULL AND (e.OpenPrice<>c.O OR e.HighPrice<>c.H OR e.LowPrice<>c.L OR e.ClosePrice<>c.Cn OR e.Volume<>c.V);
 UPDATE c SET Reason='ALREADY_PRESENT',Detail=N'Identical to the stored row; it will not be duplicated.'
  FROM @C c WHERE c.Reason IS NULL
   AND EXISTS(SELECT 1 FROM dbo.DailyPrice e WHERE e.DatasetId=@DatasetId AND e.StockId=c.StockId AND e.TradeDate=c.TradeDate);
 SELECT RowNumber,Reason AS ReasonCode,Detail AS ReasonDetail,Raw AS RawRecord FROM @C ORDER BY RowNumber;
 SELECT (SELECT COUNT(*) FROM @C) AS TotalRows,
        (SELECT COUNT(*) FROM @C WHERE Reason IS NULL) AS RowsToInsert,
        (SELECT COUNT(*) FROM @C WHERE Reason='ALREADY_PRESENT') AS RowsAlreadyPresent,
        (SELECT COUNT(*) FROM @C WHERE Reason IS NOT NULL AND Reason<>'ALREADY_PRESENT') AS RowsRejected;
END
GO
------------------------------------------------------------------ 9. Market-data bootstrap and synchronization bookkeeping
-- Names come from the provider (or an explicit operator list); none is invented here.
CREATE OR ALTER PROCEDURE app.usp_EnsureMarket
 @MarketCode varchar(12),@MarketName nvarchar(120),@CurrencyCode char(3),
 @DatasetCode varchar(80),@PriceUnit nvarchar(100),@ProvenanceNote nvarchar(1000),
 @ObservedThrough date,@TickersJson nvarchar(max),@DatesJson nvarchar(max),
 @BackfillStartDate date=NULL
AS
BEGIN
 SET NOCOUNT ON;
 IF @TickersJson IS NULL OR ISJSON(@TickersJson)<>1 OR @DatesJson IS NULL OR ISJSON(@DatesJson)<>1
   THROW 53011,N'TickersJson and DatesJson must be JSON arrays.',1;
 IF @ObservedThrough IS NULL THROW 53011,N'ObservedThrough is required.',1;
 DECLARE @MarketId int=(SELECT MarketId FROM dbo.Market WHERE MarketCode=@MarketCode);
 IF @MarketId IS NULL
 BEGIN
  SELECT @MarketId=ISNULL(MAX(MarketId),0)+1 FROM dbo.Market;
  INSERT dbo.Market(MarketId,MarketCode,MarketName,CurrencyCode) VALUES(@MarketId,@MarketCode,@MarketName,@CurrencyCode);
 END
 DECLARE @T TABLE(Ticker varchar(20) NOT NULL PRIMARY KEY,CompanyName nvarchar(200) NULL);
 INSERT @T
 SELECT LEFT(UPPER(LTRIM(RTRIM(CASE WHEN j.[type]=5 THEN JSON_VALUE(j.[value],'$.code') ELSE j.[value] END))),20),
        NULLIF(LEFT(LTRIM(RTRIM(CASE WHEN j.[type]=5 THEN JSON_VALUE(j.[value],'$.name') ELSE N'' END)),200),N'')
  FROM OPENJSON(@TickersJson) j
 WHERE (CASE WHEN j.[type]=5 THEN JSON_VALUE(j.[value],'$.code') ELSE j.[value] END) LIKE '[A-Za-z0-9]%';
 DECLARE @Next int=ISNULL((SELECT MAX(StockId) FROM dbo.Stock),0);
 INSERT dbo.Stock(StockId,MarketId,Ticker,CompanyName,IndustryId,IsSynthetic)
  SELECT @Next+ROW_NUMBER() OVER(ORDER BY t.Ticker),@MarketId,t.Ticker,t.CompanyName,NULL,0 FROM @T t
  WHERE NOT EXISTS(SELECT 1 FROM dbo.Stock s WHERE s.MarketId=@MarketId AND s.Ticker=t.Ticker);
 DECLARE @DatasetId int=(SELECT DatasetId FROM dbo.Dataset WHERE DatasetCode=@DatasetCode);
 IF @DatasetId IS NULL
 BEGIN
  SELECT @DatasetId=ISNULL(MAX(DatasetId),0)+1 FROM dbo.Dataset;
  INSERT dbo.Dataset(DatasetId,DatasetCode,MarketId,DataKind,PriceBasis,PriceUnit,ObservedThrough,ManifestPath,ProvenanceNote,AdjustmentBasis,RightsStatus,UniverseIndexId)
  VALUES(@DatasetId,@DatasetCode,@MarketId,'REAL_MARKET','SOURCE_CLOSE',@PriceUnit,@ObservedThrough,
         N'VNDirect public API v4 (/stock_prices, /stocks)',@ProvenanceNote,'UNADJUSTED','PUBLIC_ENDPOINT_RIGHTS_UNVERIFIED',NULL);
 END
 ELSE
  UPDATE dbo.Dataset SET ObservedThrough=@ObservedThrough,ProvenanceNote=@ProvenanceNote
   WHERE DatasetId=@DatasetId AND DataKind='REAL_MARKET' AND ObservedThrough<@ObservedThrough;
 INSERT dbo.TradingDay(DatasetId,TradeDate)
  SELECT DISTINCT @DatasetId,TRY_CONVERT(date,j.[value]) FROM OPENJSON(@DatesJson) j
  WHERE TRY_CONVERT(date,j.[value]) IS NOT NULL
    AND NOT EXISTS(SELECT 1 FROM dbo.TradingDay t WHERE t.DatasetId=@DatasetId AND t.TradeDate=TRY_CONVERT(date,j.[value]));
 DECLARE @MaxDay date=(SELECT MAX(TradeDate) FROM dbo.TradingDay WHERE DatasetId=@DatasetId);
 IF @MaxDay IS NOT NULL AND @MaxDay>@ObservedThrough
  UPDATE dbo.Dataset SET ObservedThrough=@MaxDay WHERE DatasetId=@DatasetId AND DataKind='REAL_MARKET';
 IF NOT EXISTS(SELECT 1 FROM app.SyncSettings WHERE DatasetId=@DatasetId)
  INSERT app.SyncSettings(DatasetId,AutoEnabled,IntervalMinutes,BackfillStartDate)
  VALUES(@DatasetId,1,60,COALESCE(@BackfillStartDate,CONVERT(date,'2024-01-01')));
 SELECT @DatasetId AS DatasetId,@MarketId AS MarketId,
   (SELECT COUNT(*) FROM dbo.Stock WHERE MarketId=@MarketId) AS Instruments,
   (SELECT COUNT(*) FROM dbo.TradingDay WHERE DatasetId=@DatasetId) AS Sessions,
   (SELECT ObservedThrough FROM dbo.Dataset WHERE DatasetId=@DatasetId) AS ObservedThrough;
END
GO
CREATE OR ALTER PROCEDURE app.usp_SetSyncSettings @DatasetId int,@AutoEnabled bit,@IntervalMinutes int,@BackfillStartDate date
AS
BEGIN
 SET NOCOUNT ON;
 IF NOT EXISTS(SELECT 1 FROM dbo.Dataset WHERE DatasetId=@DatasetId AND DataKind='REAL_MARKET') THROW 53013,N'Settings apply only to a real-market dataset.',1;
 IF @IntervalMinutes IS NULL OR @IntervalMinutes<5 OR @IntervalMinutes>1440 THROW 53014,N'Interval must be between 5 and 1440 minutes.',1;
 IF @BackfillStartDate IS NULL OR @BackfillStartDate>CONVERT(date,SYSUTCDATETIME()) THROW 53015,N'Backfill start date must not be in the future.',1;
 UPDATE app.SyncSettings SET AutoEnabled=@AutoEnabled,IntervalMinutes=@IntervalMinutes,BackfillStartDate=@BackfillStartDate,
   UpdatedAt=SYSUTCDATETIME(),UpdatedBy=SUSER_SNAME()
  WHERE DatasetId=@DatasetId;
 IF @@ROWCOUNT=0
  INSERT app.SyncSettings(DatasetId,AutoEnabled,IntervalMinutes,BackfillStartDate) VALUES(@DatasetId,@AutoEnabled,@IntervalMinutes,@BackfillStartDate);
 SELECT DatasetId,AutoEnabled,IntervalMinutes,BackfillStartDate,UpdatedAt,UpdatedBy FROM app.SyncSettings WHERE DatasetId=@DatasetId;
END
GO
-- Sync-run lifecycle. The provider client in the backend supplies the numbers; these procedures own state.
CREATE OR ALTER PROCEDURE app.usp_StartSyncRun @DatasetId int,@Mode varchar(12),@Provider varchar(60),
 @RequestedFrom date,@RequestedTo date,@TickersRequested int
AS
BEGIN
 SET NOCOUNT ON;
 IF @Mode NOT IN('MANUAL','BACKFILL','SCHEDULED') THROW 53017,N'Unknown sync mode.',1;
 IF NOT EXISTS(SELECT 1 FROM dbo.Dataset WHERE DatasetId=@DatasetId AND DataKind='REAL_MARKET') THROW 53013,N'Sync applies only to a real-market dataset.',1;
 -- Failure recovery: a run left RUNNING by a crashed worker is closed automatically after 30 minutes so the
 -- next attempt is not blocked forever (the unique index allows only one RUNNING row per dataset).
 UPDATE app.SyncRun SET Status='FAILED',FinishedAt=SYSUTCDATETIME(),
   ErrorMessage=N'Closed automatically: the worker did not finish this run within 30 minutes.'
  WHERE DatasetId=@DatasetId AND Status='RUNNING' AND StartedAt<DATEADD(minute,-30,SYSUTCDATETIME());
 DECLARE @Id int;
 BEGIN TRY
  INSERT app.SyncRun(DatasetId,Mode,Status,Provider,RequestedFrom,RequestedTo,TickersRequested)
  VALUES(@DatasetId,@Mode,'RUNNING',@Provider,@RequestedFrom,@RequestedTo,ISNULL(@TickersRequested,0));
  SET @Id=SCOPE_IDENTITY();
 END TRY
 BEGIN CATCH
  IF ERROR_NUMBER() IN(2601,2627) THROW 53018,N'A synchronization is already running for this dataset.',1;
  THROW;
 END CATCH
 SELECT @Id AS SyncRunId;
END
GO
CREATE OR ALTER PROCEDURE app.usp_FinishSyncRun @SyncRunId int,@Status varchar(12),@TickersSucceeded int,
 @RowsFetched int,@RowsInserted int,@RowsAlreadyPresent int,@RowsRejected int,@BatchId int=NULL,@ErrorMessage nvarchar(1000)=NULL
AS
BEGIN
 SET NOCOUNT ON;
 IF @Status NOT IN('SUCCESS','PARTIAL','FAILED','SKIPPED') THROW 53019,N'Unknown final sync status.',1;
 IF @Status='FAILED' AND NULLIF(LTRIM(RTRIM(@ErrorMessage)),N'') IS NULL THROW 53020,N'A failed run needs an error message.',1;
 UPDATE app.SyncRun SET Status=@Status,TickersSucceeded=ISNULL(@TickersSucceeded,0),RowsFetched=ISNULL(@RowsFetched,0),
   RowsInserted=ISNULL(@RowsInserted,0),RowsAlreadyPresent=ISNULL(@RowsAlreadyPresent,0),RowsRejected=ISNULL(@RowsRejected,0),
   BatchId=@BatchId,FinishedAt=SYSUTCDATETIME(),ErrorMessage=LEFT(@ErrorMessage,1000)
  WHERE SyncRunId=@SyncRunId AND Status='RUNNING';
 IF @@ROWCOUNT=0 THROW 53021,N'Only a running sync can be finished.',1;
 SELECT SyncRunId,Status,RowsInserted,RowsAlreadyPresent,RowsRejected,FinishedAt FROM app.SyncRun WHERE SyncRunId=@SyncRunId;
END
GO
CREATE OR ALTER PROCEDURE app.usp_Heartbeat @WorkerName varchar(40),@Status varchar(20),@Note nvarchar(400)=NULL
AS
BEGIN
 SET NOCOUNT ON;
 IF @Status NOT IN('STARTING','IDLE','SYNCING','STOPPED','ERROR') THROW 53022,N'Unknown worker status.',1;
 UPDATE app.WorkerHeartbeat SET LastSeenAt=SYSUTCDATETIME(),Status=@Status,Note=@Note WHERE WorkerName=@WorkerName;
 IF @@ROWCOUNT=0
  INSERT app.WorkerHeartbeat(WorkerName,LastSeenAt,Status,Note) VALUES(@WorkerName,SYSUTCDATETIME(),@Status,@Note);
 SELECT WorkerName,Status,LastSeenAt FROM app.WorkerHeartbeat WHERE WorkerName=@WorkerName;
END
GO
------------------------------------------------------------------ 10. Index demonstration: same rows, two access paths
CREATE OR ALTER PROCEDURE app.usp_IndexDemo @Mode varchar(10),@DatasetId int
AS
BEGIN
 SET NOCOUNT ON;
 IF @Mode NOT IN('INDEXED','SCAN') THROW 53016,N'Mode must be INDEXED or SCAN.',1;
 IF NOT EXISTS(SELECT 1 FROM dbo.Dataset WHERE DatasetId=@DatasetId) THROW 53012,N'Dataset does not exist.',1;
 DECLARE @t0 datetime2(7)=SYSDATETIME(),@rows bigint,@checksum decimal(38,6);
 IF @Mode='INDEXED'
  SELECT @rows=COUNT_BIG(*),@checksum=SUM(CONVERT(decimal(38,6),p.ClosePrice))
   FROM dbo.DailyPrice p WITH(INDEX(IX_DailyPrice_Date))
   WHERE p.DatasetId=@DatasetId AND p.TradeDate>='2025-01-01';
 ELSE
  SELECT @rows=COUNT_BIG(*),@checksum=SUM(CONVERT(decimal(38,6),p.ClosePrice))
   FROM dbo.DailyPrice p WITH(INDEX(0))
   WHERE p.DatasetId=@DatasetId AND p.TradeDate>='2025-01-01';
 SELECT @Mode AS AccessPath,@rows AS RowsRead,@checksum AS ChecksumValue,DATEDIFF(microsecond,@t0,SYSDATETIME())/1000.0 AS ElapsedMsInsideSql,
        DB_NAME() AS DatabaseName,CONVERT(varchar(40),SERVERPROPERTY('ProductVersion')) AS EngineVersion;
END
GO
------------------------------------------------------------------ 11. Grants for the least-privilege application roles
-- Reader (ml_app_reader -> ml_research_analyst): app.* views and read-only procedures only; no base table.
GRANT SELECT ON app.vw_Dashboard TO ml_research_analyst;
GRANT SELECT ON app.vw_TableCatalog TO ml_research_analyst;
GRANT SELECT ON app.vw_ColumnCatalog TO ml_research_analyst;
GRANT SELECT ON app.vw_ConstraintCatalog TO ml_research_analyst;
GRANT SELECT ON app.vw_IndexCatalog TO ml_research_analyst;
GRANT SELECT ON app.vw_RelationshipCatalog TO ml_research_analyst;
GRANT SELECT ON app.vw_ObjectCatalog TO ml_research_analyst;
GRANT SELECT ON app.vw_QueryLibrary TO ml_research_analyst;
GRANT SELECT ON app.vw_ProcedureCatalog TO ml_research_analyst;
GRANT SELECT ON app.vw_FunctionCatalog TO ml_research_analyst;
GRANT SELECT ON app.vw_ViewCatalog TO ml_research_analyst;
GRANT SELECT ON app.vw_SyncRun TO ml_research_analyst;
GRANT SELECT ON app.vw_SyncStatus TO ml_research_analyst;
GRANT SELECT ON app.vw_WorkerStatus TO ml_research_analyst;
GRANT SELECT ON app.fn_MarketInstruments TO ml_research_analyst;
GRANT SELECT ON app.fn_PriceHistory TO ml_research_analyst;
GRANT SELECT ON app.fn_MarketBreadth TO ml_research_analyst;
GRANT EXECUTE ON app.usp_RunLibraryQuery TO ml_research_analyst;
GRANT EXECUTE ON app.usp_BrowseTable TO ml_research_analyst;
GRANT EXECUTE ON app.usp_PreviewView TO ml_research_analyst;
GRANT EXECUTE ON app.usp_EvaluateFunction TO ml_research_analyst;
GRANT SELECT ON app.TransactionDemoLog TO ml_research_analyst;
-- Operator (ml_app_operator -> ml_data_operator): synchronization, import preview, demonstrations.
GRANT SELECT ON app.vw_Dashboard TO ml_data_operator;
GRANT SELECT ON app.vw_SyncStatus TO ml_data_operator;
GRANT SELECT ON app.vw_SyncRun TO ml_data_operator;
GRANT SELECT ON app.vw_WorkerStatus TO ml_data_operator;
GRANT SELECT ON app.vw_QueryLibrary TO ml_data_operator;
GRANT SELECT ON app.vw_ProcedureCatalog TO ml_data_operator;
GRANT SELECT ON app.vw_FunctionCatalog TO ml_data_operator;
GRANT SELECT ON app.vw_ViewCatalog TO ml_data_operator;
GRANT SELECT ON app.vw_TableCatalog TO ml_data_operator;
GRANT SELECT ON app.vw_ColumnCatalog TO ml_data_operator;
GRANT SELECT ON app.vw_ConstraintCatalog TO ml_data_operator;
GRANT SELECT ON app.vw_IndexCatalog TO ml_data_operator;
GRANT SELECT ON app.vw_RelationshipCatalog TO ml_data_operator;
GRANT SELECT ON app.vw_ObjectCatalog TO ml_data_operator;
GRANT SELECT ON app.fn_MarketInstruments TO ml_data_operator;
GRANT SELECT ON app.fn_PriceHistory TO ml_data_operator;
GRANT SELECT ON app.fn_MarketBreadth TO ml_data_operator;
GRANT EXECUTE ON app.usp_BrowseTable TO ml_data_operator;
GRANT EXECUTE ON app.usp_PreviewView TO ml_data_operator;
GRANT EXECUTE ON app.usp_EvaluateFunction TO ml_data_operator;
GRANT EXECUTE ON app.usp_IntegrityDemo TO ml_data_operator;
GRANT EXECUTE ON app.usp_IndexDemo TO ml_data_operator;
GRANT EXECUTE ON app.usp_EnsureMarket TO ml_data_operator;
GRANT EXECUTE ON app.usp_SetSyncSettings TO ml_data_operator;
GRANT EXECUTE ON app.usp_StartSyncRun TO ml_data_operator;
GRANT EXECUTE ON app.usp_FinishSyncRun TO ml_data_operator;
GRANT EXECUTE ON app.usp_Heartbeat TO ml_data_operator;
GRANT EXECUTE ON app.usp_PreviewImport TO ml_data_operator;
GRANT SELECT ON app.ProviderInstrument TO ml_data_operator;
GRANT SELECT,INSERT,DELETE ON app.ImportPreview TO ml_data_operator;
GO
PRINT N'MarketLab workstation API installed (schema app).';
GO
