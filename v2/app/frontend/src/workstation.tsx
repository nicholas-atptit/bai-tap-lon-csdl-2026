import { useEffect, useMemo, useState, type FormEvent } from "react";
import { ApiError, getJson, postForm, postJson } from "./api";
import { Async, Card, DASH, ErrorBox, ExportMenu, Kpi, Pager, ResultGrid, SqlSource, Table, flag, int, num, pct, stamp, statusClass, text } from "./components";
import { useDataset } from "./context";
import { MarketChart } from "./MarketCharts";
import type {
  BreadthRow, ColumnCatalogRow, CompareStockResult, ConstraintRow, DashboardRow, FunctionCatalogRow, ImportPreviewResult, IndexDemoResult,
  IndexRow, InstrumentRow, IntegrityResult, ObjectCatalogRow, PriceHistoryRow, ProcedureCatalogRow, QueryLibraryParam, QueryLibraryRow, QueryRunResult,
  RelationshipRow, SyncNowResult, SyncRunRow, SyncStatusRow, TableCatalogRow, ViewCatalogRow, ViewPreviewResponse, WorkerStatusRow,
} from "./types";
import { useApi } from "./useApi";

const q = (params: Record<string, string | number | boolean | null | undefined>): string => {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "" && v !== false) p.set(k, String(v));
  const s = p.toString();
  return s ? `?${s}` : "";
};

/* ================================================================== Command center */
export function CommandCenterPage() {
  const dash = useApi<DashboardRow>("/v1/workstation/dashboard");
  const sync = useApi<{ items: SyncStatusRow[] }>("/v1/workstation/sync/status");
  const worker = useApi<{ items: WorkerStatusRow[] }>("/v1/workstation/worker");
  const runs = useApi<{ items: SyncRunRow[] }>("/v1/workstation/sync/runs?limit=6");
  return (
    <>
      <Card title="Command center" subtitle="Operational summary of the warehouse read from app.vw_Dashboard.">
        <Async res={dash}>
          {(d) => (
            <div className="kpis">
              <Kpi id="ws-instruments" label="Instruments" value={int(d.Instruments)} hint={`${int(d.MarketInstruments)} market instruments`} />
              <Kpi id="ws-observations" label="Price observations" value={int(d.PriceObservations)} hint={`${int(d.MarketObservations)} real market`} />
              <Kpi id="ws-datasets" label="Datasets" value={int(d.Datasets)} hint={`${int(d.EmptyMarketDatasets)} market datasets empty`} />
              <Kpi id="ws-sessions" label="Sessions represented" value={int(d.TradingDaysRepresented)} hint={`${int(d.MarketTradingDays)} market sessions`} />
              <Kpi id="ws-imports" label="Import batches" value={int(d.ImportBatches)} hint={`${int(d.FailedImportBatches)} failed · ${int(d.OpenImportBatches)} open`} />
              <Kpi id="ws-rejected" label="Rejected rows" value={int(d.RejectedRows)} />
              <Kpi id="ws-last-obs" label="Latest observation" value={text(d.LastObservationDate)} hint={`market: ${text(d.MarketLastObservationDate)}`} />
              <Kpi id="ws-last-import" label="Last successful import" value={stamp(d.LastSuccessfulImportAt)} />
            </div>
          )}
        </Async>
      </Card>
      <div className="grid-2">
        <Card title="Synchronization state" subtitle="app.vw_SyncStatus">
          <Async res={sync}>
            {(s) => (
              <Table testId="ws-sync-table" head={["Dataset", "Stored", "Instruments", "Session", "Schedule", "Status"]}>
                {s.items.map((r) => (
                  <tr key={r.DatasetId}>
                    <td>{r.DatasetCode}</td><td className="r">{int(r.StoredObservations)}</td><td className="r">{int(r.InstrumentsStored)}</td>
                    <td className="datetime">{text(r.LastStoredSession)}</td>
                    <td>{r.AutoEnabled === false ? "Manual" : `Every ${r.IntervalMinutes ?? 60} min`}</td>
                    <td>{r.LastSyncStatus ? <span className={statusClass(r.LastSyncStatus)}>{r.LastSyncStatus}</span> : DASH}</td>
                  </tr>
                ))}
              </Table>
            )}
          </Async>
        </Card>
        <Card title="Background worker" subtitle="app.vw_WorkerStatus heartbeat">
          <Async res={worker}>
            {(w) => w.items.length === 0 ? <p className="muted">The worker has not sent a heartbeat yet.</p> : (
              <Table testId="ws-worker-table" head={["Worker", "Status", "Last seen", "Seconds ago", "Note"]}>
                {w.items.map((r) => (
                  <tr key={r.WorkerName}>
                    <td>{r.WorkerName}</td><td><span className={statusClass(r.Status)}>{r.Status}</span></td><td className="datetime">{stamp(r.LastSeenAt)}</td>
                    <td className="r">{int(r.SecondsSinceHeartbeat)}</td><td>{text(r.Note)}</td>
                  </tr>
                ))}
              </Table>
            )}
          </Async>
        </Card>
      </div>
      <Card title="Recent synchronization runs">
        <Async res={runs}>
          {(r) => <SyncRunsTable items={r.items} />}
        </Async>
      </Card>
      <SqlSource ids={["ws-dashboard", "ws-sync-status", "ws-worker", "ws-sync-runs"]} />
    </>
  );
}

function SyncRunsTable({ items }: { items: SyncRunRow[] }) {
  if (!items.length) return <p className="muted">No synchronization run has been recorded.</p>;
  return (
    <Table testId="ws-runs-table" head={["#", "Mode", "Status", "Provider / window", "Tickers", "Fetched", "Inserted", "Rejected", "Batch", "Started", "Duration"]}>
      {items.map((r) => (
        <tr key={r.SyncRunId} data-testid={`sync-run-${r.SyncRunId}`}>
          <td>{r.SyncRunId}</td><td>{r.Mode}</td>
          <td><span className={statusClass(r.Status)}>{r.Status}</span></td>
          <td>{r.Provider} <span className="range">{text(r.RequestedFrom)} → {text(r.RequestedTo)}</span></td>
          <td className="r">{int(r.TickersSucceeded)} / {int(r.TickersRequested)}</td>
          <td className="r">{int(r.RowsFetched)}</td><td className="r" data-col="RowsInserted">{int(r.RowsInserted)}</td>
          <td className="r" data-col="RowsRejected">{int(r.RowsRejected)}</td>
          <td>{r.BatchId === null ? DASH : `#${r.BatchId}`}</td><td className="datetime">{stamp(r.StartedAt)}</td>
          <td className="r">{r.DurationSeconds === null ? DASH : `${r.DurationSeconds}s`}</td>
        </tr>
      ))}
    </Table>
  );
}

