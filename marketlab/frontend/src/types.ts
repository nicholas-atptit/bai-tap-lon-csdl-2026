export interface Dataset {
  DatasetId: number; DatasetCode: string; SourceCode: string; SourceName: string; SourceKind: string; AdjustmentBasis: string;
  PriceUnit: string; Description: string; UsageNote: string; Observations: number; Instruments: number; Sessions: number;
  FirstDate: string | null; LastDate: string | null; LastLoadedAt: string | null;
}
export interface Reference {
  datasets: Dataset[];
  exchanges: { ExchangeCode: string; ExchangeName: string; CurrencyCode: string; DailyPriceLimitPct: number }[];
  sectors: string[];
  indexes: { IndexCode: string; IndexName: string }[];
  tickers: { Ticker: string; CompanyNameVi: string | null; CompanyNameEn: string | null }[];
}
export interface Freshness { LastSession: string | null; LastSuccessAt: string | null; LastStatus: string | null }
export interface Health {
  status: string; database: string; freshness: Freshness;
  worker: { Status: string; LastSeenAt: string; Note: string | null } | null;
}
export interface SyncJob {
  JobId: number; Mode: string; Status: string; StartedAt: string; FinishedAt: string | null; Seconds: number | null;
  Instruments: number; FailedInstruments: number; RowsFetched: number; RowsInserted: number; RowsFlagged: number;
  RowsRejected: number; ErrorMessage: string | null;
}
export interface ResultSet { columns: string[]; rows: Record<string, unknown>[]; row_count: number; truncated: boolean }
export interface Run { result_sets: ResultSet[]; elapsed_ms: number }
