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
