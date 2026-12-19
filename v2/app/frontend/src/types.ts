/** Response shapes of the FastAPI layer. Field names are the SQL column names (api.* objects), unchanged. NULL stays null: it is never shown as 0. */
export type N = number | null;
export interface Overview {
  Datasets: number; Stocks: number; PriceRows: number; TradingDays: number; ModelRuns: number; Predictions: number;
  ImportBatches: number; OpenImportBatches: number; FailedImportBatches: number; RejectedRows: number; LastPriceDate: string | null;
}
export interface Dataset {
  DatasetId: number; DatasetCode: string; MarketCode: string; CurrencyCode: string; DataKind: string; PriceBasis: string; PriceUnit: string;
  AdjustmentBasis: string; RightsStatus: string; ObservedThrough: string; UniverseIndexId: number | null; PriceRows: number;
  StocksWithPrices: number; TradingDays: number; FirstTradingDay: string | null; LastTradingDay: string | null; ModelRuns: number; ImportBatches: number;
}
export interface StockRow {
  StockId: number; Ticker: string; CompanyName: string | null; IndustryName: string | null; IsSynthetic: boolean;
  FirstObservedDate: string | null; LastObservedDate: string | null; PriceRows: number; InUniverseAsOf: boolean | null;
}
export interface Paged<T> { total: number; limit: number; offset: number; items: T[] }
export interface CalendarRow {
  TradeDate: string; IsoWeekday: number; StocksWithPrice: number; ExpectedMembers: N; MissingInUniverse: N; BeyondObserved: boolean;
}
export interface CalendarResponse { dataset_id: number; observed_through: string; has_universe: boolean; items: CalendarRow[] }
export interface SeriesRow {
  TradeDate: string; OpenPrice: N; HighPrice: N; LowPrice: N; ClosePrice: N; Volume: N; HasPrice: boolean; DailyReturnPct: N; Ma20: N; Ma50: N;
}
export interface SeriesSummary {
  Observations: number; MissingSessions: number; FirstDate: string | null; LastDate: string | null; FirstClose: N; LastClose: N; PeriodReturnPct: N;
  MeanDailyReturnPct: N; AnnualizedVolatilityPct: N; ValidReturnCount: number; MeanVolume: N; TotalVolume: N; LatestVolume: N; HighestClose: N;
  LowestClose: N; LatestMa20: N; LatestMa50: N;
}
export interface SeriesResponse {
  dataset_id: number; ticker: string; company: string | null; industry: string | null; summary: SeriesSummary; items: SeriesRow[];
  method: Record<string, string>;
}
export interface CompareSummary {
  Ticker: string; CommonDates: number; FirstDate: string; LastDate: string; FirstClose: number; LastClose: number; PeriodReturnPct: N;
  MaxIndex100: number; MinIndex100: number; MeanVolume: N;
}
export interface CompareRow { Ticker: string; TradeDate: string; ClosePrice: number; Index100: number }
export interface CompareResponse { dataset_id: number; summary: CompareSummary[]; items: CompareRow[] }
export interface ModelRun {
  RunId: number; RunCode: string; ModelCode: string; ModelName: string; DatasetId: number; DatasetCode: string; HorizonSessions: number;
  TrainStart: string; TrainEnd: string; ValidationEnd: string; Threshold: number; EvaluationClass: string; StoredPredictions: number;
}
export interface ForecastRow {
  Ticker: string; OriginDate: string; TargetDate: string; ProbabilityPositive: number; Threshold: number; EvalStatus: string;
  PredictedLabel: boolean | null; ActualLabel: boolean | null; ActualSourceCloseReturnPct: N; BrierContribution: N; LogLossContribution: N;
}
export interface ForecastResponse extends Paged<ForecastRow> { run: ModelRun; asof: string; by_status: { EvalStatus: string; n: number }[] }
export interface PerformanceRow {
  RunId: number; RunCode: string; ModelCode: string; DatasetCode: string; EvaluationClass: string; HorizonSessions: number; StoredRows: number;
  EvaluatedRows: number; ExcludedRows: number; ImmatureRows: number; BeyondObservedRows: number; MissingOriginPriceRows: number;
  MissingTargetPriceRows: number; EvaluationCoverage: N; Accuracy: N; BrierScore: N; NaturalLogLoss: N;
}
export interface QualityResponse {
  dataset: Dataset;
  coverage: { Ticker: string; ExpectationBasis: string | null; ExpectedSessions: N; ObservedExpected: N; MissingSessions: N; ObservedOutsideWindow: N; CoverageRatio: N }[];
  cell_classes: { CellClass: string; n: number }[];
  missing_cells: { Ticker: string; TradeDate: string }[];
}
export interface ImportBatch {
  BatchId: number; DatasetId: number; DatasetCode: string; SourceKind: string; SourceLabel: string; SourceSha256: string; Status: string;
  RowsReceived: number; RowsAccepted: number; RowsAlreadyPresent: number; RowsRejected: number; StartedAt: string; FinishedAt: string | null;
  FailureReason: string | null; RowsInDailyPrice: number; LedgerMatchesData: boolean;
}
export interface RejectsResponse {
  batch: ImportBatch; by_reason: { ReasonCode: string; RejectedRows: number }[];
  items: { RowNumber: number; ReasonCode: string; ReasonDetail: string | null; RawRecord: string }[];
}
export interface UploadResult {
  label: string;
  batch: { batch_id: number; status: string; rows_received: number; rows_accepted: number; rows_already_present: number; rows_rejected: number; sha256: string; failure_reason: string | null };
}
export interface SqlMapEntry { id: string; screen: string; method: string; path: string; role: string; objects: string[]; core: string[]; what: string }

