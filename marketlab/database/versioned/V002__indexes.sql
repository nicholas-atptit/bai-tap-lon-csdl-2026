/* MarketLab - V002: indexes. Primary keys and UNIQUE constraints already create their own indexes;
   each index below serves a named access path of the application. */
SET NOCOUNT ON;
GO
-- Price history of one instrument (Market Data page, fn_PriceHistory, vw_LatestPrice).
CREATE INDEX IX_DailyPrice_Instrument ON dbo.DailyPrice(InstrumentId, DatasetId, TradeDate) INCLUDE (ClosePrice, Volume);
-- Cross-section of one session or date window (turnover ranking, industry performance).
CREATE INDEX IX_DailyPrice_Date ON dbo.DailyPrice(DatasetId, TradeDate) INCLUDE (ClosePrice, Volume);
CREATE INDEX IX_Instrument_Industry ON dbo.Instrument(IndustryId);
CREATE INDEX IX_SnapshotMember_Instrument ON dbo.IndexSnapshotMember(InstrumentId);
CREATE INDEX IX_SyncJobItem_Instrument ON ops.SyncJobItem(InstrumentId, JobId);
GO
-- Filtered unique indexes: business rules that a plain UNIQUE constraint cannot express.
SET QUOTED_IDENTIFIER ON; SET ANSI_NULLS ON;
GO
CREATE UNIQUE INDEX UX_Instrument_Isin ON dbo.Instrument(Isin) WHERE Isin IS NOT NULL;
-- The same file cannot be loaded twice into one dataset.
CREATE UNIQUE INDEX UX_ImportBatch_Upload ON ops.ImportBatch(DatasetId, ContentSha256) WHERE Status = 'LOADED' AND Channel = 'FILE_UPLOAD';
-- At most one synchronization runs per dataset.
CREATE UNIQUE INDEX UX_SyncJob_Running ON ops.SyncJob(DatasetId) WHERE Status = 'RUNNING';
CREATE UNIQUE INDEX UX_SyncJob_Batch ON ops.SyncJob(BatchId) WHERE BatchId IS NOT NULL;
-- At most one open revision per stored price.
CREATE UNIQUE INDEX UX_PriceRevision_Pending ON ops.PriceRevision(DatasetId, InstrumentId, TradeDate) WHERE Status = 'PENDING';
GO
