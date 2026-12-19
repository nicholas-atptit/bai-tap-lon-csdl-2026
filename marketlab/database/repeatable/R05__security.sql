/* MarketLab - least privilege. The application impersonates one of two database users for every request:
   the reader can only SELECT; the operator can additionally stage files and execute the write procedures.
   Neither can change the schema, delete business rows or write business tables directly. */
IF DATABASE_PRINCIPAL_ID('marketlab_reader') IS NULL CREATE ROLE marketlab_reader AUTHORIZATION dbo;
IF DATABASE_PRINCIPAL_ID('marketlab_operator') IS NULL CREATE ROLE marketlab_operator AUTHORIZATION dbo;
IF DATABASE_PRINCIPAL_ID('ml_reader') IS NULL CREATE USER ml_reader WITHOUT LOGIN;
IF DATABASE_PRINCIPAL_ID('ml_operator') IS NULL CREATE USER ml_operator WITHOUT LOGIN;
ALTER ROLE marketlab_reader ADD MEMBER ml_reader;
ALTER ROLE marketlab_reader ADD MEMBER ml_operator;
ALTER ROLE marketlab_operator ADD MEMBER ml_operator;
GO
GRANT SELECT ON SCHEMA::dbo TO marketlab_reader;
GRANT SELECT ON SCHEMA::ops TO marketlab_reader;
GRANT SELECT ON SCHEMA::app TO marketlab_reader;
GRANT SELECT ON SCHEMA::stg TO marketlab_reader;   -- Database Explorer shows every table
GRANT VIEW DEFINITION ON SCHEMA::dbo TO marketlab_reader;
GRANT VIEW DEFINITION ON SCHEMA::ops TO marketlab_reader;
GRANT VIEW DEFINITION ON SCHEMA::app TO marketlab_reader;
GRANT VIEW DEFINITION ON SCHEMA::stg TO marketlab_reader;
GRANT EXECUTE ON dbo.fn_ReturnPct TO marketlab_reader;   -- scalar functions need EXECUTE when called in a query
GRANT EXECUTE ON dbo.usp_CompareInstruments TO marketlab_reader;
GRANT EXECUTE ON dbo.usp_GetInstrumentSummary TO marketlab_reader;
GRANT SHOWPLAN TO marketlab_reader;
GO
GRANT SELECT, INSERT, DELETE ON stg.PriceImport TO marketlab_operator;
GRANT EXECUTE ON dbo.usp_ImportDailyPrices TO marketlab_operator;
GRANT EXECUTE ON ops.usp_StartSyncJob TO marketlab_operator;
GRANT EXECUTE ON ops.usp_FinishSyncJob TO marketlab_operator;
GRANT EXECUTE ON ops.usp_ResolvePriceRevision TO marketlab_operator;
GRANT EXECUTE ON ops.usp_LoadReferenceData TO marketlab_operator;
GRANT EXECUTE ON ops.usp_LoadMarketSeries TO marketlab_operator;
GRANT EXECUTE ON ops.usp_SetInstrumentTracking TO marketlab_operator;
GRANT EXECUTE ON app.usp_RunTransactionDemo TO marketlab_operator;
GRANT EXECUTE ON app.usp_IntegrityDemo TO marketlab_operator;
GRANT INSERT ON ops.SyncJobItem TO marketlab_operator;
GRANT UPDATE ON ops.SyncSchedule TO marketlab_operator;
GRANT UPDATE ON ops.WorkerHeartbeat TO marketlab_operator;
GO
/* Statements that must never succeed for application principals, even if a role is widened later. */
DENY DELETE ON dbo.DailyPrice TO marketlab_reader;
DENY INSERT, UPDATE ON dbo.DailyPrice TO marketlab_reader;
GO
