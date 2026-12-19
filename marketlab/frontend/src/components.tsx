import { useState, type FormEvent, type ReactNode } from "react";
import { ApiError, download } from "./api";
import type { Resource } from "./useApi";

/* ------------------------------------------------------------ formatting: a missing value is a dash, never 0 */
export const DASH = "—";
export function num(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || Number.isNaN(v)) return DASH;
  return new Intl.NumberFormat("vi-VN", { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(v);
}
export const int = (v: number | null | undefined) => num(v, 0);
export const text = (v: string | null | undefined) => (v === null || v === undefined || v === "" ? DASH : v);
export const signed = (v: number | null | undefined, digits = 2) =>
  v === null || v === undefined ? DASH : `${v > 0 ? "+" : ""}${num(v, digits)}`;
export const pct = (v: number | null | undefined) => (v === null || v === undefined ? DASH : `${signed(v)}%`);
export const tone = (v: number | null | undefined) => (v === null || v === undefined || v === 0 ? "" : v > 0 ? "up" : "down");
/** Database timestamps are UTC; show them in the viewer's local time. */
export function when(v: string | null | undefined): string {
  if (!v) return DASH;
  const d = new Date(v.endsWith("Z") ? v : `${v}Z`);
  return Number.isNaN(d.getTime()) ? v : d.toLocaleString("vi-VN", { dateStyle: "medium", timeStyle: "short" });
}
export const toApiError = (e: unknown) => (e instanceof ApiError ? e : new ApiError(0, "UNKNOWN", String(e)));

/** A database date (yyyy-mm-dd) as Vietnamese dd/mm/yyyy. */
export const day = (v: string | null | undefined) => (v ? `${v.slice(8, 10)}/${v.slice(5, 7)}/${v.slice(0, 4)}` : DASH);

/* Codes stored in the database, shown in Vietnamese. The code itself is unchanged in SQL. */
const CODES: Record<string, string> = {
  SUCCEEDED: "Thành công", PARTIAL: "Một phần", FAILED: "Thất bại", RUNNING: "Đang chạy", LOADED: "Đã nạp",
  IDLE: "Đang chờ", SYNCING: "Đang đồng bộ", STOPPED: "Đã dừng", ERROR: "Lỗi",
  MANUAL: "Thủ công", SCHEDULED: "Tự động", BACKFILL: "Rà soát toàn bộ", OK: "Thành công", NO_DATA: "Không có dữ liệu",
  INSERT: "Thêm mới", DUPLICATE: "Trùng lặp", FLAG: "Chờ duyệt", REJECT: "Từ chối", PENDING: "Chờ duyệt",
  FILE_UPLOAD: "Tệp tải lên", PROVIDER_SYNC: "Đồng bộ", MATCH: "Khớp", MISMATCH: "Lệch", SESSION_LAG: "Khác phiên",
  REFERENCE_UNAVAILABLE: "Không có tham chiếu", ADJUSTED: "đã điều chỉnh", UNKNOWN: "chưa xác định",
};
export const vn = (code: string | null | undefined) => (code ? CODES[code] ?? code : DASH);
/** Labels recorded by earlier runs in English are shown in Vietnamese; the stored text is not rewritten. */
export const stored = (v: string | null | undefined) => (v ? v.replace(/^DNSE synchronization job (\d+)$/, "Đồng bộ DNSE lần $1")
  .replace("waiting for the next interval", "đang chờ lượt kế tiếp").replace("last run ", "lần chạy cuối ").replace(" new rows", " dòng mới")
  .replace("stopped on request", "đã dừng theo yêu cầu").replace("SUCCEEDED", "thành công").replace("PARTIAL", "một phần").replace("FAILED", "thất bại") : DASH);

const COLUMN_LABELS: Record<string, string> = {
  RowNumber: "Dòng", Disposition: "Kết quả", ReasonCode: "Mã lý do", ReasonDetail: "Lý do", TradeDate: "Ngày", OpenPrice: "Mở cửa",
  HighPrice: "Cao nhất", LowPrice: "Thấp nhất", ClosePrice: "Đóng cửa", Volume: "Khối lượng", RawRecord: "Dòng gốc",
  Ticker: "Mã", Status: "Trạng thái", RowsFetched: "Tải về", RowsInserted: "Thêm mới", RowsFlagged: "Chờ duyệt",
  RowsRejected: "Từ chối", LastBarDate: "Phiên cuối", ErrorMessage: "Thông báo", ticker: "Mã", stored_date: "Phiên đã lưu",
  stored_close: "Giá đã lưu", vndirect_date: "Phiên VNDIRECT", vndirect_close: "Giá VNDIRECT", status: "Trạng thái",
};

/* ------------------------------------------------------------ layout */
export function Panel({ title, note, actions, children, testId }: { title?: string; note?: string; actions?: ReactNode; children: ReactNode; testId?: string }) {
  return (
    <section className="panel" data-testid={testId}>
      {(title || actions) && (
        <header className="panel-head">
          <div>
            {title && <h2>{title}</h2>}
            {note && <p className="note">{note}</p>}
          </div>
          {actions && <div className="actions">{actions}</div>}
        </header>
      )}
      {children}
    </section>
  );
}

export function Stat({ id, label, value, hint }: { id: string; label: string; value: string; hint?: string }) {
  return (
    <div className="stat">
      <span>{label}</span>
      <strong data-testid={`kpi-${id}`}>{value}</strong>
      {hint && <small>{hint}</small>}
    </div>
  );
}

export function Tabs({ base, tabs, active }: { base: string; tabs: { id: string; label: string }[]; active: string }) {
  return (
    <nav className="tabs" aria-label="Chế độ xem">
      {tabs.map((t) => (
        <a key={t.id} href={`#/${base}/${t.id}`} aria-current={t.id === active ? "page" : undefined}>{t.label}</a>
      ))}
    </nav>
  );
}

export function ErrorBox({ error }: { error: ApiError }) {
  return (
    <div role="alert" className="alert alert-error">
      <strong>{error.message}</strong>
      <small>{error.code}{error.status ? ` · HTTP ${error.status}` : ""}{error.requestId ? ` · yêu cầu ${error.requestId}` : ""}</small>
    </div>
  );
}

export const Loading = ({ what = "Đang tải" }: { what?: string }) => <p className="state" aria-busy="true">{what}…</p>;
export const Empty = ({ children }: { children: ReactNode }) => <p className="state">{children}</p>;

export function Async<T>({ res, children }: { res: Resource<T>; children: (data: T) => ReactNode }) {
  if (res.status === "error") return <ErrorBox error={res.error} />;
  if (res.status !== "success") return <Loading />;
  return <>{children(res.data)}</>;
}

/* ------------------------------------------------------------ tables */
export interface Column<T> {
  key: string;
  label: string;
  render?: (row: T) => ReactNode;
  numeric?: boolean;
  sortable?: boolean;
}
export interface Sort { key: string; desc: boolean }

export function DataTable<T extends object>({ columns, rows, sort, onSort, testId, scroll, empty = "Không có dòng nào.", selected, rowKey }: {
  columns: Column<T>[]; rows: T[]; sort?: Sort; onSort?: (s: Sort) => void; testId?: string; scroll?: boolean;
  empty?: string; selected?: (row: T) => boolean; rowKey?: (row: T, i: number) => string | number;
}) {
  if (!rows.length) return <Empty>{empty}</Empty>;
  return (
    <div className={`table-wrap${scroll ? " table-scroll" : ""}`}>
      <table data-testid={testId}>
        <thead>
          <tr>
            {columns.map((c) => (
              <th key={c.key} scope="col" className={c.numeric ? "r" : undefined}
                aria-sort={sort?.key === c.key ? (sort.desc ? "descending" : "ascending") : undefined}>
                {onSort && c.sortable !== false ? (
                  <button type="button" className="sort" onClick={() => onSort({ key: c.key, desc: sort?.key === c.key ? !sort.desc : !!c.numeric })}>
                    {c.label}<span aria-hidden="true">{sort?.key === c.key ? (sort.desc ? " ▼" : " ▲") : ""}</span>
                  </button>
                ) : c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={rowKey ? rowKey(row, i) : i} className={selected?.(row) ? "selected" : undefined}>
              {columns.map((c) => (
                <td key={c.key} className={c.numeric ? "r" : undefined} data-col={c.key}>
                  {c.render ? c.render(row) : cell((row as Record<string, unknown>)[c.key])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Display form of a raw SQL value (exports keep full precision). */
export function cell(v: unknown): ReactNode {
  if (v === null || v === undefined) return DASH;
  if (typeof v === "boolean") return v ? "Có" : "Không";
  if (typeof v === "number") return v.toLocaleString("vi-VN", { maximumFractionDigits: 4 });
  const s = String(v);
  return s.length > 90 ? <span className="clip" title={s}>{s}</span> : s;
}

export function sortRows<T extends object>(rows: T[], sort: Sort | undefined): T[] {
  if (!sort) return rows;
  const get = (r: T) => (r as Record<string, unknown>)[sort.key];
  return [...rows].sort((a, b) => {
    const x = get(a), y = get(b);
    if (x === y) return 0;
    if (x === null || x === undefined) return 1;
    if (y === null || y === undefined) return -1;
    const order = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y));
    return sort.desc ? -order : order;
  });
}

export function Pager({ total, page, pageSize, onPage, label = "Phân trang" }: { total: number; page: number; pageSize: number; onPage: (p: number) => void; label?: string }) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  const from = total === 0 ? 0 : (page - 1) * pageSize + 1;
  return (
    <nav className="pager" aria-label={label}>
      <span data-testid="pager-range">{int(from)}–{int(Math.min(total, page * pageSize))} trên {int(total)}</span>
      <button type="button" className="btn btn-sm" disabled={page <= 1} onClick={() => onPage(page - 1)}>‹ Trước</button>
      <button type="button" className="btn btn-sm" disabled={page >= pages} onClick={() => onPage(page + 1)}>Sau ›</button>
    </nav>
  );
}

/** A grid whose columns come from the server, paged in the browser. */
export function ResultGrid({ columns, rows, testId, size = 20, translate = false }: { columns: string[]; rows: Record<string, unknown>[]; testId?: string; size?: number; translate?: boolean }) {
  const [page, setPage] = useState(1);
  const [sort, setSort] = useState<Sort | undefined>();
  const at = Math.min(page, Math.max(1, Math.ceil(rows.length / size)));
  const cols: Column<Record<string, unknown>>[] = columns.map((c) => ({
    key: c, label: translate ? COLUMN_LABELS[c] ?? c : c, numeric: typeof rows[0]?.[c] === "number",
    render: translate && ["Disposition", "Status", "status"].includes(c) ? (r: Record<string, unknown>) => vn(String(r[c] ?? "")) : undefined,
  }));
  return (
    <>
      <DataTable columns={cols} rows={sortRows(rows, sort).slice((at - 1) * size, at * size)} sort={sort} onSort={(s) => { setSort(s); setPage(1); }}
        testId={testId} scroll empty="Câu lệnh không trả về dòng nào." />
      {rows.length > size && <Pager total={rows.length} page={at} pageSize={size} onPage={setPage} label="Trang kết quả" />}
    </>
  );
}

/* ------------------------------------------------------------ SQL text */
const KEYWORDS = /('(?:[^']|'')*'|--[^\n]*|\/\*[\s\S]*?\*\/|\b(?:ADD|ALL|ALTER|AND|APPLY|AS|ASC|BEGIN|BETWEEN|BY|CASE|CATCH|CHECK|COMMIT|CONSTRAINT|CREATE|CROSS|DECLARE|DEFAULT|DELETE|DENY|DESC|DISTINCT|ELSE|END|EXCEPT|EXEC|EXISTS|FOREIGN|FROM|FULL|FUNCTION|GRANT|GROUP|HAVING|IF|IN|INDEX|INNER|INSERT|INTERSECT|INTO|IS|JOIN|KEY|LEFT|LIKE|NOT|NULL|OFFSET|ON|OR|ORDER|OUTER|OVER|PARTITION|PERCENT|PRIMARY|PROCEDURE|REFERENCES|RETURN|RETURNS|RIGHT|ROLLBACK|SELECT|SET|TABLE|THEN|THROW|TOP|TRAN|TRANSACTION|TRIGGER|TRY|UNION|UNIQUE|UPDATE|VALUES|VIEW|WHEN|WHERE|WITH)\b)/gi;

/** Highlighted SQL, rendered as text nodes only. */
export function Sql({ code, testId }: { code: string; testId?: string }) {
  return (
    <pre className="sql" data-testid={testId}>
      {code.split(KEYWORDS).map((part, i) =>
        i % 2 === 0 ? part : <span key={i} className={part.startsWith("--") || part.startsWith("/*") ? "c" : part.startsWith("'") ? "s" : "k"}>{part}</span>)}
    </pre>
  );
}

/** Collapsible technical note: which database objects serve the current view. */
export function Technical({ children }: { children: ReactNode }) {
  return (
    <details className="technical">
      <summary>Màn hình này đọc cơ sở dữ liệu như thế nào</summary>
      <div>{children}</div>
    </details>
  );
}

/* ------------------------------------------------------------ export and actions */
export function ExportButtons({ url, payload, testId }: { url: (format: string) => string; payload?: unknown; testId?: string }) {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  async function run(format: string) {
    setBusy(true); setMessage(null);
    try {
      const rows = await download(url(format), payload);
      setMessage({ ok: true, text: `Đã tải ${format.toUpperCase()}${rows === null ? "" : ` (${int(rows)} dòng)`}` });
    } catch (e) {
      setMessage({ ok: false, text: toApiError(e).message });
    } finally {
      setBusy(false);
    }
  }
  return (
    <span className="export" data-testid={testId}>
      <span className="note">Xuất</span>
      {["csv", "xlsx", "json"].map((f) => (
        <button key={f} type="button" className="btn btn-sm" disabled={busy} onClick={() => run(f)} data-testid={`export-${f}`}>{f.toUpperCase()}</button>
      ))}
      {message && <span className={message.ok ? "ok-text" : "error-text"} role={message.ok ? "status" : "alert"}>{message.text}</span>}
    </span>
  );
}

/** Runs an action and keeps its busy/error state. */
export function useAction<A extends unknown[], R>(fn: (...args: A) => Promise<R>) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [result, setResult] = useState<R | null>(null);
  async function run(...args: A): Promise<R | null> {
    setBusy(true); setError(null);
    try {
      const value = await fn(...args);
      setResult(value);
      return value;
    } catch (e) {
      setError(toApiError(e));
      setResult(null);
      return null;
    } finally {
      setBusy(false);
    }
  }
  return { busy, error, result, run, reset: () => { setError(null); setResult(null); } };
}

/* ------------------------------------------------------------ parameter forms */
export interface ParamSpec { name: string; label: string; type: string; default: string; choices?: string[] }

export function ParamForm({ specs, onRun, busy, submit = "Chạy", options }: {
  specs: ParamSpec[]; onRun: (values: Record<string, string>) => void; busy: boolean; submit?: string;
  options: { datasets: { DatasetId: number; DatasetCode: string }[]; tickers: string[]; indexes: string[] };
}) {
  const [values, setValues] = useState<Record<string, string>>(() => Object.fromEntries(specs.map((s) => [s.name, s.default])));
  const set = (name: string, value: string) => setValues((v) => ({ ...v, [name]: value }));
  function send(e: FormEvent) {
    e.preventDefault();
    onRun(values);
  }
  return (
    <form className="toolbar" onSubmit={send}>
      {specs.map((s) => {
        const id = `param-${s.name}`;
        const choices = s.type === "dataset" ? options.datasets.map((d) => [String(d.DatasetId), d.DatasetCode])
          : s.type === "index" ? options.indexes.map((i) => [i, i])
          : s.type === "choice" ? (s.choices ?? []).map((c) => [c, c]) : null;
        return (
          <label key={s.name} className="field" htmlFor={id}>
            {s.label}
            {choices ? (
              <select id={id} value={values[s.name]} onChange={(e) => set(s.name, e.target.value)}>
                {choices.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
            ) : (
              <input id={id} value={values[s.name]} onChange={(e) => set(s.name, e.target.value)}
                type={s.type === "date" ? "date" : s.type === "int" || s.type === "decimal" ? "number" : "text"}
                step={s.type === "decimal" ? "any" : undefined} list={s.type === "ticker" ? "tickers" : undefined} required />
            )}
          </label>
        );
      })}
      <datalist id="tickers">{options.tickers.map((t) => <option key={t} value={t} />)}</datalist>
      <button type="submit" className="btn btn-primary" disabled={busy}>{busy ? "Đang chạy…" : submit}</button>
    </form>
  );
}