/* ------------------------------------------------------------------ workstation (schema app) */
export interface DashboardRow {
  Instruments: number; MarketInstruments: number; Datasets: number; MarketDatasets: number; PriceObservations: number; MarketObservations: number;
  TradingDaysRepresented: number; MarketTradingDays: number; ModelRuns: number; Predictions: number; ImportBatches: number;
  FailedImportBatches: number; OpenImportBatches: number; RejectedRows: number; LastObservationDate: string | null;
  MarketLastObservationDate: string | null; LastImportAt: string | null; LastSuccessfulImportAt: string | null; EmptyMarketDatasets: number;
}
export interface InstrumentRow {
  DatasetId: number; DatasetCode: string; DataKind: string; PriceUnit: string; StockId: number; Ticker: string; CompanyName: string | null;
  Exchange: string | null; MarketName: string | null; IndustryName: string | null; FirstTradeDate: string | null; LastTradeDate: string | null;
  PriceRows: number; LastSessionDate: string | null; LastClose: N; PrevClose: N; ChangeAbs: N; ChangePct: N; LastVolume: N;
  LastBatchId: number | null; LastSourceKind: string | null; LastSourceLabel: string | null; LastSourceLoadedAt: string | null;
}
export interface PriceHistoryRow {
  DatasetId: number; DatasetCode: string; StockId: number; Ticker: string; CompanyName: string | null; TradeDate: string;
  OpenPrice: N; HighPrice: N; LowPrice: N; ClosePrice: N; Volume: N; PrevClose: N; ChangeAbs: N; ChangePct: N;
  BatchId: number | null; LoadedAt: string | null; SourceKind: string | null; SourceLabel: string | null;
}
export interface BreadthRow {
  TradeDate: string; InstrumentsTraded: number; Advancers: number; Decliners: number; Unchanged: number;
  WithoutPreviousSession: number; TotalVolume: number; AverageClose: N;
}
export interface TableCatalogRow {
  SchemaName: string; TableName: string; EstimatedRows: number; ColumnCount: number; ForeignKeyCount: number; IndexCount: number;
  HasPrimaryKey: boolean; HasTriggers: boolean; AllowsRowBrowse: boolean;
}
export interface ColumnCatalogRow {
  SchemaName: string; TableName: string; OrdinalPosition: number; ColumnName: string; DataType: string; IsNullable: boolean;
  IsIdentity: boolean; IsComputed: boolean; DefaultDefinition: string | null; IsPrimaryKey: boolean; InUniqueConstraint: boolean;
  IsForeignKey: boolean; IsIndexed: boolean;
}
export interface ConstraintRow {
  SchemaName: string; TableName: string; ConstraintName: string; ConstraintType: string; Definition: string | null; ReferencedTable: string | null;
}
export interface IndexRow {
  SchemaName: string; TableName: string; IndexName: string; IndexType: string; IsUnique: boolean; IsPrimaryKey: boolean; HasFilter: boolean;
  FilterDefinition: string | null; KeyColumns: string; IncludedColumns: string | null;
}
export interface RelationshipRow {
  ForeignKeyName: string; ParentTable: string; ReferencedTable: string; ParentColumns: string; ReferencedColumns: string;
  OnDelete: string; OnUpdate: string; IsDisabled: boolean; IsNotTrusted: boolean;
}
export interface ObjectCatalogRow {
  SchemaName: string; ObjectName: string; ObjectType: string; IsProcedure: boolean; IsFunction: boolean; IsView: boolean;
  CreatedAt: string | null; ModifiedAt: string | null; Definition: string;
}
export interface QueryLibraryRow {
  QueryId: string; Category: string; Title: string; Objective: string; Concepts: string; SqlText: string; ParamsJson: string;
  SourceRef: string | null; SortOrder: number;
}
export interface QueryLibraryParam { key: string; label: string; type: string; default?: string }
export interface QueryRunResult {
  query_id: string; row_count: number; columns: string[]; items: Record<string, unknown>[]; elapsed_ms: number;
  params: Record<string, string>; max_rows: number;
}
export interface ProcedureCatalogRow {
  ProcedureName: string; Title: string; Purpose: string; ParametersNote: string; ResultNote: string; TransactionNote: string;
  ErrorNote: string; SortOrder: number; LiveParameters: string | null;
}
export interface FunctionCatalogRow {
  FunctionName: string; Title: string; Purpose: string; ParametersNote: string; ResultNote: string; ExampleSql: string;
  SortOrder: number; LiveParameters: string | null;
}
export interface ViewCatalogRow {
  ViewName: string; Title: string; Purpose: string; SupportsDatasetFilter: boolean; SortOrder: number; Definition?: string;
}
export interface ViewPreviewResponse { view: string; total: number; limit: number; offset: number; items: Record<string, unknown>[]; columns: string[] }
export interface SyncStatusRow {
  DatasetId: number; DatasetCode: string; DataKind: string; ObservedThrough: string; LastStoredSession: string | null;
  StoredObservations: number; InstrumentsStored: number; AutoEnabled: boolean | null; IntervalMinutes: number | null;
  BackfillStartDate: string | null; SettingsUpdatedAt: string | null; LastSyncRunId: number | null; LastSyncStatus: string | null;
  LastSuccessfulSyncAt: string | null; RunningSyncs: number; EnabledTickers: number;
}
export interface SyncRunRow {
  SyncRunId: number; DatasetId: number; DatasetCode: string; Mode: string; Status: string; Provider: string;
  RequestedFrom: string | null; RequestedTo: string | null; TickersRequested: number; TickersSucceeded: number; RowsFetched: number;
  RowsInserted: number; RowsAlreadyPresent: number; RowsRejected: number; BatchId: number | null; StartedAt: string;
  FinishedAt: string | null; DurationSeconds: number | null; ErrorMessage: string | null; TriggeredBy: string | null;
}
export interface WorkerStatusRow { WorkerName: string; LastSeenAt: string; Status: string; Note: string | null; SecondsSinceHeartbeat: number }
export interface SyncNowResult {
  sync_run_id: number; dataset_id: number; provider: string; mode: string; status: string; tickers_requested: number;
  tickers_succeeded: number; rows_fetched: number; rows_new: number; rows_already_present: number;
  batch: { batch_id: number; status: string; rows_received: number; rows_accepted: number; rows_already_present: number; rows_rejected: number; sha256: string; failure_reason: string | null } | null;
  provider_failures: string[]; elapsed_s: number;
}
export interface IntegrityResult {
  DemoCase: string; ExpectedErrorNumber: number | null; ObservedErrorNumber: number | null; OutcomeAsExpected: boolean; Detail: string;
}
export interface IndexDemoResult { mode: string; dataset_id: number; row: Record<string, unknown> | null; logical_reads: number | null; messages: string[] }
export interface ImportPreviewResult {
  token: string; file_name: string; sha256: string; dataset_id: number; on_reject: string;
  summary: { TotalRows: number; RowsToInsert: number; RowsAlreadyPresent: number; RowsRejected: number };
  rows: { RowNumber: number; ReasonCode: string | null; ReasonDetail: string | null; RawRecord: string }[];
}
export interface CompareStockResult {
  summary: { Ticker: string; CommonDates: number; FirstDate: string; LastDate: string; FirstClose: number; LastClose: number; PeriodReturnPct: N; MaxIndex100: number; MinIndex100: number; MeanVolume: N }[];
  items: { Ticker: string; TradeDate: string; ClosePrice: number; Index100: number }[];
  elapsed_ms: number;
}
