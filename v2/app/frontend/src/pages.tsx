import { useEffect, useMemo, useState, type FormEvent } from "react";
import { ApiError, postForm } from "./api";
import { Async, Card, ErrorBox, Kpi, Pager, SqlSource, Table, DASH, flag, int, num, pct, statusClass, text } from "./components";
import { useDataset } from "./context";
import { MarketChart } from "./MarketCharts";
import type {
  CalendarResponse, CompareResponse, Dataset, ForecastResponse, ImportBatch, ModelRun, Overview, Paged, PerformanceRow, QualityResponse, RejectsResponse,
  SeriesResponse, SqlMapEntry, StockRow, UploadResult,
} from "./types";
import { useApi } from "./useApi";

const COLORS = ["#2563eb", "#d97706", "#059669"];

/* ------------------------------------------------------------------ Command center */
export function OverviewPage() {
  const res = useApi<Overview>("/v1/overview");
  const { datasets } = useDataset();
  return (
    <>
      <Card title="Database overview" subtitle="Live counts computed by SQL Server on the base tables (api.vw_Overview).">
        <Async res={res}>
          {(o) => (
            <div className="kpis">
              <Kpi id="Datasets" label="Datasets" value={int(o.Datasets)} />
              <Kpi id="Stocks" label="Instruments" value={int(o.Stocks)} />
              <Kpi id="PriceRows" label="Price observations" value={int(o.PriceRows)} />
              <Kpi id="TradingDays" label="Calendar sessions" value={int(o.TradingDays)} />
              <Kpi id="ModelRuns" label="Model runs" value={int(o.ModelRuns)} />
              <Kpi id="Predictions" label="Stored forecasts" value={int(o.Predictions)} />
              <Kpi id="ImportBatches" label="Import batches" value={int(o.ImportBatches)} hint={`${int(o.FailedImportBatches)} failed · ${int(o.OpenImportBatches)} open`} />
              <Kpi id="RejectedRows" label="Rejected rows" value={int(o.RejectedRows)} />
              <Kpi id="LastPriceDate" label="Latest price date" value={text(o.LastPriceDate)} />
            </div>
          )}
        </Async>
      </Card>
      <Card title="Registered datasets" subtitle="Every dataset declares its data kind, rights status and price basis.">
        <DatasetTable datasets={datasets} />
      </Card>
      <SqlSource ids={["overview", "datasets"]} />
    </>
  );
}

export function DatasetTable({ datasets }: { datasets: Dataset[] }) {
  return (
    <Table testId="datasets-table" head={["Code", "Data kind", "Rights", "Price basis", "Observed through", "Price rows", "Instruments priced", "Sessions", "Runs", "Batches"]}>
      {datasets.map((d) => (
        <tr key={d.DatasetId} data-testid={`dataset-${d.DatasetId}`}>
          <td><strong>{d.DatasetCode}</strong></td>
          <td>{d.DataKind}</td>
          <td>{d.RightsStatus}</td>
          <td>{d.PriceBasis} / {d.AdjustmentBasis}</td>
          <td>{d.ObservedThrough}</td>
          <td className="r" data-col="PriceRows">{int(d.PriceRows)}</td>
          <td className="r" data-col="StocksWithPrices">{int(d.StocksWithPrices)}</td>
          <td className="r" data-col="TradingDays">{int(d.TradingDays)}</td>
          <td className="r">{int(d.ModelRuns)}</td>
          <td className="r">{int(d.ImportBatches)}</td>
        </tr>
      ))}
    </Table>
  );
}