/* ================================================================== Market data explorer */
export function MarketDataPage() {
  const { datasets, dataset } = useDataset();
  const [datasetPick, setDatasetPick] = useState<number | null>(null);
  const [search, setSearch] = useState("");
  const [expanded, setExpanded] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  // Default to the dataset with the most observations (the live market feed) so the screen opens on real data.
  const biggest = [...datasets].sort((a, b) => b.PriceRows - a.PriceRows)[0]?.DatasetId;
  const effective = (datasetPick !== null && datasets.some((d) => d.DatasetId === datasetPick)) ? datasetPick
    : (biggest ?? dataset.DatasetId);
  const res = useApi<{ total: number; limit: number; offset: number; items: InstrumentRow[] }>(
    `/v1/workstation/market/instruments${q({ dataset_id: effective, q: search, sort: "rows", desc: true, limit: 200 })}`);
  const breadth = useApi<{ items: BreadthRow[] }>(`/v1/workstation/market/breadth${q({ dataset_id: effective, days: 60 })}`);
  const history = useApi<{ items: PriceHistoryRow[]; count: number; ticker: string }>(
    expanded ? `/v1/workstation/market/history${q({ dataset_id: effective, ticker: expanded })}` : null);
  return (
    <>
      <Card title="Market data explorer" subtitle="Searchable instrument list with the latest session, close, change and source batch (app.fn_MarketInstruments)."
        actions={
          <label className="field inline">Dataset
            <select value={effective} onChange={(e) => { setDatasetPick(Number(e.target.value)); setExpanded(null); }}>
              {datasets.map((d) => <option key={d.DatasetId} value={d.DatasetId}>{d.DatasetCode}</option>)}
            </select>
          </label>
        }>
        <div className="toolbar">
          <label className="field">Search ticker or company
            <input type="search" value={search} placeholder="e.g. VNM" onChange={(e) => setSearch(e.target.value)} />
          </label>
          <button type="button" className="btn btn-ghost" onClick={() => setReloadKey((n) => n + 1)}>Refresh</button>
          <ExportMenu payload={{ source: "view", id: "app.vw_Dashboard", format: "csv" }} testId="ws-market-export" />
        </div>
        <div key={reloadKey}>
          <Async res={res}>
            {(p) => p.items.length === 0 ? <p className="muted">No instrument has stored prices in this dataset.</p> : (
              <>
                <Table testId="ws-instruments-table" head={["Ticker", "Company", "Exchange", "Industry", "Sessions", "Last session", "Last close", "Prev close", "Change", "Change %", "Volume", "Batch"]}>
                  {p.items.map((r) => (
                    <tr key={`${r.DatasetId}-${r.StockId}`} data-testid={`instrument-${r.Ticker}`}>
                      <td><button type="button" className="link" onClick={() => setExpanded(expanded === r.Ticker ? null : r.Ticker)}>{r.Ticker}</button></td>
                      <td>{text(r.CompanyName)}</td><td>{text(r.Exchange)}</td><td>{text(r.IndustryName)}</td>
                      <td className="r" data-col="PriceRows">{int(r.PriceRows)}</td><td>{text(r.LastSessionDate)}</td>
                      <td className="r" data-col="LastClose">{num(r.LastClose, 2)}</td><td className="r">{num(r.PrevClose, 2)}</td>
                      <td className={`r ${r.ChangeAbs !== null ? (r.ChangeAbs >= 0 ? "up" : "down") : ""}`}>{r.ChangeAbs === null ? DASH : `${r.ChangeAbs >= 0 ? "+" : ""}${num(r.ChangeAbs, 2)}`}</td>
                      <td className={`r ${r.ChangePct !== null ? (r.ChangePct >= 0 ? "up" : "down") : ""}`}>{r.ChangePct === null ? DASH : `${r.ChangePct >= 0 ? "+" : ""}${pct(r.ChangePct)}`}</td>
                      <td className="r">{int(r.LastVolume)}</td><td>{r.LastBatchId === null ? DASH : `#${r.LastBatchId}`}</td>
                    </tr>
                  ))}
                </Table>
                <p className="muted">{int(p.total)} instruments in this dataset.</p>
              </>
            )}
          </Async>
        </div>
      </Card>
      {expanded && (
        <Card title={`Price history — ${expanded}`} subtitle="app.fn_PriceHistory: previous close, change and source batch per session.">
          <Async res={history}>
            {(h) => {
              const rows = [...h.items].reverse();
              return (
                <>
                  <MarketChart title={`${expanded} close`} dates={rows.map((r) => r.TradeDate)} digits={2}
                    series={[{ name: "Close", color: "#2563eb", values: rows.map((r) => r.ClosePrice) }]} />
                  <div className="table-scroll">
                    <Table testId="ws-history-table" head={["Date", "Open", "High", "Low", "Close", "Prev close", "Change", "Change %", "Volume", "Batch", "Source"]}>
                      {rows.slice(0, 120).map((r) => (
                        <tr key={r.TradeDate}>
                          <td>{r.TradeDate}</td><td className="r">{num(r.OpenPrice, 2)}</td><td className="r">{num(r.HighPrice, 2)}</td>
                          <td className="r">{num(r.LowPrice, 2)}</td><td className="r">{num(r.ClosePrice, 2)}</td><td className="r">{num(r.PrevClose, 2)}</td>
                          <td className={`r ${r.ChangeAbs !== null ? (r.ChangeAbs >= 0 ? "up" : "down") : ""}`}>{num(r.ChangeAbs, 2)}</td>
                          <td className={`r ${r.ChangePct !== null ? (r.ChangePct >= 0 ? "up" : "down") : ""}`}>{pct(r.ChangePct)}</td>
                          <td className="r">{int(r.Volume)}</td><td>{r.BatchId === null ? DASH : `#${r.BatchId}`}</td><td>{text(r.SourceKind)}</td>
                        </tr>
                      ))}
                    </Table>
                  </div>
                  <p className="muted">Showing the latest {Math.min(120, rows.length)} of {int(h.count)} sessions.</p>
                </>
              );
            }}
          </Async>
        </Card>
      )}
      <Card title="Market breadth — last 60 sessions" subtitle="app.fn_MarketBreadth: advancers, decliners and turnover per session.">
        <Async res={breadth}>
          {(b) => b.items.length === 0 ? <p className="muted">No breadth data for this dataset.</p> : (
            <>
              <MarketChart title="Advancers vs decliners" dates={[...b.items].reverse().map((r) => r.TradeDate)} bars digits={0} series={[
                { name: "Advancers", color: "#059669", values: [...b.items].reverse().map((r) => r.Advancers) },
                { name: "Decliners", color: "#dc2626", values: [...b.items].reverse().map((r) => r.Decliners) },
              ]} />
              <Table testId="ws-breadth-table" head={["Date", "Traded", "Advancers", "Decliners", "Unchanged", "No previous", "Volume", "Avg close"]}>
                {b.items.map((r) => (
                  <tr key={r.TradeDate}>
                    <td>{r.TradeDate}</td><td className="r">{int(r.InstrumentsTraded)}</td><td className="r up">{int(r.Advancers)}</td>
                    <td className="r down">{int(r.Decliners)}</td><td className="r">{int(r.Unchanged)}</td>
                    <td className="r">{int(r.WithoutPreviousSession)}</td><td className="r">{int(r.TotalVolume)}</td><td className="r">{num(r.AverageClose, 2)}</td>
                  </tr>
                ))}
              </Table>
            </>
          )}
        </Async>
      </Card>
      <SqlSource ids={["ws-instruments", "ws-history", "ws-breadth"]} />
    </>
  );
}

