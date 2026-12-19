import { useState, type FormEvent } from "react";
import { postJson, qs } from "../api";
import { CandleChart } from "../CandleChart";
import { Async, DASH, DataTable, Empty, ExportButtons, ErrorBox, Pager, Panel, Sql, Tabs, Technical, day, int, num, pct, signed, sortRows, text, tone, useAction, vn, type Sort } from "../components";
import { useReference } from "../context";
import { LineChart } from "../LineChart";
import { useApi } from "../useApi";
import { day as toDay } from "../components";

const TABS = [
  { id: "instruments", label: "Danh mục chứng khoán" },
  { id: "instrument", label: "Chi tiết mã" },
  { id: "compare", label: "So sánh" },
  { id: "statistics", label: "Thống kê theo kỳ" },
  { id: "calendar", label: "Lịch giao dịch" },
];

function DatasetSelect({ value, onChange }: { value: number; onChange: (v: number) => void }) {
  const { datasets } = useReference();
  return (
    <label className="field">Tập dữ liệu
      <select aria-label="Tập dữ liệu" value={value} onChange={(e) => onChange(Number(e.target.value))}>
        {datasets.map((d) => <option key={d.DatasetId} value={d.DatasetId}>{d.DatasetCode} ({d.SourceCode})</option>)}
      </select>
    </label>
  );
}

function Provenance({ datasetId }: { datasetId: number }) {
  const d = useReference().datasets.find((x) => x.DatasetId === datasetId);
  if (!d) return null;
  return (
    <p className="note" data-testid="provenance">
      Nguồn: {d.SourceName}. Giá tính theo {d.PriceUnit} (cơ sở giá: {vn(d.AdjustmentBasis)}), đơn vị tiền VND. Phiên mới nhất đã lưu: {day(d.LastDate)}.
    </p>
  );
}

/* ------------------------------------------------------------ catalogue */
interface InstrumentRow {
  Ticker: string; ExchangeCode: string; CompanyNameVi: string | null; Sector: string | null; Industry: string | null;
  TradeDate: string | null; ClosePrice: number | null; PriceChange: number | null; ReturnPct: number | null; Volume: number | null;
}