/* ------------------------------------------------------------------ Dataset & CSV import (verified single-step path) */
export function DataPage() {
  const { datasets, dataset, reload } = useDataset();
  const [target, setTarget] = useState<number>(dataset.DatasetId);
  const [mode, setMode] = useState<"ABORT" | "SKIP">("ABORT");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<UploadResult | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    setBusy(true); setResult(null); setError(null);
    const form = new FormData();
    form.set("dataset_id", String(target));
    form.set("on_reject", mode);
    form.set("file", file);
    try {
      setResult(await postForm<UploadResult>("/v1/imports", form));
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, "UNKNOWN", String(err), null));
    } finally {
      setBusy(false);
      reload();
    }
  }
  const failedBatch = error?.extra?.batch as UploadResult["batch"] | undefined;
  return (
    <>
      <Card title="Datasets" subtitle="Every registered dataset with its rights status and volume."><DatasetTable datasets={datasets} /></Card>
      <Card title="Import prices from CSV (single step)" subtitle="The file is staged as text and loaded by dbo.usp_ImportDailyPrices; every rule (9 rejection reasons, ABORT/SKIP, duplicate SHA-256) lives in SQL.">
        <form onSubmit={submit} className="toolbar" aria-label="CSV import">
          <label className="field">Dataset
            <select value={target} onChange={(e) => setTarget(Number(e.target.value))}>
              {datasets.map((d) => <option key={d.DatasetId} value={d.DatasetId}>{d.DatasetCode}</option>)}
            </select>
          </label>
          <fieldset className="radios">
            <legend>When a row is rejected</legend>
            <label><input type="radio" name="legacy_mode" checked={mode === "ABORT"} onChange={() => setMode("ABORT")} /> ABORT the file</label>
            <label><input type="radio" name="legacy_mode" checked={mode === "SKIP"} onChange={() => setMode("SKIP")} /> SKIP the row</label>
          </fieldset>
          <label className="field">CSV file
            <input type="file" accept=".csv,text/csv" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          </label>
          <button type="submit" className="btn btn-primary" disabled={!file || busy}>{busy ? "Importing…" : "Import"}</button>
        </form>
        {result && (
          <div className="ok-box" role="status" data-testid="import-result">
            Batch #{result.batch.batch_id}: <strong>{result.batch.status}</strong> — received {int(result.batch.rows_received)}, accepted{" "}
            <span data-testid="import-accepted">{int(result.batch.rows_accepted)}</span>, already present {int(result.batch.rows_already_present)}, rejected {int(result.batch.rows_rejected)}.
            <br /><small>SHA-256 (computed by the server): <code>{result.batch.sha256}</code></small>
          </div>
        )}
        {error && (
          <div data-testid="import-error">
            <ErrorBox error={error} />
            {failedBatch && <p>The ledger already recorded batch #{failedBatch.batch_id} ({failedBatch.status}) — see “Import ledger”.</p>}
          </div>
        )}
      </Card>
      <SqlSource ids={["datasets", "import-upload"]} />
    </>
  );
}

/* ------------------------------------------------------------------ Instruments (point-in-time) */
export function StocksPage() {
  const { dataset } = useDataset();
  const [q, setQ] = useState("");
  const [sort, setSort] = useState("ticker");
  const [desc, setDesc] = useState(false);
  const [asof, setAsof] = useState(dataset.ObservedThrough);
  const [offset, setOffset] = useState(0);
  useEffect(() => { setAsof(dataset.ObservedThrough); setOffset(0); }, [dataset.DatasetId, dataset.ObservedThrough]);
  const res = useApi<Paged<StockRow>>(`/v1/datasets/${dataset.DatasetId}/stocks${qsFrom({ q, sort, desc, asof, offset, limit: 10 })}`);
  return (
    <>
      <Card title={`Instrument catalogue — ${dataset.DatasetCode}`} subtitle="Price coverage and point-in-time index membership as of the chosen date.">
        <div className="toolbar">
          <label className="field">Search ticker or name
            <input type="search" value={q} placeholder="e.g. VNM" onChange={(e) => { setQ(e.target.value); setOffset(0); }} />
          </label>
          <label className="field">Sort by
            <select value={sort} onChange={(e) => setSort(e.target.value)}>
              <option value="ticker">Ticker</option><option value="rows">Price rows</option><option value="first">First date</option><option value="last">Last date</option>
            </select>
          </label>
          <label className="check"><input type="checkbox" checked={desc} onChange={(e) => setDesc(e.target.checked)} /> Descending</label>
          <label className="field">Universe membership as of
            <input type="date" value={asof} onChange={(e) => setAsof(e.target.value)} />
          </label>
        </div>
        <Async res={res}>
          {(p) => (
            <>
              <Table testId="stocks-table" head={["Ticker", "Company", "Industry", "Price rows", "First date", "Last date", "In universe"]}>
                {p.items.map((s) => (
                  <tr key={s.StockId} data-testid={`stock-${s.Ticker}`}>
                    <td><strong>{s.Ticker}</strong></td><td>{text(s.CompanyName)}</td><td>{text(s.IndustryName)}</td>
                    <td className="r" data-col="PriceRows">{int(s.PriceRows)}</td>
                    <td>{text(s.FirstObservedDate)}</td><td>{text(s.LastObservedDate)}</td><td data-col="InUniverse">{flag(s.InUniverseAsOf)}</td>
                  </tr>
                ))}
              </Table>
              <Pager total={p.total} limit={p.limit} offset={p.offset} onChange={setOffset} />
            </>
          )}
        </Async>
      </Card>
      <SqlSource ids={["stocks"]} />
    </>
  );
}