/* ================================================================== Transactional import & export */
export function TransactionalImportPage() {
  const { datasets, dataset, reload } = useDataset();
  const [target, setTarget] = useState<number>(dataset.DatasetId);
  const [mode, setMode] = useState<"ABORT" | "SKIP">("SKIP");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [preview, setPreview] = useState<ImportPreviewResult | null>(null);
  const [committed, setCommitted] = useState<{ batch: { BatchId: number; Status: string; RowsAccepted: number; RowsRejected: number; RowsAlreadyPresent: number; RowsReceived: number; FailureReason: string | null }; label: string } | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const effectiveTarget = datasets.some((d) => d.DatasetId === target) ? target : dataset.DatasetId;

  async function stage(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    setBusy(true); setPreview(null); setCommitted(null); setError(null);
    const form = new FormData();
    form.set("dataset_id", String(effectiveTarget));
    form.set("on_reject", mode);
    form.set("file", file);
    try {
      setPreview(await postForm<ImportPreviewResult>("/v1/workstation/imports/preview", form));
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, "UNKNOWN", String(err), null));
    } finally {
      setBusy(false);
    }
  }
  async function confirm() {
    if (!preview) return;
    setBusy(true); setError(null);
    try {
      setCommitted(await postJson("/v1/workstation/imports/confirm", { token: preview.token }));
      setPreview(null);
      reload();
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, "UNKNOWN", String(err), null));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <Card title="Transactional import" subtitle="Two-step load: stage and validate every row, review, then commit through dbo.usp_ImportDailyPrices inside its own transaction.">
        <ol className="steps">
          <li><strong>Upload</strong> a CSV or XLSX file (columns <code>Ticker,TradeDate,Open,High,Low,Close,Volume</code>).</li>
          <li><strong>Review</strong> the per-row validation produced by app.usp_PreviewImport — nothing is written yet.</li>
          <li><strong>Confirm</strong> to commit. The verified import procedure records a batch, its SHA-256 and every rejected row.</li>
        </ol>
        <form onSubmit={stage} className="toolbar" aria-label="Import preview">
          <label className="field">Dataset
            <select value={effectiveTarget} onChange={(e) => setTarget(Number(e.target.value))} aria-label="Import dataset">
              {datasets.map((d) => <option key={d.DatasetId} value={d.DatasetId}>{d.DatasetCode}</option>)}
            </select>
          </label>
          <fieldset className="radios">
            <legend>When a row is rejected</legend>
            <label><input type="radio" name="on_reject" checked={mode === "ABORT"} onChange={() => setMode("ABORT")} /> ABORT the whole file</label>
            <label><input type="radio" name="on_reject" checked={mode === "SKIP"} onChange={() => setMode("SKIP")} /> SKIP the rejected rows</label>
          </fieldset>
          <label className="field">File
            <input type="file" accept=".csv,.xlsx,text/csv" aria-label="Import file" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          </label>
          <button type="submit" className="btn btn-primary" disabled={!file || busy}>{busy && !preview ? "Validating…" : "Validate file"}</button>
        </form>
        {error && <ErrorBox error={error} />}
        {preview && (
          <div className="callout" data-testid="import-preview">
            <h3>Preview — nothing has been written yet</h3>
            <p>
              File <strong>{preview.file_name}</strong> · SHA-256 <code>{preview.sha256.slice(0, 16)}…</code> ·
              {` ${int(preview.summary.TotalRows)} rows received, `}
              <strong>{int(preview.summary.RowsToInsert)}</strong> to insert,
              {` ${int(preview.summary.RowsAlreadyPresent)} already present, `}
              <strong>{int(preview.summary.RowsRejected)}</strong> rejected (mode {preview.on_reject}).
            </p>
            <div className="table-scroll">
              <Table testId="ws-preview-table" head={["Row", "Reason", "Detail", "Raw record"]}>
                {preview.rows.map((r) => (
                  <tr key={r.RowNumber}>
                    <td>{r.RowNumber}</td><td>{r.ReasonCode ? <span className="pill pill-failed">{r.ReasonCode}</span> : <span className="pill pill-ok">Accepted</span>}</td>
                    <td>{text(r.ReasonDetail)}</td><td><code>{r.RawRecord}</code></td>
                  </tr>
                ))}
              </Table>
            </div>
            {preview.rows.length < preview.summary.TotalRows && <p className="muted">Showing the first {preview.rows.length} rows of {int(preview.summary.TotalRows)}.</p>}
            <div className="toolbar">
              <button type="button" className="btn btn-primary" disabled={busy} onClick={confirm} data-testid="import-confirm">
                {busy ? "Committing…" : `Commit ${int(preview.summary.RowsToInsert)} rows`}
              </button>
              <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => setPreview(null)}>Discard preview</button>
            </div>
          </div>
        )}
        {committed && (
          <div className="ok-box" role="status" data-testid="ws-import-result">
            Batch #{committed.batch.BatchId} <strong>{committed.batch.Status}</strong> — received {int(committed.batch.RowsReceived)},
            accepted {int(committed.batch.RowsAccepted)}, already present {int(committed.batch.RowsAlreadyPresent)},
            rejected {int(committed.batch.RowsRejected)}. Label: <code>{committed.label}</code>.
            {committed.batch.FailureReason && <span> Failure reason: {committed.batch.FailureReason}</span>}
          </div>
        )}
      </Card>
      <Card title="Export data" subtitle="CSV, XLSX or JSON generated by SQL Server result sets (POST /v1/workstation/export).">
        <p className="muted">Use the export buttons on the query library, reports and database explorer pages to export exactly what is on screen. Exports are produced by the API from the same stored procedures, so file contents match the database.</p>
      </Card>
      <SqlSource ids={["ws-import-preview", "ws-import-confirm", "ws-export"]} />
    </>
  );
}