function Instruments() {
  const { exchanges, sectors, indexes } = useReference();
  const [filters, setFilters] = useState({ dataset_id: 1, search: "", exchange: "", sector: "", index: "" });
  const [sort, setSort] = useState<Sort>({ key: "ticker", desc: false });
  const [page, setPage] = useState(1);
  const query = { ...filters, sort: sort.key, desc: sort.desc };
  const data = useApi<{ rows: InstrumentRow[]; total: number; page_size: number }>(`/api/market/instruments${qs({ ...query, page })}`);
  const change = (patch: Partial<typeof filters>) => { setFilters((f) => ({ ...f, ...patch })); setPage(1); };
  return (
    <>
    <Panel title="Danh mục chứng khoán" actions={<ExportButtons url={(f) => `/api/market/instruments/export${qs({ ...query, format: f })}`} testId="export-instruments" />}>
      <div className="toolbar">
        <DatasetSelect value={filters.dataset_id} onChange={(v) => change({ dataset_id: v })} />
        <label className="field grow">Tìm mã hoặc tên doanh nghiệp
          <input type="search" value={filters.search} maxLength={60} onChange={(e) => change({ search: e.target.value })} />
        </label>
        <label className="field">Sàn
          <select value={filters.exchange} onChange={(e) => change({ exchange: e.target.value })}>
            <option value="">Tất cả</option>
            {exchanges.map((x) => <option key={x.ExchangeCode} value={x.ExchangeCode}>{x.ExchangeCode}</option>)}
          </select>
        </label>
        <label className="field">Ngành
          <select value={filters.sector} onChange={(e) => change({ sector: e.target.value })}>
            <option value="">Tất cả</option>
            {sectors.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </label>
        <label className="field">Thuộc chỉ số
          <select value={filters.index} onChange={(e) => change({ index: e.target.value })}>
            <option value="">Tất cả</option>
            {indexes.filter((i) => i.IndexCode === "VN30" || i.IndexCode === "HNX30").map((i) => <option key={i.IndexCode} value={i.IndexCode}>{i.IndexCode}</option>)}
          </select>
        </label>
      </div>
      <Async res={data}>{(d) => (
        <>
          <DataTable testId="instruments" rows={d.rows} rowKey={(r) => r.Ticker} sort={sort} onSort={(s) => { setSort(s); setPage(1); }}
            empty="Không có mã nào khớp bộ lọc." columns={[
              { key: "ticker", label: "Mã", render: (r) => <a href={`#/market/instrument/${r.Ticker}`}>{r.Ticker}</a> },
              { key: "exchange", label: "Sàn", render: (r) => r.ExchangeCode },
              { key: "name", label: "Doanh nghiệp", sortable: false, render: (r) => text(r.CompanyNameVi) },
              { key: "sector", label: "Ngành", render: (r) => text(r.Sector) },
              { key: "date", label: "Phiên", render: (r) => day(r.TradeDate) },
              { key: "close", label: "Đóng cửa", numeric: true, render: (r) => num(r.ClosePrice) },
              { key: "change", label: "Thay đổi %", numeric: true, render: (r) => <span className={tone(r.ReturnPct)}>{pct(r.ReturnPct)}</span> },
              { key: "volume", label: "Khối lượng", numeric: true, render: (r) => int(r.Volume) },
            ]} />
          <Pager total={d.total} page={page} pageSize={d.page_size} onPage={setPage} />
        </>
      )}</Async>
      <Provenance datasetId={filters.dataset_id} />
    </Panel>
    <AddInstrument onAdded={data.refresh} />
    </>
  );
}

function AddInstrument({ onAdded }: { onAdded: () => void }) {
  const { reload } = useReference();
  const [ticker, setTicker] = useState("");
  const add = useAction(async (value: string) => {
    const added = await postJson<{ ticker: string; exchange: string; name: string | null }>("/api/market/instruments", { ticker: value });
    setTicker(""); reload(); onAdded();
    return added;
  });
  return (
    <Panel title="Thêm mã chứng khoán" note="Thông tin doanh nghiệp lấy từ VNDIRECT và lưu vào dbo.Instrument; lịch sử giá được tải ở lần đồng bộ kế tiếp.">
      <form className="toolbar" onSubmit={(e) => { e.preventDefault(); if (ticker.trim()) void add.run(ticker.trim()); }}>
        <label className="field">Mã mới (HOSE hoặc HNX)
          <input value={ticker} maxLength={10} onChange={(e) => setTicker(e.target.value.toUpperCase())} />
        </label>
        <button type="submit" className="btn" disabled={add.busy || !ticker.trim()}>{add.busy ? "Đang thêm…" : "Thêm mã"}</button>
      </form>
      {add.error && <ErrorBox error={add.error} />}
      {add.result && <p role="status" data-testid="added">Đã thêm {add.result.ticker} ({add.result.exchange}). <a href="#/data/sync">Đồng bộ</a> để tải lịch sử giá.</p>}
    </Panel>
  );
}

/* ------------------------------------------------------------ one instrument */
interface Bar { TradeDate: string; OpenPrice: number; HighPrice: number; LowPrice: number; ClosePrice: number; Volume: number; PreviousClose: number | null; PriceChange: number | null; ReturnPct: number | null; MovingAverage20: number | null }
interface Detail {
  profile: { Ticker: string; ExchangeCode: string; CompanyNameEn: string | null; CompanyNameVi: string; Isin: string | null; ListedDate: string | null; Sector: string | null; Industry: string | null; IsTracked: boolean };
  periods: { PeriodName: string; Sessions: number; FirstDate: string; LastDate: string; PeriodReturnPct: number | null; PeriodHigh: number; PeriodLow: number; AverageVolume: number; DailyVolatilityPct: number | null }[];
  memberships: { IndexCode: string; AsOfDate: string; SourceCode: string }[];
  coverage: { Observations: number; FirstDate: string; LastDate: string; ExpectedSessions: number; MissingSessions: number } | null;
}

const RANGES = [["1 tháng", 1], ["3 tháng", 3], ["6 tháng", 6], ["1 năm", 12], ["Tất cả", 0]] as const;
function monthsBefore(date: string, months: number) {
  const d = new Date(date);
  d.setMonth(d.getMonth() - months);
  return d.toISOString().slice(0, 10);
}

function Instrument({ ticker }: { ticker: string }) {
  const { tickers, datasets } = useReference();
  const [datasetId, setDatasetId] = useState(1);
  const [input, setInput] = useState(ticker);
  const [range, setRange] = useState<{ start: string; end: string; months: number | null }>({ start: "", end: "", months: 6 });
  const [page, setPage] = useState(1);
  const last = datasets.find((d) => d.DatasetId === datasetId)?.LastDate;
  const start = range.months === null ? range.start : range.months && last ? monthsBefore(last, range.months) : "";
  const end = range.months === null ? range.end : "";
  const detail = useApi<Detail>(`/api/market/instrument/${ticker}${qs({ dataset_id: datasetId })}`);
  const history = useApi<{ rows: Bar[] }>(`/api/market/history${qs({ ticker, dataset_id: datasetId, start, end })}`);
  const tracking = useAction(async (tracked: boolean) => {
    await postJson(`/api/market/instrument/${ticker}/tracking`, { tracked });
    detail.refresh();
  });
  function open(e: FormEvent) {
    e.preventDefault();
    const value = input.trim().toUpperCase();
    if (value) window.location.hash = `#/market/instrument/${encodeURIComponent(value)}`;
  }
  return (
    <>
      <form className="toolbar" onSubmit={open}>
        <label className="field">Mã
          <input list="all-tickers" value={input} onChange={(e) => setInput(e.target.value)} aria-label="Mã" />
        </label>
        <datalist id="all-tickers">{tickers.map((t) => <option key={t.Ticker} value={t.Ticker}>{t.CompanyNameVi}</option>)}</datalist>
        <button type="submit" className="btn btn-primary">Mở</button>
        <DatasetSelect value={datasetId} onChange={(v) => { setDatasetId(v); setPage(1); }} />
      </form>
      <Async res={detail}>{(d) => (
        <>
          <Panel title={`${d.profile.Ticker} · ${d.profile.CompanyNameVi}`} testId="profile">
            <dl className="facts facts-wide">
              <dt>Tên tiếng Anh</dt><dd>{text(d.profile.CompanyNameEn)}</dd>
              <dt>Sàn</dt><dd>{d.profile.ExchangeCode}</dd>
              <dt>Ngành / phân ngành</dt><dd>{text(d.profile.Sector)} / {text(d.profile.Industry)}</dd>
              <dt>ISIN</dt><dd>{text(d.profile.Isin)}</dd>
              <dt>Ngày niêm yết</dt><dd>{day(d.profile.ListedDate)}</dd>
              <dt>Thành phần chỉ số</dt><dd>{d.memberships.length ? d.memberships.map((m) => `${m.IndexCode} (${day(m.AsOfDate)}, ${m.SourceCode})`).join("; ") : DASH}</dd>
              <dt>Đồng bộ</dt>
              <dd>
                {d.profile.IsTracked ? "Đang theo dõi" : "Ngừng theo dõi (vẫn giữ lịch sử)"}{" "}
                <button type="button" className="btn btn-sm" disabled={tracking.busy} onClick={() => void tracking.run(!d.profile.IsTracked)}>
                  {d.profile.IsTracked ? "Ngừng theo dõi" : "Theo dõi lại"}
                </button>
                {tracking.error && <ErrorBox error={tracking.error} />}
              </dd>
              <dt>Lịch sử đã lưu</dt><dd>{d.coverage ? `${int(d.coverage.Observations)} phiên, từ ${day(d.coverage.FirstDate)} đến ${day(d.coverage.LastDate)}; ${int(d.coverage.MissingSessions)} phiên của sàn chưa có dữ liệu` : "Tập dữ liệu này chưa có giá của mã."}</dd>
            </dl>
          </Panel>
          {d.periods.length > 0 && (
            <Panel title="Thống kê theo kỳ">
              <DataTable testId="periods" rows={d.periods} columns={[
                { key: "PeriodName", label: "Kỳ" },
                { key: "Sessions", label: "Số phiên", numeric: true },
                { key: "PeriodReturnPct", label: "Tỷ suất", numeric: true, render: (p) => <span className={tone(p.PeriodReturnPct)}>{pct(p.PeriodReturnPct)}</span> },
                { key: "PeriodHigh", label: "Cao nhất", numeric: true, render: (p) => num(p.PeriodHigh) },
                { key: "PeriodLow", label: "Thấp nhất", numeric: true, render: (p) => num(p.PeriodLow) },
                { key: "AverageVolume", label: "KL trung bình", numeric: true, render: (p) => int(p.AverageVolume) },
                { key: "DailyVolatilityPct", label: "Độ biến động ngày", numeric: true, render: (p) => (p.DailyVolatilityPct === null ? DASH : `${num(p.DailyVolatilityPct)}%`) },
              ]} />
            </Panel>
          )}
        </>
      )}</Async>
      <Panel title="Giá và khối lượng" actions={
        <>
          <span className="segmented">
            {RANGES.map(([label, months]) => (
              <button key={label} type="button" aria-pressed={range.months === months} onClick={() => { setRange({ start: "", end: "", months }); setPage(1); }}>{label}</button>
            ))}
          </span>
          <label className="field-inline">Từ ngày <input type="date" value={start} onChange={(e) => { setRange({ start: e.target.value, end, months: null }); setPage(1); }} /></label>
          <label className="field-inline">Đến ngày <input type="date" value={end} onChange={(e) => { setRange({ start, end: e.target.value, months: null }); setPage(1); }} /></label>
        </>
      }>
        <Async res={history}>{(h) => <CandleChart label={`Giá theo ngày của ${ticker}`} rows={h.rows.map((r) => ({ ...r, ChangePct: r.ReturnPct }))} />}</Async>
        <Provenance datasetId={datasetId} />
      </Panel>
      <Panel title="Lịch sử giá theo ngày (OHLCV)" actions={<ExportButtons url={(f) => `/api/market/history/export${qs({ ticker, dataset_id: datasetId, start, end, format: f })}`} testId="export-history" />}>
        <Async res={history}>{(h) => {
          const rows = [...h.rows].reverse();
          return (
            <>
              <DataTable testId="history" rows={rows.slice((page - 1) * 20, page * 20)} empty="Không có dữ liệu trong khoảng này." columns={[
                { key: "TradeDate", label: "Ngày", render: (r) => day(r.TradeDate) },
                { key: "OpenPrice", label: "Mở cửa", numeric: true, render: (r) => num(r.OpenPrice) },
                { key: "HighPrice", label: "Cao nhất", numeric: true, render: (r) => num(r.HighPrice) },
                { key: "LowPrice", label: "Thấp nhất", numeric: true, render: (r) => num(r.LowPrice) },
                { key: "ClosePrice", label: "Đóng cửa", numeric: true, render: (r) => num(r.ClosePrice) },
                { key: "PriceChange", label: "Thay đổi", numeric: true, render: (r) => <span className={tone(r.PriceChange)}>{signed(r.PriceChange)}</span> },
                { key: "ReturnPct", label: "Thay đổi %", numeric: true, render: (r) => <span className={tone(r.ReturnPct)}>{pct(r.ReturnPct)}</span> },
                { key: "MovingAverage20", label: "Trung bình 20 phiên", numeric: true, render: (r) => num(r.MovingAverage20) },
                { key: "Volume", label: "Khối lượng", numeric: true, render: (r) => int(r.Volume) },
              ]} />
              <Pager total={rows.length} page={page} pageSize={20} onPage={setPage} />
            </>
          );
        }}</Async>
      </Panel>
      <Technical>
        <p>Hồ sơ và thống kê lấy từ thủ tục <code>dbo.usp_GetInstrumentSummary</code>; biểu đồ và bảng lấy từ
          hàm trả bảng <code>dbo.fn_PriceHistory</code>:</p>
        <Sql code={"SELECT h.* FROM dbo.Instrument i\nCROSS APPLY dbo.fn_PriceHistory(@DatasetId, i.InstrumentId, @FromDate, @ToDate) h\nWHERE i.Ticker = @Ticker\nORDER BY h.TradeDate;"} />
      </Technical>
    </>
  );
}

/* ------------------------------------------------------------ comparison */
function Compare() {
  const { datasets } = useReference();
  const [datasetId, setDatasetId] = useState(1);
  const last = datasets.find((d) => d.DatasetId === 1)?.LastDate ?? "";
  const [form, setForm] = useState({ tickers: "FPT,VCB,HPG", start: last ? monthsBefore(last, 12) : "", end: "" });
  const [request, setRequest] = useState(form);
  const tickers = request.tickers.toUpperCase().replace(/\s+/g, "");
  const data = useApi<{ summary: Record<string, never>[] & { Ticker: string }[]; series: { Ticker: string; TradeDate: string; IndexedTo100: number }[] }>(
    `/api/market/compare${qs({ tickers, dataset_id: datasetId, start: request.start, end: request.end })}`);
  return (
    <Panel title="So sánh từ hai đến năm mã" note="Chỉ dùng những phiên mà mọi mã được chọn đều giao dịch, không nội suy giá trị nào.">
      <form className="toolbar" onSubmit={(e) => { e.preventDefault(); setRequest(form); }}>
        <DatasetSelect value={datasetId} onChange={setDatasetId} />
        <label className="field grow">Các mã (cách nhau bằng dấu phẩy)
          <input value={form.tickers} onChange={(e) => setForm({ ...form, tickers: e.target.value })} aria-label="Các mã" />
        </label>
        <label className="field">Từ ngày <input type="date" value={form.start} onChange={(e) => setForm({ ...form, start: e.target.value })} /></label>
        <label className="field">Đến ngày <input type="date" value={form.end} onChange={(e) => setForm({ ...form, end: e.target.value })} /></label>
        <button type="submit" className="btn btn-primary">So sánh</button>
      </form>
      <Async res={data}>{(d) => {
        const names = [...new Set(d.series.map((s) => s.Ticker))];
        const summary = d.summary as unknown as { Ticker: string; CommonSessions: number; FirstDate: string; LastDate: string; FirstClose: number; LastClose: number; PeriodReturnPct: number; DailyVolatilityPct: number; AverageVolume: number }[];
        return (
          <>
            <LineChart label="Giá đóng cửa quy về 100" series={names.map((n) => ({ name: n, points: d.series.filter((s) => s.Ticker === n).map((s) => ({ x: s.TradeDate, y: s.IndexedTo100 })) }))} />
            <p className="note">Mỗi đường bắt đầu từ 100 tại phiên chung đầu tiên.</p>
            <DataTable testId="comparison" rows={summary} columns={[
              { key: "Ticker", label: "Mã" },
              { key: "CommonSessions", label: "Phiên chung", numeric: true },
              { key: "FirstClose", label: "Giá đầu kỳ", numeric: true, render: (r) => num(r.FirstClose) },
              { key: "LastClose", label: "Giá cuối kỳ", numeric: true, render: (r) => num(r.LastClose) },
              { key: "PeriodReturnPct", label: "Tỷ suất", numeric: true, render: (r) => <span className={tone(r.PeriodReturnPct)}>{pct(r.PeriodReturnPct)}</span> },
              { key: "DailyVolatilityPct", label: "Độ biến động ngày", numeric: true, render: (r) => `${num(r.DailyVolatilityPct)}%` },
              { key: "AverageVolume", label: "KL trung bình", numeric: true, render: (r) => int(r.AverageVolume) },
            ]} />
          </>
        );
      }}</Async>
      <Technical><p>Thủ tục <code>dbo.usp_CompareInstruments(@DatasetId, @Tickers, @FromDate, @ToDate)</code> trả về bảng tóm tắt và chuỗi giá quy đổi.</p></Technical>
    </Panel>
  );
}

/* ------------------------------------------------------------ statistics */
interface StatRow { Ticker: string; ExchangeCode: string; Sessions: number; FirstClose: number; LastClose: number; PeriodReturnPct: number; PeriodHigh: number; PeriodLow: number; AverageVolume: number; DailyVolatilityPct: number }

function Statistics() {
  const { datasets } = useReference();
  const [datasetId, setDatasetId] = useState(1);
  const last = datasets.find((d) => d.DatasetId === 1)?.LastDate ?? "";
  const [start, setStart] = useState(last ? `${last.slice(0, 4)}-01-01` : "");
  const [end, setEnd] = useState("");
  const [sort, setSort] = useState<Sort>({ key: "PeriodReturnPct", desc: true });
  const data = useApi<{ rows: StatRow[] }>(`/api/market/statistics${qs({ dataset_id: datasetId, start, end })}`);
  return (
    <Panel title="Thống kê từng mã trong một kỳ">
      <div className="toolbar">
        <DatasetSelect value={datasetId} onChange={setDatasetId} />
        <label className="field">Từ ngày <input type="date" value={start} onChange={(e) => setStart(e.target.value)} /></label>
        <label className="field">Đến ngày <input type="date" value={end} onChange={(e) => setEnd(e.target.value)} /></label>
      </div>
      <Async res={data}>{(d) => (<>
        <p className="muted">{int(d.rows.length)} mã có dữ liệu trong kỳ</p>
        <DataTable testId="statistics" scroll rows={sortRows(d.rows, sort)} sort={sort} onSort={setSort} empty="Không có dữ liệu trong kỳ này." columns={[
          { key: "Ticker", label: "Mã", render: (r) => <a href={`#/market/instrument/${r.Ticker}`}>{r.Ticker}</a> },
          { key: "ExchangeCode", label: "Sàn" },
          { key: "Sessions", label: "Số phiên", numeric: true },
          { key: "FirstClose", label: "Giá đầu kỳ", numeric: true, render: (r) => num(r.FirstClose) },
          { key: "LastClose", label: "Giá cuối kỳ", numeric: true, render: (r) => num(r.LastClose) },
          { key: "PeriodReturnPct", label: "Tỷ suất", numeric: true, render: (r) => <span className={tone(r.PeriodReturnPct)}>{pct(r.PeriodReturnPct)}</span> },
          { key: "PeriodHigh", label: "Cao nhất", numeric: true, render: (r) => num(r.PeriodHigh) },
          { key: "PeriodLow", label: "Thấp nhất", numeric: true, render: (r) => num(r.PeriodLow) },
          { key: "AverageVolume", label: "KL trung bình", numeric: true, render: (r) => int(r.AverageVolume) },
          { key: "DailyVolatilityPct", label: "Độ biến động ngày", numeric: true, render: (r) => (r.DailyVolatilityPct === null ? DASH : `${num(r.DailyVolatilityPct)}%`) },
        ]} />
      </>)}</Async>
      <Technical><p>Hàm trả bảng <code>dbo.fn_PeriodStatistics(@DatasetId, @FromDate, @ToDate, NULL)</code>, nối với bảng mã chứng khoán và sàn.</p></Technical>
    </Panel>
  );
}

/* ------------------------------------------------------------ calendar */
const MONTHS = Array.from({ length: 12 }, (_, i) => `Tháng ${i + 1}`);

function Calendar() {
  const { datasets } = useReference();
  const last = datasets.find((d) => d.DatasetId === 1)?.LastDate ?? new Date().toISOString().slice(0, 10);
  const [exchange, setExchange] = useState("HOSE");
  const [at, setAt] = useState({ year: Number(last.slice(0, 4)), month: Number(last.slice(5, 7)) });
  const data = useApi<{ sessions: { TradeDate: string; Instruments: number }[]; span: { FirstDate: string | null; LastDate: string | null; Sessions: number } }>(
    `/api/market/calendar${qs({ ...at, exchange })}`);
  const move = (delta: number) => setAt(({ year, month }) => {
    const m = year * 12 + month - 1 + delta;
    return { year: Math.floor(m / 12), month: (m % 12) + 1 };
  });
  const first = new Date(Date.UTC(at.year, at.month - 1, 1));
  const days = new Date(Date.UTC(at.year, at.month, 0)).getUTCDate();
  const lead = (first.getUTCDay() + 6) % 7;
  return (
    <Panel title="Lịch giao dịch" note="Một ngày là phiên khi sàn được ghi nhận có giao dịch. Cuối tuần và ngày nghỉ không có phiên.">
      <div className="toolbar">
        <label className="field">Sàn
          <select value={exchange} onChange={(e) => setExchange(e.target.value)}><option>HOSE</option><option>HNX</option></select>
        </label>
        <button type="button" className="btn" onClick={() => move(-1)}>‹ Tháng trước</button>
        <strong data-testid="calendar-month">{MONTHS[at.month - 1]} {at.year}</strong>
        <button type="button" className="btn" onClick={() => move(1)}>Tháng sau ›</button>
      </div>
      <Async res={data}>{(d) => {
        const count = new Map(d.sessions.map((s) => [Number(s.TradeDate.slice(8, 10)), s.Instruments]));
        return (
          <>
            {d.sessions.length === 0 && <Empty>Tháng này chưa ghi nhận phiên nào.</Empty>}
            <div className="calendar" data-testid="calendar">
              {["T2", "T3", "T4", "T5", "T6", "T7", "CN"].map((w) => <div key={w} className="weekday">{w}</div>)}
              {Array.from({ length: lead }, (_, i) => <div key={`blank-${i}`} />)}
              {Array.from({ length: days }, (_, i) => i + 1).map((day) => (
                <div key={day} className={count.has(day) ? "day session" : "day"}>
                  <b>{day}</b>
                  {count.has(day) && <span>{int(count.get(day))} mã</span>}
                </div>
              ))}
            </div>
            <p className="note">{d.sessions.length} phiên trong tháng. Lịch đang lưu: {toDay(d.span.FirstDate)} đến {toDay(d.span.LastDate)} ({int(d.span.Sessions)} phiên).</p>
          </>
        );
      }}</Async>
      <Technical><p>Bảng <code>dbo.TradingSession</code> (khóa chính <code>ExchangeId, TradeDate</code>), kèm số dòng <code>dbo.DailyPrice</code> của từng ngày.</p></Technical>
    </Panel>
  );
}

export function MarketData({ tab, arg }: { tab: string; arg: string }) {
  const active = TABS.some((t) => t.id === tab) ? tab : "instruments";
  return (
    <>
      <Tabs base="market" tabs={TABS} active={active} />
      {active === "instruments" && <Instruments />}
      {active === "instrument" && <Instrument key={arg || "FPT"} ticker={(arg || "FPT").toUpperCase()} />}
      {active === "compare" && <Compare />}
      {active === "statistics" && <Statistics />}
      {active === "calendar" && <Calendar />}
    </>
  );
}