/* ------------------------------------------------------------------ Trading calendar */
export function CalendarPage() {
  const { dataset } = useDataset();
  const [gaps, setGaps] = useState(false);
  const res = useApi<CalendarResponse>(`/v1/datasets/${dataset.DatasetId}/calendar${qsFrom({ only_gaps: gaps })}`);
  const wd = ["", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  return (
    <>
      <Card title={`Trading calendar — ${dataset.DatasetCode}`}>
        <label className="check"><input type="checkbox" checked={gaps} onChange={(e) => setGaps(e.target.checked)} /> Only sessions with a missing instrument in the universe</label>
        <Async res={res}>
          {(c) => (
            <>
              <p className="muted" data-testid="calendar-summary">
                {c.items.length} sessions shown · observed through {c.observed_through} · {c.has_universe ? "point-in-time index universe" : "no universe declared: expectations are not defined"}
              </p>
              <Table testId="calendar-table" head={["Date", "Weekday", "Instruments priced", "Expected members", "Missing", "Status"]}>
                {c.items.map((r) => (
                  <tr key={r.TradeDate} data-testid={`day-${r.TradeDate}`}>
                    <td>{r.TradeDate}</td><td>{wd[r.IsoWeekday]}</td>
                    <td className="r" data-col="StocksWithPrice">{int(r.StocksWithPrice)}</td>
                    <td className="r">{int(r.ExpectedMembers)}</td>
                    <td className="r" data-col="MissingInUniverse">{int(r.MissingInUniverse)}</td>
                    <td>{r.BeyondObserved ? <span className="pill pill-beyond">Not yet observed</span> : r.MissingInUniverse ? <span className="pill pill-gap">Gap</span> : <span className="pill pill-ok">Complete</span>}</td>
                  </tr>
                ))}
              </Table>
            </>
          )}
        </Async>
      </Card>
      <SqlSource ids={["calendar"]} />
    </>
  );
}

/* ------------------------------------------------------------------ shared ticker picker */
function usePricedTickers(ds: Dataset) {
  const res = useApi<Paged<StockRow>>(`/v1/datasets/${ds.DatasetId}/stocks${qsFrom({ limit: 500, sort: "ticker" })}`);
  const tickers = useMemo(() => (res.status === "success" ? res.data.items.filter((s) => s.PriceRows > 0).map((s) => s.Ticker) : []), [res]);
  return { res, tickers };
}

/* ------------------------------------------------------------------ Price explorer */
export function MarketPage() {
  const { dataset } = useDataset();
  const { res: list, tickers } = usePricedTickers(dataset);
  const [pick, setPick] = useState<string>("");
  const ticker = tickers.includes(pick) ? pick : tickers[0] ?? "";
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const res = useApi<SeriesResponse>(ticker ? `/v1/datasets/${dataset.DatasetId}/stocks/${ticker}/series${qsFrom({ from, to })}` : null);
  return (
    <>
      <Card title={`Price and volume — ${dataset.DatasetCode}`}>
        <div className="toolbar">
          <label className="field">Ticker
            <select value={ticker} onChange={(e) => setPick(e.target.value)} aria-label="Ticker">
              {tickers.map((t) => <option key={t}>{t}</option>)}
            </select>
          </label>
          <label className="field">From<input type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></label>
          <label className="field">To<input type="date" value={to} onChange={(e) => setTo(e.target.value)} /></label>
        </div>
        {list.status === "error" && <ErrorBox error={list.error} />}
        {ticker === "" && list.status === "success" && <p className="muted">This dataset has no price rows.</p>}
        <Async res={res}>
          {(s) => {
            const dates = s.items.map((r) => r.TradeDate);
            const m = s.summary;
            return (
              <>
                <h3 data-testid="series-title">{s.ticker} · {text(s.company)} · {text(s.industry)}</h3>
                <div className="kpis">
                  <Kpi id="Observations" label="Observed sessions" value={int(m.Observations)} hint={`${int(m.MissingSessions)} missing`} />
                  <Kpi id="LastClose" label="Last close" value={num(m.LastClose, 4)} />
                  <Kpi id="PeriodReturnPct" label="Period return" value={pct(m.PeriodReturnPct)} />
                  <Kpi id="AnnualizedVolatilityPct" label="Annualised volatility" value={pct(m.AnnualizedVolatilityPct)} hint={`${int(m.ValidReturnCount)} daily returns`} />
                  <Kpi id="HighestClose" label="Highest close" value={num(m.HighestClose, 4)} />
                  <Kpi id="LowestClose" label="Lowest close" value={num(m.LowestClose, 4)} />
                  <Kpi id="TotalVolume" label="Total volume" value={int(m.TotalVolume)} />
                  <Kpi id="LatestMa20" label="Latest MA20" value={num(m.LatestMa20, 4)} />
                </div>
                <MarketChart title="Close price" dates={dates} digits={4} series={[
                  { name: "Close", color: COLORS[0], values: s.items.map((r) => r.ClosePrice) },
                  { name: "MA20", color: COLORS[1], values: s.items.map((r) => r.Ma20) },
                  { name: "MA50", color: COLORS[2], values: s.items.map((r) => r.Ma50) },
                ]} />
                <MarketChart title="Volume" dates={dates} bars digits={0} series={[{ name: "Volume", color: "#64748b", values: s.items.map((r) => r.Volume) }]} />
                <details>
                  <summary>Method</summary>
                  <ul>{Object.entries(s.method).map(([k, v]) => <li key={k}><strong>{k}</strong>: {v}</li>)}</ul>
                </details>
              </>
            );
          }}
        </Async>
      </Card>
      <SqlSource ids={["series"]} />
    </>
  );
}

/* ------------------------------------------------------------------ Comparison */
export function ComparePage() {
  const { dataset } = useDataset();
  const { tickers } = usePricedTickers(dataset);
  const [chosen, setChosen] = useState<string[]>([]);
  const effective = chosen.filter((t) => tickers.includes(t));
  const ready = effective.length >= 2 && effective.length <= 3;
  const res = useApi<CompareResponse>(ready ? `/v1/datasets/${dataset.DatasetId}/compare${qsFrom({ tickers: effective.join(",") })}` : null);
  const toggle = (t: string) => setChosen((c) => (c.includes(t) ? c.filter((x) => x !== t) : c.length >= 3 ? c : [...c, t]));
  return (
    <>
      <Card title={`Compare instruments — ${dataset.DatasetCode}`} subtitle="Exact common dates, indexed to 100 at the first shared session.">
        <fieldset className="chips">
          <legend>Select two or three tickers</legend>
          {tickers.map((t) => (
            <label key={t}><input type="checkbox" checked={effective.includes(t)} onChange={() => toggle(t)} disabled={!effective.includes(t) && effective.length >= 3} /> {t}</label>
          ))}
        </fieldset>
        {!ready && <p className="muted">Select at least two tickers.</p>}
        <Async res={res}>
          {(c) => {
            const dates = [...new Set(c.items.map((r) => r.TradeDate))].sort();
            const names = c.summary.map((s) => s.Ticker);
            return (
              <>
                <MarketChart title="Indexed performance (100)" dates={dates} digits={2} series={names.map((n, i) => ({
                  name: n, color: COLORS[i], values: dates.map((d) => c.items.find((r) => r.Ticker === n && r.TradeDate === d)?.Index100 ?? null),
                }))} />
                <Table testId="compare-table" head={["Ticker", "Common dates", "From", "To", "First close", "Last close", "Period return", "Max index", "Min index"]}>
                  {c.summary.map((s) => (
                    <tr key={s.Ticker} data-testid={`compare-${s.Ticker}`}>
                      <td><strong>{s.Ticker}</strong></td><td className="r" data-col="CommonDates">{int(s.CommonDates)}</td><td>{s.FirstDate}</td><td>{s.LastDate}</td>
                      <td className="r">{num(s.FirstClose, 4)}</td><td className="r">{num(s.LastClose, 4)}</td>
                      <td className="r" data-col="PeriodReturnPct">{pct(s.PeriodReturnPct)}</td><td className="r">{num(s.MaxIndex100)}</td><td className="r">{num(s.MinIndex100)}</td>
                    </tr>
                  ))}
                </Table>
              </>
            );
          }}
        </Async>
      </Card>
      <SqlSource ids={["compare"]} />
    </>
  );
}

/* ------------------------------------------------------------------ Forecasts */
export function ForecastsPage() {
  const { dataset } = useDataset();
  const runs = useApi<{ items: ModelRun[] }>(`/v1/models/runs${qsFrom({ dataset_id: dataset.DatasetId })}`);
  const [runPick, setRunPick] = useState<number | null>(null);
  const runId = runs.status === "success" ? (runs.data.items.find((r) => r.RunId === runPick)?.RunId ?? runs.data.items[0]?.RunId ?? null) : null;
  const [asof, setAsof] = useState(dataset.ObservedThrough);
  const [status, setStatus] = useState("");
  const [ticker, setTicker] = useState("");
  const [offset, setOffset] = useState(0);
  useEffect(() => { setAsof(dataset.ObservedThrough); setOffset(0); }, [dataset.DatasetId, dataset.ObservedThrough]);
  const res = useApi<ForecastResponse>(runId ? `/v1/models/runs/${runId}/forecasts${qsFrom({ asof, status, ticker, offset, limit: 15 })}` : null);
  return (
    <>
      <Card title={`Stored forecasts — ${dataset.DatasetCode}`}>
        <Async res={runs}>
          {(r) => r.items.length === 0 ? <p className="muted">This dataset has no model runs.</p> : (
            <div className="toolbar">
              <label className="field">Run
                <select value={runId ?? ""} onChange={(e) => { setRunPick(Number(e.target.value)); setOffset(0); }}>
                  {r.items.map((x) => <option key={x.RunId} value={x.RunId}>{x.RunCode} (H={x.HorizonSessions})</option>)}
                </select>
              </label>
              <label className="field">Evaluate as of<input type="date" value={asof} onChange={(e) => { setAsof(e.target.value); setOffset(0); }} /></label>
              <label className="field">Status
                <select value={status} onChange={(e) => { setStatus(e.target.value); setOffset(0); }}>
                  <option value="">All</option>
                  {["ELIGIBLE", "IMMATURE", "BEYOND_OBSERVED", "MISSING_ORIGIN_PRICE", "MISSING_TARGET_PRICE"].map((s) => <option key={s}>{s}</option>)}
                </select>
              </label>
              <label className="field">Ticker<input value={ticker} onChange={(e) => { setTicker(e.target.value.toUpperCase()); setOffset(0); }} maxLength={20} /></label>
            </div>
          )}
        </Async>
        <Async res={res}>
          {(f) => (
            <>
              <p data-testid="forecast-status-counts" className="chips">
                {f.by_status.map((b) => <span key={b.EvalStatus} className={statusClass(b.EvalStatus)} data-status={b.EvalStatus}>{b.EvalStatus}: <b>{int(b.n)}</b></span>)}
              </p>
              <Table testId="forecast-table" head={["Ticker", "Origin", "Target", "P(up)", "Threshold", "Status", "Forecast", "Actual", "Actual return", "Brier"]}>
                {f.items.map((r) => (
                  <tr key={`${r.Ticker}-${r.OriginDate}`}>
                    <td>{r.Ticker}</td><td>{r.OriginDate}</td><td>{r.TargetDate}</td><td className="r">{num(r.ProbabilityPositive, 4)}</td><td className="r">{num(r.Threshold, 2)}</td>
                    <td><span className={statusClass(r.EvalStatus)}>{r.EvalStatus}</span></td>
                    <td>{r.PredictedLabel === null ? DASH : r.PredictedLabel ? "Up" : "Not up"}</td>
                    <td>{r.ActualLabel === null ? DASH : r.ActualLabel ? "Up" : "Not up"}</td>
                    <td className="r">{pct(r.ActualSourceCloseReturnPct)}</td><td className="r">{num(r.BrierContribution, 4)}</td>
                  </tr>
                ))}
              </Table>
              <Pager total={f.total} limit={f.limit} offset={f.offset} onChange={setOffset} />
            </>
          )}
        </Async>
      </Card>
      <SqlSource ids={["model-runs", "forecasts"]} />
    </>
  );
}

/* ------------------------------------------------------------------ Model performance */
export function PerformancePage() {
  const { dataset } = useDataset();
  const [asof, setAsof] = useState(dataset.ObservedThrough);
  const [only, setOnly] = useState(true);
  useEffect(() => setAsof(dataset.ObservedThrough), [dataset.DatasetId, dataset.ObservedThrough]);
  const res = useApi<{ asof: string; items: PerformanceRow[] }>(`/v1/models/performance${qsFrom({ asof, dataset_id: only ? dataset.DatasetId : undefined })}`);
  return (
    <>
      <Card title="Model performance" subtitle="One evaluation definition: stored = evaluated + excluded; NULL means not yet observable, never zero.">
        <div className="toolbar">
          <label className="field">Evaluate as of<input type="date" value={asof} onChange={(e) => setAsof(e.target.value)} /></label>
          <label className="check"><input type="checkbox" checked={only} onChange={(e) => setOnly(e.target.checked)} /> Current dataset only</label>
        </div>
        <Async res={res}>
          {(p) => (
            <Table testId="performance-table" head={["Run", "Model", "Dataset", "H", "Stored", "Evaluated", "Excluded", "Immature", "Beyond observed", "Coverage", "Accuracy", "Brier", "Log loss"]}>
              {p.items.map((r) => (
                <tr key={r.RunId} data-testid={`perf-${r.RunId}`}>
                  <td>{r.RunCode}</td><td>{r.ModelCode}</td><td>{r.DatasetCode}</td><td className="r">{r.HorizonSessions}</td>
                  <td className="r" data-col="StoredRows">{int(r.StoredRows)}</td><td className="r" data-col="EvaluatedRows">{int(r.EvaluatedRows)}</td><td className="r" data-col="ExcludedRows">{int(r.ExcludedRows)}</td>
                  <td className="r">{int(r.ImmatureRows)}</td><td className="r">{int(r.BeyondObservedRows)}</td>
                  <td className="r">{pct(r.EvaluationCoverage === null ? null : r.EvaluationCoverage * 100, 1)}</td>
                  <td className="r" data-col="Accuracy">{num(r.Accuracy, 4)}</td><td className="r" data-col="BrierScore">{num(r.BrierScore, 4)}</td><td className="r" data-col="NaturalLogLoss">{num(r.NaturalLogLoss, 4)}</td>
                </tr>
              ))}
            </Table>
          )}
        </Async>
      </Card>
      <SqlSource ids={["performance"]} />
    </>
  );
}

/* ------------------------------------------------------------------ Data quality */
export function QualityPage() {
  const { dataset } = useDataset();
  const res = useApi<QualityResponse>(`/v1/datasets/${dataset.DatasetId}/quality`);
  return (
    <>
      <Card title={`Data quality — ${dataset.DatasetCode}`}>
        <Async res={res}>
          {(q) => (
            <>
              <h3>Cell classes (instrument × session)</h3>
              <Table testId="cell-classes" head={["Class", "Cells"]}>
                {q.cell_classes.map((c) => <tr key={c.CellClass} data-testid={`cell-${c.CellClass}`}><td>{c.CellClass}</td><td className="r" data-col="n">{int(c.n)}</td></tr>)}
              </Table>
              {q.cell_classes.length === 0 && <p className="muted">This dataset has no price rows yet.</p>}
              <h3>Coverage by instrument</h3>
              <Table testId="coverage-table" head={["Ticker", "Expectation basis", "Expected sessions", "Observed", "Missing", "Outside window", "Coverage"]}>
                {q.coverage.map((c) => (
                  <tr key={c.Ticker} data-testid={`coverage-${c.Ticker}`}>
                    <td>{c.Ticker}</td><td>{text(c.ExpectationBasis)}</td><td className="r">{int(c.ExpectedSessions)}</td><td className="r">{int(c.ObservedExpected)}</td>
                    <td className="r" data-col="MissingSessions">{int(c.MissingSessions)}</td><td className="r">{int(c.ObservedOutsideWindow)}</td><td className="r">{pct(c.CoverageRatio === null ? null : c.CoverageRatio * 100, 1)}</td>
                  </tr>
                ))}
              </Table>
              <h3>Genuine gaps (MISSING_IN_UNIVERSE)</h3>
              {q.missing_cells.length === 0 ? <p className="muted">None.</p> : (
                <ul data-testid="missing-cells">{q.missing_cells.map((m) => <li key={`${m.Ticker}${m.TradeDate}`}>{m.Ticker} · {m.TradeDate}</li>)}</ul>
              )}
            </>
          )}
        </Async>
      </Card>
      <SqlSource ids={["coverage"]} />
    </>
  );
}

/* ------------------------------------------------------------------ Import ledger */
export function ImportsPage() {
  const { dataset } = useDataset();
  const [all, setAll] = useState(true);
  const [batch, setBatch] = useState<number | null>(null);
  const res = useApi<{ items: ImportBatch[] }>(`/v1/imports${qsFrom({ dataset_id: all ? undefined : dataset.DatasetId })}`);
  const rej = useApi<RejectsResponse>(batch ? `/v1/imports/${batch}/rejects` : null);
  return (
    <>
      <Card title="Import ledger" subtitle="Every load is recorded with its source, SHA-256 and reconciliation against dbo.DailyPrice.">
        <label className="check"><input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} /> All datasets</label>
        <Async res={res}>
          {(r) => (
            <Table testId="imports-table" head={["#", "Dataset", "Source", "Status", "Received", "Accepted", "Already present", "Rejected", "Rows in DailyPrice", "Reconciled", "SHA-256", ""]}>
              {r.items.map((b) => (
                <tr key={b.BatchId} data-testid={`batch-${b.BatchId}`}>
                  <td>{b.BatchId}</td><td>{b.DatasetCode}</td><td title={b.SourceLabel}>{b.SourceKind}</td><td><span className={statusClass(b.Status)}>{b.Status}</span></td>
                  <td className="r">{int(b.RowsReceived)}</td><td className="r" data-col="RowsAccepted">{int(b.RowsAccepted)}</td><td className="r">{int(b.RowsAlreadyPresent)}</td>
                  <td className="r" data-col="RowsRejected">{int(b.RowsRejected)}</td><td className="r" data-col="RowsInDailyPrice">{int(b.RowsInDailyPrice)}</td><td>{flag(b.LedgerMatchesData)}</td>
                  <td><code title={b.SourceSha256}>{b.SourceSha256.slice(0, 10)}…</code></td>
                  <td><button type="button" className="btn btn-ghost btn-sm" onClick={() => setBatch(b.BatchId)} disabled={b.RowsRejected === 0 && b.Status !== "FAILED"}>Rejected rows</button></td>
                </tr>
              ))}
            </Table>
          )}
        </Async>
      </Card>
      {batch !== null && (
        <Card title={`Rejected rows of batch #${batch}`}>
          <Async res={rej}>
            {(r) => (
              <>
                <p className="chips">{r.by_reason.map((x) => <span key={x.ReasonCode} className="pill">{x.ReasonCode}: <b>{int(x.RejectedRows)}</b></span>)}</p>
                {r.batch.FailureReason && <p className="muted">Failure reason: {r.batch.FailureReason}</p>}
                <Table testId="rejects-table" head={["Row", "Reason", "Detail", "Raw record"]}>
                  {r.items.map((x) => <tr key={x.RowNumber}><td>{x.RowNumber}</td><td>{x.ReasonCode}</td><td>{text(x.ReasonDetail)}</td><td><code>{x.RawRecord}</code></td></tr>)}
                </Table>
              </>
            )}
          </Async>
        </Card>
      )}
      <SqlSource ids={["imports", "import-rejects"]} />
    </>
  );
}