/* ================================================================== Synchronization */
export function SyncPage() {
  const [busy, setBusy] = useState<string | null>(null);
  const [result, setResult] = useState<SyncNowResult | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const status = useApi<{ items: SyncStatusRow[] }>("/v1/workstation/sync/status");
  const runs = useApi<{ items: SyncRunRow[] }>("/v1/workstation/sync/runs?limit=20");
  const worker = useApi<{ items: WorkerStatusRow[] }>("/v1/workstation/worker");
  const [auto, setAuto] = useState(true);
  const [interval, setInterval] = useState(60);
  const [backfill, setBackfill] = useState("2024-01-01");
  const [saved, setSaved] = useState<string | null>(null);
  const current = status.status === "success" ? status.data.items[0] : undefined;
  useEffect(() => {
    if (!current) return;
    setAuto(current.AutoEnabled ?? true);
    setInterval(current.IntervalMinutes ?? 60);
    setBackfill(current.BackfillStartDate ?? "2024-01-01");
  }, [current?.DatasetId, current?.AutoEnabled, current?.IntervalMinutes, current?.BackfillStartDate]);
  async function run(mode: "MANUAL" | "BACKFILL") {
    setBusy(mode); setError(null); setResult(null);
    try {
      setResult(await postJson<SyncNowResult>("/v1/workstation/sync/now", { mode }));
      status.refresh(); runs.refresh(); worker.refresh();
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, "UNKNOWN", String(e), null));
      status.refresh(); runs.refresh();
    } finally {
      setBusy(null);
    }
  }
  async function saveSettings(e: FormEvent) {
    e.preventDefault();
    if (!current) return;
    setSaved(null); setError(null);
    try {
      await postJson("/v1/workstation/sync/settings", { dataset_id: current.DatasetId, auto_enabled: auto, interval_minutes: interval, backfill_start_date: backfill });
      setSaved("Synchronization settings saved.");
      status.refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, "UNKNOWN", String(err), null));
    }
  }
  return (
    <>
      <Card title="Synchronization" subtitle="Genuine provider ingestion: VNDIRECT public endpoint → staging → dbo.usp_ImportDailyPrices → dbo.DailyPrice.">
        <Async res={status}>
          {(s) => (
            <Table testId="ws-sync-status-table" head={["Dataset", "Observed through", "Stored", "Instruments", "Last session", "Schedule", "Last status", "Running"]}>
              {s.items.map((r) => (
                <tr key={r.DatasetId}>
                  <td>{r.DatasetCode}</td><td>{r.ObservedThrough}</td>
                  <td className="r">{int(r.StoredObservations)}</td><td className="r">{int(r.InstrumentsStored)}</td><td>{text(r.LastStoredSession)}</td>
                  <td>{r.AutoEnabled === false ? "Manual" : `Every ${r.IntervalMinutes ?? 60} min`}</td>
                  <td>{r.LastSyncStatus ? <span className={statusClass(r.LastSyncStatus)}>{r.LastSyncStatus}</span> : DASH}</td>
                  <td className="r">{int(r.RunningSyncs)}</td>
                </tr>
              ))}
            </Table>
          )}
        </Async>
        <div className="toolbar">
          <button type="button" className="btn btn-primary" disabled={busy !== null} onClick={() => run("MANUAL")} data-testid="sync-now">
            {busy === "MANUAL" ? "Synchronizing…" : "Synchronize now"}
          </button>
          <button type="button" className="btn btn-ghost" disabled={busy !== null} onClick={() => run("BACKFILL")} data-testid="sync-backfill">
            {busy === "BACKFILL" ? "Backfilling…" : "Re-run backfill"}
          </button>
          <span className="muted">A manual run fetches only sessions newer than the last stored session; a backfill re-requests the whole window and skips identical rows.</span>
        </div>
        {error && <ErrorBox error={error} />}
        {result && (
          <div className="ok-box" role="status" data-testid="sync-result">
            Run #{result.sync_run_id} · {result.provider} · {result.mode} · <strong>{result.status}</strong> — tickers {int(result.tickers_succeeded)} / {int(result.tickers_requested)},
            fetched {int(result.rows_fetched)}, new {int(result.rows_new)}, already present {int(result.rows_already_present)}
            {result.batch ? `, batch #${result.batch.batch_id} ${result.batch.status} (${int(result.batch.rows_accepted)} accepted, ${int(result.batch.rows_rejected)} rejected)` : ""}
            {` · ${result.elapsed_s}s`}
            {result.provider_failures.length > 0 && <span> Provider failures: {result.provider_failures.join("; ")}</span>}
          </div>
        )}
        <form onSubmit={saveSettings} className="toolbar" aria-label="Synchronization settings">
          <label className="check"><input type="checkbox" checked={auto} onChange={(e) => setAuto(e.target.checked)} /> Automatic synchronization enabled</label>
          <label className="field">Interval (minutes)
            <input type="number" min={5} max={1440} value={interval} onChange={(e) => setInterval(Number(e.target.value))} />
          </label>
          <label className="field">Backfill start date
            <input type="date" value={backfill} onChange={(e) => setBackfill(e.target.value)} />
          </label>
          <button type="submit" className="btn btn-ghost" disabled={!current}>Save settings</button>
          {saved && <span className="ok-text" role="status">{saved}</span>}
        </form>
      </Card>
      <div className="grid-2">
        <Card title="Worker heartbeat">
          <Async res={worker}>
            {(w) => w.items.length === 0 ? <p className="muted">No heartbeat yet — start app/Start-MarketLab.ps1 to run the worker.</p> : (
              <Table head={["Worker", "Status", "Last seen", "Age (s)", "Note"]}>
                {w.items.map((r) => (
                  <tr key={r.WorkerName}><td>{r.WorkerName}</td><td><span className={statusClass(r.Status)}>{r.Status}</span></td><td className="datetime">{stamp(r.LastSeenAt)}</td><td className="r">{int(r.SecondsSinceHeartbeat)}</td><td>{text(r.Note)}</td></tr>
                ))}
              </Table>
            )}
          </Async>
        </Card>
        <Card title="Provider information">
          <dl className="facts">
            <dt>Provider</dt><dd>VNDIRECT public API v4 (unauthenticated, no API key)</dd>
            <dt>Universe</dt><dd>Current VN30 constituents (watchlist, not a historical membership claim)</dd>
            <dt>Fields</dt><dd>date, open, high, low, close, nmVolume — unadjusted, VND per share</dd>
            <dt>Rejected observations</dt><dd>Recorded by dbo.usp_ImportDailyPrices in dbo.ImportReject; never patched</dd>
            <dt>Rights</dt><dd>PUBLIC_ENDPOINT_RIGHTS_UNVERIFIED — public endpoint, redistribution rights not established</dd>
          </dl>
        </Card>
      </div>
      <Card title="Synchronization run log" subtitle="app.vw_SyncRun — one row per attempt with real counts.">
        <Async res={runs}>
          {(r) => <SyncRunsTable items={r.items} />}
        </Async>
      </Card>
      <SqlSource ids={["ws-sync-status", "ws-sync-runs", "ws-sync-now", "ws-sync-settings", "ws-worker"]} />
    </>
  );
}

