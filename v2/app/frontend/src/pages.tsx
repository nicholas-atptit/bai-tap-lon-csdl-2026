import { useEffect, useMemo, useState, type FormEvent } from "react";
import { ApiError, postForm, qs } from "./api";
import { Async, Card, ErrorBox, Kpi, Pager, SqlSource, Table, DASH, flag, int, num, pct, statusClass, text } from "./components";
import { useDataset } from "./context";
import { MarketChart } from "./MarketCharts";
import type {
  CalendarResponse, CompareResponse, Dataset, ForecastResponse, ImportBatch, ModelRun, Overview, Paged, PerformanceRow, QualityResponse, RejectsResponse,
  SeriesResponse, SqlMapEntry, StockRow, UploadResult,
} from "./types";
import { useApi } from "./useApi";

const COLORS = ["#1f6feb", "#d9480f", "#2f9e44"];

/* ------------------------------------------------------------------ Tổng quan */
export function OverviewPage() {
  const res = useApi<Overview>("/v1/overview");
  const { datasets } = useDataset();
  return (
    <>
      <Card title="Tổng quan cơ sở dữ liệu">
        <Async res={res}>
          {(o) => (
            <div className="kpis">
              <Kpi id="Datasets" label="Dataset" value={int(o.Datasets)} />
              <Kpi id="Stocks" label="Cổ phiếu" value={int(o.Stocks)} />
              <Kpi id="PriceRows" label="Dòng giá (DailyPrice)" value={int(o.PriceRows)} />
              <Kpi id="TradingDays" label="Phiên trong lịch" value={int(o.TradingDays)} />
              <Kpi id="ModelRuns" label="Lần chạy mô hình" value={int(o.ModelRuns)} />
              <Kpi id="Predictions" label="Dự báo đã lưu" value={int(o.Predictions)} />
              <Kpi id="ImportBatches" label="Đợt nhập" value={int(o.ImportBatches)} hint={`${int(o.FailedImportBatches)} thất bại · ${int(o.OpenImportBatches)} đang mở`} />
              <Kpi id="RejectedRows" label="Dòng bị từ chối" value={int(o.RejectedRows)} />
              <Kpi id="LastPriceDate" label="Ngày giá mới nhất" value={text(o.LastPriceDate)} />
            </div>
          )}
        </Async>
      </Card>
      <Card title="Dataset">
        <DatasetTable datasets={datasets} />
      </Card>
      <SqlSource ids={["overview", "datasets"]} />
    </>
  );
}