/* ------------------------------------------------------------------ SQL map */
export function SqlMapPage() {
  const res = useApi<{ items: SqlMapEntry[] }>("/v1/meta/sql-map");
  return (
    <Card title="UI → SQL map" subtitle="Every endpoint lists the SQL objects it calls; tests assert each object exists and every route is mapped.">
      <Async res={res}>
        {(m) => (
          <Table testId="sqlmap-table" head={["Screen", "Endpoint", "Database role", "SQL objects called", "Verified V2 core", "Purpose"]}>
            {m.items.map((e) => (
              <tr key={e.id} data-testid={`map-${e.id}`}>
                <td>{e.screen}</td><td><code>{e.method} {e.path}</code></td><td>{e.role}</td>
                <td>{e.objects.map((o) => <code key={o} className="obj">{o}</code>)}</td>
                <td>{e.core.map((o) => <code key={o} className="obj core">{o}</code>)}</td><td>{e.what}</td>
              </tr>
            ))}
          </Table>
        )}
      </Async>
    </Card>
  );
}

/* ------------------------------------------------------------------ local helper (avoids importing api.qs twice with a different signature) */
function qsFrom(params: Record<string, string | number | boolean | null | undefined>): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "" && v !== false) p.set(k, String(v));
  const s = p.toString();
  return s ? `?${s}` : "";
}

export { ApiError };