/* ================================================================== Reports & views */
export function ReportsPage() {
  const views = useApi<{ items: ViewCatalogRow[] }>("/v1/workstation/views");
  const [selected, setSelected] = useState<string>("");
  const [offset, setOffset] = useState(0);
  const [showSql, setShowSql] = useState(false);
  const def = useApi<{ ViewName: string; Definition: string }>(selected && showSql ? `/v1/workstation/views/${encodeURIComponent(selected)}/definition` : null);
  const res = useApi<ViewPreviewResponse>(selected ? `/v1/workstation/views/${encodeURIComponent(selected)}/preview${q({ offset, limit: 50 })}` : null);
  return (
    <>
      <Card title="Reporting views" subtitle="Views created for reporting and the application. Select one to preview live rows and read its T-SQL definition.">
        <Async res={views}>
          {(v) => (
            <>
              <div className="table-wrap">
                <table>
                  <thead><tr><th>View</th><th>Purpose</th><th>Dataset filter</th><th /></tr></thead>
                  <tbody>
                    {v.items.map((row) => (
                      <tr key={row.ViewName}>
                        <td><code>{row.ViewName}</code></td><td>{row.Purpose}</td><td>{flag(row.SupportsDatasetFilter)}</td>
                        <td>
                          <button type="button" className="btn btn-ghost btn-sm" onClick={() => { setSelected(row.ViewName); setOffset(0); setShowSql(false); }}>Preview</button>
                          <button type="button" className="btn btn-ghost btn-sm" onClick={() => { setSelected(row.ViewName); setShowSql(true); }}>Definition</button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="muted">{v.items.length} reporting views are exposed.</p>
            </>
          )}
        </Async>
      </Card>
      {showSql && (
        <Card title={`Definition — ${selected}`}>
          <Async res={def}>{(d) => <pre className="sql">{d.Definition}</pre>}</Async>
        </Card>
      )}
      {selected && (
        <Card title={`Preview — ${selected}`} actions={<ExportMenu payload={{ source: "view", id: selected, dataset_id: 4 }} testId="ws-view-export" />}>
          <Async res={res}>
            {(p) => (
              <>
                <ResultGrid columns={p.columns} rows={p.items} testId="ws-view-preview" />
                <Pager total={p.total} limit={p.limit} offset={p.offset} onChange={setOffset} />
              </>
            )}
          </Async>
        </Card>
      )}
      <SqlSource ids={["ws-views", "ws-view-preview", "ws-view-def"]} />
    </>
  );
}

/* ================================================================== Database explorer */
export function DbExplorerPage() {
  const tables = useApi<{ items: TableCatalogRow[] }>("/v1/workstation/db/tables");
  const [picked, setPicked] = useState<{ schema: string; table: string } | null>(null);
  const [tab, setTab] = useState<"rows" | "columns" | "constraints" | "indexes">("rows");
  const [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0);
  const [constraints, setConstraints] = useState<ConstraintRow[] | null>(null);
  const [indexes, setIndexes] = useState<IndexRow[] | null>(null);
  const [relationships, setRelationships] = useState<RelationshipRow[] | null>(null);
  const [objects, setObjects] = useState<ObjectCatalogRow[] | null>(null);
  const columns = useApi<{ items: ColumnCatalogRow[] }>(picked ? `/v1/workstation/db/tables/${picked.schema}/${picked.table}/columns` : null);
  const rows = useApi<{ total: number; limit: number; offset: number; items: Record<string, unknown>[] }>(
    picked ? `/v1/workstation/db/tables/${picked.schema}/${picked.table}/rows${q({ offset, limit: 50, search })}` : null);
  useEffect(() => { setOffset(0); setConstraints(null); setIndexes(null); }, [picked?.schema, picked?.table]);
  useEffect(() => {
    if (tab === "constraints" && constraints === null) void fetchConstraints();
    if (tab === "indexes" && indexes === null) fetchIndexes();
  }, [tab, picked?.table]);
  const [err, setErr] = useState<ApiError | null>(null);
  async function fetchConstraints() {
    try {
      const r = await getJson<{ items: ConstraintRow[] }>(`/v1/workstation/db/constraints${q({ table: picked?.table })}`);
      setConstraints(r.items ?? []);
    } catch (e) { setErr(e instanceof ApiError ? e : new ApiError(0, "NETWORK", String(e), null)); }
  }
  async function fetchIndexes() {
    try {
      const r = await getJson<{ items: IndexRow[] }>(`/v1/workstation/db/indexes${q({ table: picked?.table })}`);
      setIndexes(r.items ?? []);
    } catch (e) { setErr(e instanceof ApiError ? e : new ApiError(0, "NETWORK", String(e), null)); }
  }
  async function loadRelationships() {
    try {
      const r = await getJson<{ items: RelationshipRow[] }>("/v1/workstation/db/relationships");
      setRelationships(r.items ?? []);
    } catch (e) { setErr(e instanceof ApiError ? e : new ApiError(0, "NETWORK", String(e), null)); }
  }
  async function loadObjects() {
    try {
      const [r, r2, r3] = await Promise.all([
        getJson<{ items: ObjectCatalogRow[] }>("/v1/workstation/db/objects?kind=view"),
        getJson<{ items: ObjectCatalogRow[] }>("/v1/workstation/db/objects?kind=procedure"),
        getJson<{ items: ObjectCatalogRow[] }>("/v1/workstation/db/objects?kind=function"),
      ]);
      setObjects([...(r.items ?? []), ...(r2.items ?? []), ...(r3.items ?? [])]);
    } catch (e) { setErr(e instanceof ApiError ? e : new ApiError(0, "NETWORK", String(e), null)); }
  }
  const grouped = useMemo(() => {
    const out: Record<string, TableCatalogRow[]> = {};
    if (tables.status !== "success") return out;
    for (const t of tables.data.items) (out[t.SchemaName] ??= []).push(t);
    return out;
  }, [tables]);
  return (
    <>
      {err && <ErrorBox error={err} />}
      <Card title="Database explorer" subtitle="Live catalogue from sys.* views. Browse table rows, columns, constraints, indexes, relationships and programmable objects.">
        <Async res={tables}>
          {() => (
            <div className="grid-2">
              {Object.entries(grouped).map(([schema, list]) => (
                <div key={schema}>
                  <h3>Schema <code>{schema}</code> <small className="muted">· {list.length} tables</small></h3>
                  <div className="table-wrap">
                    <table data-testid={`tables-${schema}`}>
                      <thead><tr><th>Table</th><th>Rows</th><th>Cols</th><th>FK</th><th>Idx</th><th>PK</th><th /></tr></thead>
                      <tbody>
                        {list.map((row) => (
                          <tr key={row.TableName} data-testid={`table-${schema}.${row.TableName}`}>
                            <td>{row.TableName}{row.HasTriggers && <span className="pill">triggers</span>}</td>
                            <td className="r">{int(row.EstimatedRows)}</td><td className="r">{int(row.ColumnCount)}</td><td className="r">{int(row.ForeignKeyCount)}</td>
                            <td className="r">{int(row.IndexCount)}</td><td>{flag(row.HasPrimaryKey)}</td>
                            <td><button type="button" className="btn btn-ghost btn-sm" disabled={!row.AllowsRowBrowse} onClick={() => setPicked({ schema: row.SchemaName, table: row.TableName })}>Open</button></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Async>
        <p className="muted">Tables in schemas dbo and app are listed; {tables.status === "success" ? tables.data.items.length : 0} tables in total (core 17 + workstation 10).</p>
      </Card>
      {picked && (
        <Card title={`${picked.schema}.${picked.table}`} subtitle="Browsed through app.usp_BrowseTable — allowlisted identifiers only.">
          <div className="tabs" role="tablist">
            {(["rows", "columns", "constraints", "indexes"] as const).map((t) => (
              <button key={t} type="button" role="tab" aria-selected={tab === t} className={`tab${tab === t ? " tab-active" : ""}`} onClick={() => setTab(t)}>{t}</button>
            ))}
          </div>
          {tab === "rows" && (
            <>
              <div className="toolbar">
                <label className="field">Search all text columns
                  <input type="search" value={search} placeholder="substring" onChange={(e) => { setSearch(e.target.value); setOffset(0); }} />
                </label>
                <ExportMenu payload={{ source: "table", schema: picked.schema, table: picked.table, params: { search } }} testId="ws-table-export" />
              </div>
              <Async res={rows}>
                {(p) => (
                  <>
                    <ResultGrid columns={p.items.length ? Object.keys(p.items[0]) : []} rows={p.items} testId="ws-rows-table" />
                    <Pager total={p.total} limit={p.limit} offset={p.offset} onChange={setOffset} />
                  </>
                )}
              </Async>
            </>
          )}
          {tab === "columns" && (
            <Async res={columns}>
              {(c) => (
                <Table testId="ws-columns-table" head={["#", "Column", "Type", "Nullable", "Identity", "Default", "PK", "Unique", "FK", "Indexed"]}>
                  {c.items.map((r) => (
                    <tr key={r.ColumnName}>
                      <td>{r.OrdinalPosition}</td><td><strong>{r.ColumnName}</strong></td><td>{r.DataType}{r.IsComputed && " (computed)"}</td>
                      <td>{flag(r.IsNullable)}</td><td>{flag(r.IsIdentity)}</td><td>{r.DefaultDefinition ? <code>{r.DefaultDefinition}</code> : DASH}</td>
                      <td>{flag(r.IsPrimaryKey)}</td><td>{flag(r.InUniqueConstraint)}</td><td>{flag(r.IsForeignKey)}</td><td>{flag(r.IsIndexed)}</td>
                    </tr>
                  ))}
                </Table>
              )}
            </Async>
          )}
          {tab === "constraints" && (constraints === null ? <p className="muted" aria-busy="true">Loading constraints…</p> : (
            <Table testId="ws-constraints-table" head={["Name", "Type", "Definition", "Referenced table"]}>
              {constraints.map((r) => (
                <tr key={r.ConstraintName}><td><code>{r.ConstraintName}</code></td><td>{r.ConstraintType}</td><td><code>{text(r.Definition)}</code></td><td>{text(r.ReferencedTable)}</td></tr>
              ))}
            </Table>
          ))}
          {tab === "indexes" && (indexes === null ? <p className="muted" aria-busy="true">Loading indexes…</p> : (
            <Table testId="ws-indexes-table" head={["Index", "Type", "Unique", "PK", "Filtered", "Filter", "Key columns", "Included"]}>
              {indexes.map((r) => (
                <tr key={r.IndexName}>
                  <td><code>{r.IndexName}</code></td><td>{r.IndexType}</td><td>{flag(r.IsUnique)}</td><td>{flag(r.IsPrimaryKey)}</td><td>{flag(r.HasFilter)}</td>
                  <td>{text(r.FilterDefinition)}</td><td>{r.KeyColumns}</td><td>{text(r.IncludedColumns)}</td>
                </tr>
              ))}
            </Table>
          ))}
        </Card>
      )}
      <div className="grid-2">
        <Card title="Foreign-key relationships" actions={<button type="button" className="btn btn-ghost btn-sm" onClick={loadRelationships}>Load</button>}>
          {relationships === null ? <p className="muted">Load the foreign-key graph on demand.</p> : (
            <Table testId="ws-relationships-table" head={["FK", "Parent", "Referenced", "Parent columns", "Referenced columns", "Delete", "Trusted"]}>
              {relationships.map((r) => (
                <tr key={r.ForeignKeyName}>
                  <td><code>{r.ForeignKeyName}</code></td><td>{r.ParentTable}</td><td>{r.ReferencedTable}</td><td>{r.ParentColumns}</td>
                  <td>{r.ReferencedColumns}</td><td>{r.OnDelete}</td><td>{r.IsNotTrusted || r.IsDisabled ? "No" : "Yes"}</td>
                </tr>
              ))}
            </Table>
          )}
        </Card>
        <Card title="Programmable objects" actions={<button type="button" className="btn btn-ghost btn-sm" onClick={loadObjects}>Load</button>}>
          {objects === null ? <p className="muted">Load views, procedures and functions on demand.</p> : (
            <Table testId="ws-objects-table" head={["Schema", "Object", "Type", "Modified"]}>
              {objects.map((r) => (
                <tr key={`${r.SchemaName}.${r.ObjectName}`}><td>{r.SchemaName}</td><td><code>{r.ObjectName}</code></td><td>{r.ObjectType}</td><td>{text(r.ModifiedAt)}</td></tr>
              ))}
            </Table>
          )}
        </Card>
      </div>
      <SqlSource ids={["ws-tables", "ws-columns", "ws-rows", "ws-constraints", "ws-indexes", "ws-relationships", "ws-objects"]} />
    </>
  );
}

/* ================================================================== Query library */
export function QueryLibraryPage() {
  const library = useApi<{ items: QueryLibraryRow[] }>("/v1/workstation/query-library");
  const [activeId, setActiveId] = useState<string | null>(null);
  const [values, setValues] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<QueryRunResult | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const list = library.status === "success" ? library.data.items : [];
  const active = list.find((r) => r.QueryId === activeId) ?? null;
  const params: QueryLibraryParam[] = useMemo(() => {
    if (!active) return [];
    try { return JSON.parse(active.ParamsJson) as QueryLibraryParam[]; } catch { return []; }
  }, [active]);
  const [category, setCategory] = useState("All");
  const categories = ["All", ...Array.from(new Set(list.map((r) => r.Category)))];
  const shown = list.filter((r) => category === "All" || r.Category === category);
  useEffect(() => {
    if (!active) return;
    const defaults: Record<string, string> = {};
    for (const p of params) defaults[p.key] = p.default ?? "";
    setValues(defaults);
    setResult(null); setError(null);
  }, [active?.QueryId]);
  async function run(e: FormEvent) {
    e.preventDefault();
    if (!active) return;
    setBusy(true); setResult(null); setError(null);
    try {
      setResult(await postJson<QueryRunResult>(`/v1/workstation/query-library/${active.QueryId}/run`, { params: values, max_rows: 500 }));
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, "UNKNOWN", String(err), null));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <Card title="SQL query library" subtitle="Sixteen assignment query entries, each stored in app.QueryLibrary and executed by the allowlisted procedure app.usp_RunLibraryQuery.">
        <div className="toolbar">
          <label className="field">Category
            <select value={category} onChange={(e) => setCategory(e.target.value)}>
              {categories.map((c) => <option key={c}>{c}</option>)}
            </select>
          </label>
          <span className="muted">{shown.length} of {list.length} queries</span>
        </div>
        <Async res={library}>
          {() => (
            <div className="table-wrap">
              <table data-testid="ws-library-table">
                <thead><tr><th>Id</th><th>Category</th><th>Title</th><th>SQL constructs</th><th>Objective</th><th /></tr></thead>
                <tbody>
                  {shown.map((r) => (
                    <tr key={r.QueryId} data-testid={`query-${r.QueryId}`}>
                      <td><strong>{r.QueryId}</strong></td><td>{r.Category}</td><td>{r.Title}</td><td className="concepts">{r.Concepts}</td><td>{r.Objective}</td>
                      <td><button type="button" className="btn btn-ghost btn-sm" onClick={() => setActiveId(r.QueryId)}>Open</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Async>
      </Card>
      {active && (
        <Card title={`${active.QueryId} — ${active.Title}`} subtitle={active.Objective}>
          <details open>
            <summary>SQL text (read-only, stored in app.QueryLibrary)</summary>
            <pre className="sql" data-testid="ws-query-sql">{active.SqlText}</pre>
          </details>
          <form onSubmit={run} className="toolbar" aria-label="Query parameters">
            {params.map((p) => (
              <label key={p.key} className="field">{p.label}
                {p.type === "date" ? (
                  <input type="date" value={values[p.key] ?? ""} onChange={(e) => setValues({ ...values, [p.key]: e.target.value })} />
                ) : (
                  <input type={p.type === "number" ? "number" : "text"} step={p.type === "number" ? "any" : undefined}
                    value={values[p.key] ?? ""} onChange={(e) => setValues({ ...values, [p.key]: e.target.value })} />
                )}
              </label>
            ))}
            <button type="submit" className="btn btn-primary" disabled={busy} data-testid="ws-query-run">{busy ? "Running…" : "Run query"}</button>
          </form>
          {error && <ErrorBox error={error} />}
          {result && (
            <>
              <div className="toolbar">
                <span className="muted" data-testid="ws-query-summary">{int(result.row_count)} rows · {result.elapsed_ms} ms · parameters {JSON.stringify(result.params)}</span>
                <ExportMenu payload={{ source: "query", id: result.query_id, params: values, max_rows: 5000 }} testId="ws-query-export" />
              </div>
              <ResultGrid columns={result.columns} rows={result.items} testId="ws-query-result" />
            </>
          )}
        </Card>
      )}
      <SqlSource ids={["ws-library", "ws-library-run", "ws-export"]} />
    </>
  );
}

/* ================================================================== Stored procedures */
export function ProceduresPage() {
  const catalog = useApi<{ items: ProcedureCatalogRow[] }>("/v1/workstation/procedures");
  const [tickers, setTickers] = useState("DEMO01,DEMO02");
  const [dsId, setDsId] = useState(1);
  const [busy, setBusy] = useState(false);
  const [cmp, setCmp] = useState<CompareStockResult | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  async function runCompare(e: FormEvent) {
    e.preventDefault();
    setBusy(true); setCmp(null); setError(null);
    try {
      setCmp(await postJson<CompareStockResult>("/v1/workstation/procedures/compare-stocks", { dataset_id: dsId, tickers }));
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, "UNKNOWN", String(err), null));
    } finally {
      setBusy(false);
    }
  }
  const columns = cmp && cmp.items.length ? Object.keys(cmp.items[0]) : [];
  return (
    <>
      <Card title="Stored procedures" subtitle="Business procedures of the database, with their live parameter signatures from sys.parameters.">
        <Async res={catalog}>
          {(c) => (
            <div className="list">
              {c.items.map((p) => (
                <article key={p.ProcedureName} className="item" data-testid={`proc-${p.ProcedureName}`}>
                  <header><code>{p.ProcedureName}</code><strong>{p.Title}</strong></header>
                  <p>{p.Purpose}</p>
                  <dl className="facts">
                    <dt>Parameters</dt><dd>{p.ParametersNote}</dd>
                    <dt>Result</dt><dd>{p.ResultNote}</dd>
                    <dt>Transaction</dt><dd>{p.TransactionNote}</dd>
                    <dt>Errors</dt><dd>{p.ErrorNote}</dd>
                    {p.LiveParameters && <><dt>Live signature</dt><dd><code>{p.LiveParameters}</code></dd></>}
                  </dl>
                </article>
              ))}
            </div>
          )}
        </Async>
      </Card>
      <Card title="Run api.usp_CompareStocks" subtitle="The verified comparison procedure for two or three tickers on exact common dates.">
        <form onSubmit={runCompare} className="toolbar" aria-label="Run compare stocks">
          <label className="field">Dataset id
            <input type="number" min={1} value={dsId} onChange={(e) => setDsId(Number(e.target.value))} />
          </label>
          <label className="field">Tickers (comma separated)
            <input type="text" value={tickers} onChange={(e) => setTickers(e.target.value.toUpperCase())} />
          </label>
          <button type="submit" className="btn btn-primary" disabled={busy}>{busy ? "Running…" : "Execute procedure"}</button>
        </form>
        {error && <ErrorBox error={error} />}
        {cmp && (
          <>
            <h3>Result set 1 — summary ({cmp.elapsed_ms} ms)</h3>
            <ResultGrid columns={cmp.summary.length ? Object.keys(cmp.summary[0]) : []} rows={cmp.summary as unknown as Record<string, unknown>[]} testId="ws-compare-summary" />
            <h3>Result set 2 — indexed observations</h3>
            <ExportMenu payload={{ source: "query", id: "W16", params: { dataset_id: dsId } }} testId="ws-compare-export" />
            <ResultGrid columns={columns} rows={cmp.items as unknown as Record<string, unknown>[]} testId="ws-compare-rows" />
          </>
        )}
      </Card>
      <SqlSource ids={["ws-procedures", "ws-compare-stocks"]} />
    </>
  );
}

/* ================================================================== Functions */
export function FunctionsPage() {
  const catalog = useApi<{ items: FunctionCatalogRow[] }>("/v1/workstation/functions");
  const [fn, setFn] = useState("dbo.fn_CalculateReturn");
  const [dataset_id, setDatasetId] = useState("4");
  const [ticker, setTicker] = useState("VNM");
  const [start_price, setStart] = useState("100");
  const [end_price, setEnd] = useState("110");
  const [result, setResult] = useState<{ function: string; result: unknown; note: string | null; elapsed_ms: number } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  async function evaluate(e: FormEvent) {
    e.preventDefault();
    setBusy(true); setError(null); setResult(null);
    const args: Record<string, string> = fn === "dbo.fn_CalculateReturn"
      ? { start_price, end_price }
      : fn === "app.fn_PriceHistory" ? { dataset_id, ticker } : { dataset_id };
    try {
      setResult(await postJson(`/v1/workstation/functions/${fn}/evaluate`, { args }));
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, "UNKNOWN", String(err), null));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <Card title="User-defined functions" subtitle="Scalar and table-valued functions with their purpose and call signature.">
        <Async res={catalog}>
          {(c) => (
            <div className="list">
              {c.items.map((f) => (
                <article key={f.FunctionName} className="item" data-testid={`fn-${f.FunctionName}`}>
                  <header><code>{f.FunctionName}</code><strong>{f.Title}</strong></header>
                  <p>{f.Purpose}</p>
                  <dl className="facts">
                    <dt>Parameters</dt><dd>{f.ParametersNote}</dd>
                    <dt>Returns</dt><dd>{f.ResultNote}</dd>
                    <dt>Example</dt><dd><code>{f.ExampleSql}</code></dd>
                    {f.LiveParameters && <><dt>Live signature</dt><dd><code>{f.LiveParameters}</code></dd></>}
                  </dl>
                </article>
              ))}
            </div>
          )}
        </Async>
      </Card>
      <Card title="Evaluate a function" subtitle="Runs app.usp_EvaluateFunction against the live database.">
        <form onSubmit={evaluate} className="toolbar" aria-label="Evaluate function">
          <label className="field">Function
            <select value={fn} onChange={(e) => setFn(e.target.value)}>
              {["dbo.fn_CalculateReturn", "app.fn_PriceHistory", "app.fn_MarketInstruments", "app.fn_MarketBreadth"].map((f) => <option key={f}>{f}</option>)}
            </select>
          </label>
          {fn === "dbo.fn_CalculateReturn" ? (
            <>
              <label className="field">Start price<input type="number" step="any" value={start_price} onChange={(e) => setStart(e.target.value)} /></label>
              <label className="field">End price<input type="number" step="any" value={end_price} onChange={(e) => setEnd(e.target.value)} /></label>
            </>
          ) : (
            <>
              <label className="field">Dataset id<input type="number" min={1} value={dataset_id} onChange={(e) => setDatasetId(e.target.value)} /></label>
              {fn === "app.fn_PriceHistory" && <label className="field">Ticker<input type="text" value={ticker} onChange={(e) => setTicker(e.target.value.toUpperCase())} /></label>}
            </>
          )}
          <button type="submit" className="btn btn-primary" disabled={busy}>{busy ? "Evaluating…" : "Evaluate"}</button>
        </form>
        {error && <ErrorBox error={error} />}
        {result && (
          <div className="callout" data-testid="ws-fn-result">
            <strong>{result.function}</strong> returned <code>{JSON.stringify(result.result)}</code> in {result.elapsed_ms} ms.
            {result.note && <p className="muted">{result.note}</p>}
          </div>
        )}
      </Card>
      <SqlSource ids={["ws-functions", "ws-fn-eval"]} />
    </>
  );
}

/* ================================================================== Integrity & transactions */
const CASES: { key: string; label: string; expect: string }[] = [
  { key: "PK", label: "Primary key", expect: "duplicate key rejected (2627)" },
  { key: "FK", label: "Foreign key", expect: "orphan reference rejected (547)" },
  { key: "UNIQUE", label: "Unique constraint", expect: "duplicate value rejected (2627)" },
  { key: "NOTNULL", label: "NOT NULL", expect: "missing required value rejected (515)" },
  { key: "CHECK", label: "CHECK constraint", expect: "rule violation rejected (547)" },
  { key: "DEFAULT", label: "DEFAULT value", expect: "column takes its declared default" },
  { key: "COMMIT", label: "BEGIN TRAN / COMMIT", expect: "row survives the transaction" },
  { key: "ROLLBACK", label: "BEGIN TRAN / ROLLBACK", expect: "row is discarded" },
];
export function IntegrityPage() {
  const [busy, setBusy] = useState<string | null>(null);
  const [out, setOut] = useState<Record<string, IntegrityResult>>({});
  const [error, setError] = useState<ApiError | null>(null);
  async function run(key: string) {
    setBusy(key); setError(null);
    try {
      const r = await postJson<IntegrityResult>(`/v1/workstation/integrity/${key}`, {});
      setOut((o) => ({ ...o, [key]: r }));
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, "UNKNOWN", String(err), null));
    } finally {
      setBusy(null);
    }
  }
  async function runAll() {
    for (const c of CASES) await run(c.key);
  }
  return (
    <>
      <Card title="Integrity and transactions" subtitle="Each button executes a real statement against SQL Server and reports the error number the engine actually returned (app.usp_IntegrityDemo)."
        actions={<button type="button" className="btn btn-ghost" disabled={busy !== null} onClick={runAll}>Run all</button>}>
        <Table testId="ws-integrity-table" head={["Demonstration", "Expected", "Observed error", "Outcome", "Detail", ""]}>
          {CASES.map((c) => {
            const r = out[c.key];
            return (
              <tr key={c.key} data-testid={`integrity-${c.key}`}>
                <td><strong>{c.label}</strong></td><td className="muted">{c.expect}</td>
                <td className="r">{r ? (r.ObservedErrorNumber === null ? DASH : r.ObservedErrorNumber) : DASH}</td>
                <td>{r ? (r.OutcomeAsExpected ? <span className="pill pill-ok">As expected</span> : <span className="pill pill-failed">Unexpected</span>) : <span className="muted">not run</span>}</td>
                <td>{r ? r.Detail : DASH}</td>
                <td><button type="button" className="btn btn-ghost btn-sm" disabled={busy !== null} onClick={() => run(c.key)}>{busy === c.key ? "Running…" : "Run"}</button></td>
              </tr>
            );
          })}
        </Table>
        {error && <ErrorBox error={error} />}
        <p className="muted">Write demonstrations run inside transactions that are rolled back; only the COMMIT demonstration leaves a row, in the dedicated table app.TransactionDemoLog.</p>
      </Card>
      <SqlSource ids={["ws-integrity"]} />
    </>
  );
}

/* ================================================================== Index performance */
export function IndexPerformancePage() {
  const [busy, setBusy] = useState<string | null>(null);
  const [out, setOut] = useState<{ INDEXED?: IndexDemoResult; SCAN?: IndexDemoResult }>({});
  const [error, setError] = useState<ApiError | null>(null);
  async function run(mode: "INDEXED" | "SCAN") {
    setBusy(mode); setError(null);
    try {
      const r = await getJson<IndexDemoResult>(`/v1/workstation/performance/index-demo?mode=${mode}&dataset_id=4`);
      setOut((o) => ({ ...o, [mode]: r }));
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, "UNKNOWN", String(err), null));
    } finally {
      setBusy(null);
    }
  }
  const a = out.INDEXED, b = out.SCAN;
  const diff = a?.logical_reads != null && b?.logical_reads != null ? b.logical_reads - a.logical_reads : null;
  return (
    <>
      <Card title="Index performance" subtitle="The same aggregate runs through the filtered index and through a table scan; STATISTICS IO reports the logical reads of each path.">
        <div className="toolbar">
          <button type="button" className="btn btn-primary" disabled={busy !== null} onClick={() => run("INDEXED")} data-testid="index-run-indexed">{busy === "INDEXED" ? "Running…" : "Run indexed path"}</button>
          <button type="button" className="btn btn-ghost" disabled={busy !== null} onClick={() => run("SCAN")} data-testid="index-run-scan">{busy === "SCAN" ? "Running…" : "Run table scan"}</button>
        </div>
        {error && <ErrorBox error={error} />}
        <Table testId="ws-index-table" head={["Mode", "Logical reads", "Elapsed", "Checksum"]}>
          {(["INDEXED", "SCAN"] as const).map((m) => {
            const r = out[m];
            return (
              <tr key={m} data-testid={`index-${m}`}>
                <td><strong>{m}</strong></td><td className="r">{r ? (r.logical_reads === null ? DASH : int(r.logical_reads)) : DASH}</td>
                <td className="r">{r?.row ? String(r.row["ElapsedMs"] ?? r.row["ElapsedMs_"] ?? DASH) : DASH}</td>
                <td>{r?.row ? <code>{JSON.stringify(r.row)}</code> : DASH}</td>
              </tr>
            );
          })}
        </Table>
        {diff !== null && (
          <p data-testid="ws-index-diff"><strong>Difference:</strong> the table scan performed {int(diff)} more logical reads than the indexed path ({a?.logical_reads} vs {b?.logical_reads}).</p>
        )}
      </Card>
      <SqlSource ids={["ws-index-demo"]} />
    </>
  );
}