function DatasetTable({ datasets }: { datasets: Dataset[] }) {
  return (
    <Table testId="datasets-table" head={["Mã", "Loại dữ liệu", "Quyền", "Cơ sở giá", "Quan sát đến", "Dòng giá", "Cổ phiếu có giá", "Phiên", "Run", "Đợt nhập"]}>
      {datasets.map((d) => (
        <tr key={d.DatasetId} data-testid={`dataset-${d.DatasetId}`}>
          <td>{d.DatasetCode}</td>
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

/* ------------------------------------------------------------------ Quản lý dữ liệu (dataset + nhập CSV) */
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
      <Card title="Dataset trong cơ sở dữ liệu"><DatasetTable datasets={datasets} /></Card>
      <Card title="Nhập giá từ CSV">
        <p className="muted">
          Tệp được đưa vào bảng staging (chuỗi) rồi gọi <code>dbo.usp_ImportDailyPrices</code>. Mọi quy tắc (9 lý do từ chối, ABORT/SKIP, SHA-256 trùng) nằm trong SQL — ứng dụng chỉ kiểm tra cấu trúc tệp.
          Cột bắt buộc: <code>Ticker,TradeDate,Open,High,Low,Close,Volume</code>.
        </p>
        <form onSubmit={submit} className="form-row" aria-label="Nhập CSV">
          <label>Dataset
            <select value={target} onChange={(e) => setTarget(Number(e.target.value))}>
              {datasets.map((d) => <option key={d.DatasetId} value={d.DatasetId}>{d.DatasetCode}</option>)}
            </select>
          </label>
          <fieldset>
            <legend>Khi có dòng bị từ chối</legend>
            <label><input type="radio" name="mode" checked={mode === "ABORT"} onChange={() => setMode("ABORT")} /> ABORT (hủy cả tệp)</label>
            <label><input type="radio" name="mode" checked={mode === "SKIP"} onChange={() => setMode("SKIP")} /> SKIP (nạp dòng hợp lệ)</label>
          </fieldset>
          <label>Tệp CSV
            <input type="file" accept=".csv,text/csv" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          </label>
          <button type="submit" disabled={!file || busy}>{busy ? "Đang nhập…" : "Nhập"}</button>
        </form>
        {result && (
          <div className="ok-box" role="status" data-testid="import-result">
            Đợt #{result.batch.batch_id}: <strong>{result.batch.status}</strong> — nhận {int(result.batch.rows_received)}, nhận thành công{" "}
            <span data-testid="import-accepted">{int(result.batch.rows_accepted)}</span>, đã có {int(result.batch.rows_already_present)}, từ chối {int(result.batch.rows_rejected)}.
            <br /><small>SHA-256 (máy chủ tính): <code>{result.batch.sha256}</code></small>
          </div>
        )}
        {error && (
          <div data-testid="import-error">
            <ErrorBox error={error} />
            {failedBatch && <p>Sổ cái đã ghi đợt #{failedBatch.batch_id} ({failedBatch.status}) — xem “Lịch sử nhập”.</p>}
          </div>
        )}
      </Card>
      <SqlSource ids={["datasets", "import-upload"]} />
    </>
  );
}

/* ------------------------------------------------------------------ Danh mục cổ phiếu */
export function StocksPage() {
  const { dataset } = useDataset();
  const [q, setQ] = useState("");
  const [sort, setSort] = useState("ticker");
  const [desc, setDesc] = useState(false);
  const [asof, setAsof] = useState(dataset.ObservedThrough);
  const [offset, setOffset] = useState(0);
  useEffect(() => { setAsof(dataset.ObservedThrough); setOffset(0); }, [dataset.DatasetId, dataset.ObservedThrough]);
  const res = useApi<Paged<StockRow>>(`/v1/datasets/${dataset.DatasetId}/stocks${qs({ q, sort, desc, asof, offset, limit: 10 })}`);
  return (
    <>
      <Card title={`Danh mục cổ phiếu — ${dataset.DatasetCode}`} actions={null}>
        <div className="form-row">
          <label>Tìm mã / tên<input type="search" value={q} onChange={(e) => { setQ(e.target.value); setOffset(0); }} /></label>
          <label>Sắp xếp
            <select value={sort} onChange={(e) => setSort(e.target.value)}>
              <option value="ticker">Mã</option><option value="rows">Số dòng giá</option><option value="first">Ngày đầu</option><option value="last">Ngày cuối</option>
            </select>
          </label>
          <label><input type="checkbox" checked={desc} onChange={(e) => setDesc(e.target.checked)} /> Giảm dần</label>
          <label>Thành viên universe tại ngày<input type="date" value={asof} onChange={(e) => setAsof(e.target.value)} /></label>
        </div>
        <Async res={res}>
          {(p) => (
            <>
              <Table testId="stocks-table" head={["Mã", "Tên", "Ngành", "Số dòng giá", "Ngày đầu", "Ngày cuối", "Trong universe"]}>
                {p.items.map((s) => (
                  <tr key={s.StockId} data-testid={`stock-${s.Ticker}`}>
                    <td>{s.Ticker}</td><td>{text(s.CompanyName)}</td><td>{text(s.IndustryName)}</td>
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

/* ------------------------------------------------------------------ Lịch giao dịch */
export function CalendarPage() {
  const { dataset } = useDataset();
  const [gaps, setGaps] = useState(false);
  const res = useApi<CalendarResponse>(`/v1/datasets/${dataset.DatasetId}/calendar${qs({ only_gaps: gaps })}`);
  const wd = ["", "T2", "T3", "T4", "T5", "T6", "T7", "CN"];
  return (
    <>
      <Card title={`Lịch giao dịch — ${dataset.DatasetCode}`}>
        <label><input type="checkbox" checked={gaps} onChange={(e) => setGaps(e.target.checked)} /> Chỉ phiên có mã thiếu giá trong universe</label>
        <Async res={res}>
          {(c) => (
            <>
              <p className="muted" data-testid="calendar-summary">
                {c.items.length} phiên hiển thị · quan sát đến {c.observed_through} · {c.has_universe ? "universe theo chỉ số (point-in-time)" : "dataset không khai báo universe: không có “kỳ vọng”, nên không có khoảng trống"}
              </p>
              <Table testId="calendar-table" head={["Ngày", "Thứ", "Mã có giá", "Mã kỳ vọng", "Thiếu", "Trạng thái"]}>
                {c.items.map((r) => (
                  <tr key={r.TradeDate} data-testid={`day-${r.TradeDate}`}>
                    <td>{r.TradeDate}</td><td>{wd[r.IsoWeekday]}</td>
                    <td className="r" data-col="StocksWithPrice">{int(r.StocksWithPrice)}</td>
                    <td className="r">{int(r.ExpectedMembers)}</td>
                    <td className="r" data-col="MissingInUniverse">{int(r.MissingInUniverse)}</td>
                    <td>{r.BeyondObserved ? <span className="pill pill-beyond">Chưa quan sát</span> : r.MissingInUniverse ? <span className="pill pill-gap">Có khoảng trống</span> : <span className="pill pill-ok">Đủ</span>}</td>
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

/* ------------------------------------------------------------------ chọn mã (dùng cho Thị trường và So sánh) */
function usePricedTickers(ds: Dataset) {
  const res = useApi<Paged<StockRow>>(`/v1/datasets/${ds.DatasetId}/stocks${qs({ limit: 500, sort: "ticker" })}`);
  const tickers = useMemo(() => (res.status === "success" ? res.data.items.filter((s) => s.PriceRows > 0).map((s) => s.Ticker) : []), [res]);
  return { res, tickers };
}

/* ------------------------------------------------------------------ Thị trường */
export function MarketPage() {
  const { dataset } = useDataset();
  const { res: list, tickers } = usePricedTickers(dataset);
  const [pick, setPick] = useState<string>("");
  const ticker = tickers.includes(pick) ? pick : tickers[0] ?? "";
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const res = useApi<SeriesResponse>(ticker ? `/v1/datasets/${dataset.DatasetId}/stocks/${ticker}/series${qs({ from, to })}` : null);
  return (
    <>
      <Card title={`Giá và khối lượng — ${dataset.DatasetCode}`}>
        <div className="form-row">
          <label>Mã
            <select value={ticker} onChange={(e) => setPick(e.target.value)} aria-label="Mã cổ phiếu">
              {tickers.map((t) => <option key={t}>{t}</option>)}
            </select>
          </label>
          <label>Từ<input type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></label>
          <label>Đến<input type="date" value={to} onChange={(e) => setTo(e.target.value)} /></label>
        </div>
        {list.status === "error" && <ErrorBox error={list.error} />}
        {ticker === "" && list.status === "success" && <p className="muted">Dataset này chưa có dòng giá nào.</p>}
        <Async res={res}>
          {(s) => {
            const dates = s.items.map((r) => r.TradeDate);
            const m = s.summary;
            return (
              <>
                <h3 data-testid="series-title">{s.ticker} · {text(s.company)} · {text(s.industry)}</h3>
                <div className="kpis">
                  <Kpi id="Observations" label="Phiên có giá" value={int(m.Observations)} hint={`${int(m.MissingSessions)} phiên thiếu`} />
                  <Kpi id="LastClose" label="Đóng cửa cuối" value={num(m.LastClose, 4)} />
                  <Kpi id="PeriodReturnPct" label="Lợi suất kỳ (nguồn-close)" value={pct(m.PeriodReturnPct)} />
                  <Kpi id="AnnualizedVolatilityPct" label="Biến động năm hóa" value={pct(m.AnnualizedVolatilityPct)} hint={`${int(m.ValidReturnCount)} lợi suất ngày`} />
                  <Kpi id="HighestClose" label="Đóng cửa cao nhất" value={num(m.HighestClose, 4)} />
                  <Kpi id="LowestClose" label="Đóng cửa thấp nhất" value={num(m.LowestClose, 4)} />
                  <Kpi id="TotalVolume" label="Tổng khối lượng" value={int(m.TotalVolume)} />
                  <Kpi id="LatestMa20" label="MA20 cuối" value={num(m.LatestMa20, 4)} />
                </div>
                <MarketChart title="Giá đóng cửa" dates={dates} digits={4} series={[
                  { name: "Đóng cửa", color: COLORS[0], values: s.items.map((r) => r.ClosePrice) },
                  { name: "MA20", color: COLORS[1], values: s.items.map((r) => r.Ma20) },
                  { name: "MA50", color: COLORS[2], values: s.items.map((r) => r.Ma50) },
                ]} />
                <MarketChart title="Khối lượng" dates={dates} bars digits={0} series={[{ name: "Khối lượng", color: "#6c757d", values: s.items.map((r) => r.Volume) }]} />
                <details>
                  <summary>Phương pháp</summary>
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

/* ------------------------------------------------------------------ So sánh */
export function ComparePage() {
  const { dataset } = useDataset();
  const { tickers } = usePricedTickers(dataset);
  const [chosen, setChosen] = useState<string[]>([]);
  const effective = chosen.filter((t) => tickers.includes(t));
  const ready = effective.length >= 2 && effective.length <= 3;
  const res = useApi<CompareResponse>(ready ? `/v1/datasets/${dataset.DatasetId}/compare${qs({ tickers: effective.join(",") })}` : null);
  const toggle = (t: string) => setChosen((c) => (c.includes(t) ? c.filter((x) => x !== t) : c.length >= 3 ? c : [...c, t]));
  return (
    <>
      <Card title={`So sánh 2–3 mã — ${dataset.DatasetCode}`}>
        <fieldset className="chips">
          <legend>Chọn 2 hoặc 3 mã</legend>
          {tickers.map((t) => (
            <label key={t}><input type="checkbox" checked={effective.includes(t)} onChange={() => toggle(t)} disabled={!effective.includes(t) && effective.length >= 3} /> {t}</label>
          ))}
        </fieldset>
        {!ready && <p className="muted">Chọn ít nhất 2 mã để so sánh trên các ngày chung chính xác.</p>}
        <Async res={res}>
          {(c) => {
            const dates = [...new Set(c.items.map((r) => r.TradeDate))].sort();
            const names = c.summary.map((s) => s.Ticker);
            return (
              <>
                <MarketChart title="Chỉ số quy về 100" dates={dates} digits={2} series={names.map((n, i) => ({
                  name: n, color: COLORS[i], values: dates.map((d) => c.items.find((r) => r.Ticker === n && r.TradeDate === d)?.Index100 ?? null),
                }))} />
                <Table testId="compare-table" head={["Mã", "Ngày chung", "Từ", "Đến", "Đóng cửa đầu", "Đóng cửa cuối", "Lợi suất kỳ", "Chỉ số cao nhất", "Chỉ số thấp nhất"]}>
                  {c.summary.map((s) => (
                    <tr key={s.Ticker} data-testid={`compare-${s.Ticker}`}>
                      <td>{s.Ticker}</td><td className="r" data-col="CommonDates">{int(s.CommonDates)}</td><td>{s.FirstDate}</td><td>{s.LastDate}</td>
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

/* ------------------------------------------------------------------ Dự báo */
export function ForecastsPage() {
  const { dataset } = useDataset();
  const runs = useApi<{ items: ModelRun[] }>(`/v1/models/runs${qs({ dataset_id: dataset.DatasetId })}`);
  const [runPick, setRunPick] = useState<number | null>(null);
  const runId = runs.status === "success" ? (runs.data.items.find((r) => r.RunId === runPick)?.RunId ?? runs.data.items[0]?.RunId ?? null) : null;
  const [asof, setAsof] = useState(dataset.ObservedThrough);
  const [status, setStatus] = useState("");
  const [ticker, setTicker] = useState("");
  const [offset, setOffset] = useState(0);
  useEffect(() => { setAsof(dataset.ObservedThrough); setOffset(0); }, [dataset.DatasetId, dataset.ObservedThrough]);
  const res = useApi<ForecastResponse>(runId ? `/v1/models/runs/${runId}/forecasts${qs({ asof, status, ticker, offset, limit: 15 })}` : null);
  return (
    <>
      <Card title={`Dự báo đã lưu — ${dataset.DatasetCode}`}>
        <Async res={runs}>
          {(r) => r.items.length === 0 ? <p className="muted">Dataset này chưa có lần chạy mô hình.</p> : (
            <div className="form-row">
              <label>Lần chạy
                <select value={runId ?? ""} onChange={(e) => { setRunPick(Number(e.target.value)); setOffset(0); }}>
                  {r.items.map((x) => <option key={x.RunId} value={x.RunId}>{x.RunCode} (H={x.HorizonSessions})</option>)}
                </select>
              </label>
              <label>Đánh giá tại ngày (AsOf)<input type="date" value={asof} onChange={(e) => { setAsof(e.target.value); setOffset(0); }} /></label>
              <label>Trạng thái
                <select value={status} onChange={(e) => { setStatus(e.target.value); setOffset(0); }}>
                  <option value="">Tất cả</option>
                  {["ELIGIBLE", "IMMATURE", "BEYOND_OBSERVED", "MISSING_ORIGIN_PRICE", "MISSING_TARGET_PRICE"].map((s) => <option key={s}>{s}</option>)}
                </select>
              </label>
              <label>Mã<input value={ticker} onChange={(e) => { setTicker(e.target.value.toUpperCase()); setOffset(0); }} maxLength={20} /></label>
            </div>
          )}
        </Async>
        <Async res={res}>
          {(f) => (
            <>
              <p data-testid="forecast-status-counts" className="chips">
                {f.by_status.map((b) => <span key={b.EvalStatus} className={statusClass(b.EvalStatus)} data-status={b.EvalStatus}>{b.EvalStatus}: <b>{int(b.n)}</b></span>)}
              </p>
              <Table testId="forecast-table" head={["Mã", "Ngày phát", "Ngày đích", "P(tăng)", "Ngưỡng", "Trạng thái", "Dự báo", "Thực tế", "Lợi suất thực", "Brier"]}>
                {f.items.map((r) => (
                  <tr key={`${r.Ticker}-${r.OriginDate}`}>
                    <td>{r.Ticker}</td><td>{r.OriginDate}</td><td>{r.TargetDate}</td><td className="r">{num(r.ProbabilityPositive, 4)}</td><td className="r">{num(r.Threshold, 2)}</td>
                    <td><span className={statusClass(r.EvalStatus)}>{r.EvalStatus}</span></td>
                    <td>{r.PredictedLabel === null ? DASH : r.PredictedLabel ? "Tăng" : "Không tăng"}</td>
                    <td>{r.ActualLabel === null ? DASH : r.ActualLabel ? "Tăng" : "Không tăng"}</td>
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

/* ------------------------------------------------------------------ Hiệu năng mô hình */
export function PerformancePage() {
  const { dataset } = useDataset();
  const [asof, setAsof] = useState(dataset.ObservedThrough);
  const [only, setOnly] = useState(true);
  useEffect(() => setAsof(dataset.ObservedThrough), [dataset.DatasetId, dataset.ObservedThrough]);
  const res = useApi<{ asof: string; items: PerformanceRow[] }>(`/v1/models/performance${qs({ asof, dataset_id: only ? dataset.DatasetId : undefined })}`);
  return (
    <>
      <Card title="Hiệu năng mô hình (một định nghĩa đánh giá duy nhất)">
        <div className="form-row">
          <label>Đánh giá tại ngày (AsOf)<input type="date" value={asof} onChange={(e) => setAsof(e.target.value)} /></label>
          <label><input type="checkbox" checked={only} onChange={(e) => setOnly(e.target.checked)} /> Chỉ dataset đang chọn</label>
        </div>
        <Async res={res}>
          {(p) => (
            <Table testId="performance-table" head={["Run", "Mô hình", "Dataset", "H", "Lưu", "Đánh giá", "Loại", "Chưa chín", "Vượt quan sát", "Phủ", "Accuracy", "Brier", "Log loss"]}>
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
        <p className="muted">“Lưu = Đánh giá + Loại”: mọi dự báo đều được tính vào một trong hai phía; chỉ số là “—” (NULL) khi chưa có dòng đánh giá được, không phải 0. Dữ liệu mô phỏng — không phải kết quả thực nghiệm.</p>
      </Card>
      <SqlSource ids={["performance"]} />
    </>
  );
}

/* ------------------------------------------------------------------ Kiểm tra chất lượng */
export function QualityPage() {
  const { dataset } = useDataset();
  const res = useApi<QualityResponse>(`/v1/datasets/${dataset.DatasetId}/quality`);
  return (
    <>
      <Card title={`Kiểm tra chất lượng — ${dataset.DatasetCode}`}>
        <Async res={res}>
          {(q) => (
            <>
              <h3>Năm lớp ô (mã × phiên)</h3>
              <Table testId="cell-classes" head={["Lớp", "Số ô"]}>
                {q.cell_classes.map((c) => <tr key={c.CellClass} data-testid={`cell-${c.CellClass}`}><td>{c.CellClass}</td><td className="r" data-col="n">{int(c.n)}</td></tr>)}
              </Table>
              {q.cell_classes.length === 0 && <p className="muted">Dataset chưa có dòng giá: không có ô nào để phân loại.</p>}
              <h3>Độ phủ theo mã</h3>
              <Table testId="coverage-table" head={["Mã", "Cơ sở kỳ vọng", "Phiên kỳ vọng", "Có giá", "Thiếu", "Ngoài cửa sổ", "Độ phủ"]}>
                {q.coverage.map((c) => (
                  <tr key={c.Ticker} data-testid={`coverage-${c.Ticker}`}>
                    <td>{c.Ticker}</td><td>{text(c.ExpectationBasis)}</td><td className="r">{int(c.ExpectedSessions)}</td><td className="r">{int(c.ObservedExpected)}</td>
                    <td className="r" data-col="MissingSessions">{int(c.MissingSessions)}</td><td className="r">{int(c.ObservedOutsideWindow)}</td><td className="r">{pct(c.CoverageRatio === null ? null : c.CoverageRatio * 100, 1)}</td>
                  </tr>
                ))}
              </Table>
              <h3>Khoảng trống thật sự (MISSING_IN_UNIVERSE)</h3>
              {q.missing_cells.length === 0 ? <p className="muted">Không có.</p> : (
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

/* ------------------------------------------------------------------ Lịch sử nhập */
export function ImportsPage() {
  const { dataset } = useDataset();
  const [all, setAll] = useState(true);
  const [batch, setBatch] = useState<number | null>(null);
  const res = useApi<{ items: ImportBatch[] }>(`/v1/imports${qs({ dataset_id: all ? undefined : dataset.DatasetId })}`);
  const rej = useApi<RejectsResponse>(batch ? `/v1/imports/${batch}/rejects` : null);
  return (
    <>
      <Card title="Sổ cái các đợt nhập">
        <label><input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} /> Tất cả dataset</label>
        <Async res={res}>
          {(r) => (
            <Table testId="imports-table" head={["#", "Dataset", "Nguồn", "Trạng thái", "Nhận", "Thành công", "Đã có", "Từ chối", "Trong DailyPrice", "Khớp sổ cái", "SHA-256", ""]}>
              {r.items.map((b) => (
                <tr key={b.BatchId} data-testid={`batch-${b.BatchId}`}>
                  <td>{b.BatchId}</td><td>{b.DatasetCode}</td><td title={b.SourceLabel}>{b.SourceKind}</td><td><span className={statusClass(b.Status)}>{b.Status}</span></td>
                  <td className="r">{int(b.RowsReceived)}</td><td className="r" data-col="RowsAccepted">{int(b.RowsAccepted)}</td><td className="r">{int(b.RowsAlreadyPresent)}</td>
                  <td className="r" data-col="RowsRejected">{int(b.RowsRejected)}</td><td className="r" data-col="RowsInDailyPrice">{int(b.RowsInDailyPrice)}</td><td>{flag(b.LedgerMatchesData)}</td>
                  <td><code title={b.SourceSha256}>{b.SourceSha256.slice(0, 10)}…</code></td>
                  <td><button type="button" onClick={() => setBatch(b.BatchId)} disabled={b.RowsRejected === 0 && b.Status !== "FAILED"}>Chi tiết từ chối</button></td>
                </tr>
              ))}
            </Table>
          )}
        </Async>
      </Card>
      {batch !== null && (
        <Card title={`Dòng bị từ chối của đợt #${batch}`}>
          <Async res={rej}>
            {(r) => (
              <>
                <p className="chips">{r.by_reason.map((x) => <span key={x.ReasonCode} className="pill">{x.ReasonCode}: <b>{int(x.RejectedRows)}</b></span>)}</p>
                {r.batch.FailureReason && <p className="muted">Lý do thất bại: {r.batch.FailureReason}</p>}
                <Table testId="rejects-table" head={["Dòng", "Lý do", "Chi tiết", "Bản ghi gốc"]}>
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

/* ------------------------------------------------------------------ Bản đồ UI → SQL */
export function SqlMapPage() {
  const res = useApi<{ items: SqlMapEntry[] }>("/v1/meta/sql-map");
  return (
    <Card title="Bản đồ chức năng giao diện → đối tượng SQL">
      <p className="muted">Mỗi màn hình gọi một endpoint; endpoint chỉ gọi các view/hàm/thủ tục bên dưới (kiểm tra tồn tại bằng test). Dùng để trả lời “con số này đến từ đâu?”.</p>
      <Async res={res}>
        {(m) => (
          <Table testId="sqlmap-table" head={["Màn hình", "Endpoint", "Vai trò DB", "Đối tượng SQL gọi trực tiếp", "Nền tảng lõi V2", "Ý nghĩa"]}>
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
