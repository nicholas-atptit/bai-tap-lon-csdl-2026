import { useState } from "react";
import { postJson, qs } from "../api";
import { Async, DataTable, ErrorBox, ExportButtons, Pager, Panel, ParamForm, ResultGrid, Sql, Tabs, Technical, cell, int, num, useAction, type ParamSpec, type Sort } from "../components";
import { paramOptions, useReference } from "../context";
import type { Run } from "../types";
import { useApi } from "../useApi";

const TABS = [
  { id: "queries", label: "Truy vấn nghiệp vụ" },
  { id: "views", label: "View" },
  { id: "procedures", label: "Thủ tục lưu trữ" },
  { id: "functions", label: "Hàm" },
  { id: "transactions", label: "Giao dịch và toàn vẹn" },
  { id: "performance", label: "Hiệu năng" },
];

interface Query { QueryId: string; Title: string; Objective: string; Concepts: string; SqlText: string; Params: ParamSpec[] }
interface Module { Name: string; Purpose: string | null; Signature: string | null; Definition: string; Runnable: boolean; Params: ParamSpec[] }

function Results({ run, testId }: { run: Run; testId: string }) {
  return (
    <div data-testid={testId}>
      {run.result_sets.map((set, i) => (
        <div key={i}>
          <p className="note" data-testid="result-summary">
            {run.result_sets.length > 1 ? `Tập kết quả ${i + 1}: ` : ""}{int(set.row_count)} dòng
            {set.truncated ? " (hiển thị các dòng đầu)" : ""} · {num(run.elapsed_ms, 1)} ms tại SQL Server và trình điều khiển
          </p>
          <ResultGrid columns={set.columns} rows={set.rows} />
        </div>
      ))}
    </div>
  );
}

function Picker<T>({ items, id, label, selected, onSelect }: { items: T[]; id: (t: T) => string; label: (t: T) => string; selected: string; onSelect: (v: string) => void }) {
  return (
    <div className="list">
      {items.map((t) => (
        <button key={id(t)} type="button" aria-pressed={id(t) === selected} onClick={() => onSelect(id(t))}>
          <span>{label(t)}</span>
        </button>
      ))}
    </div>
  );
}

function QueryPanel({ query }: { query: Query }) {
  const options = paramOptions(useReference());
  const run = useAction(async (params: Record<string, string>) => ({ params, ...(await postJson<Run>(`/api/lab/queries/${query.QueryId}/run`, { params })) }));
  return (
    <Panel title={`${query.QueryId} · ${query.Title}`} testId="query">
      <p>{query.Objective}</p>
      <p className="note">Minh họa: {query.Concepts}</p>
      <Sql code={query.SqlText} testId="query-sql" />
      <ParamForm specs={query.Params} busy={run.busy} onRun={run.run} options={options} />
      {run.error && <ErrorBox error={run.error} />}
      {run.result && (
        <>
          <ExportButtons url={(f) => `/api/lab/queries/${query.QueryId}/export${qs({ format: f })}`} payload={{ params: run.result.params }} testId="export-query" />
          <Results run={run.result} testId="query-result" />
        </>
      )}
    </Panel>
  );
}

function Queries({ selected }: { selected: string }) {
  const data = useApi<{ queries: Query[] }>("/api/lab/queries");
  return (
    <Async res={data}>{(d) => {
      const query = d.queries.find((q) => q.QueryId === selected) ?? d.queries[0];
      return (
        <div className="split split-explorer">
          <Panel title={`Thư viện truy vấn (${d.queries.length})`}>
            <Picker items={d.queries} id={(q) => q.QueryId} label={(q) => `${q.QueryId} · ${q.Title}`} selected={query.QueryId} onSelect={(v) => { window.location.hash = `#/lab/queries/${v}`; }} />
          </Panel>
          <div><QueryPanel key={query.QueryId} query={query} /></div>
        </div>
      );
    }}</Async>
  );
}

function ViewData({ view }: { view: { ViewName: string; Purpose: string; Definition: string } }) {
  const [filter, setFilter] = useState({ column: "", value: "" });
  const [sort, setSort] = useState<Sort | undefined>();
  const [page, setPage] = useState(1);
  const data = useApi<{ columns: string[]; rows: Record<string, unknown>[]; total: number; page_size: number }>(
    `/api/lab/views/${view.ViewName}${qs({ column: filter.value ? filter.column : "", value: filter.column ? filter.value : "", sort: sort?.key, desc: sort?.desc, page })}`);
  const [columns, setColumns] = useState<string[]>([]);
  if (data.status === "success" && data.data.columns.join() !== columns.join()) setColumns(data.data.columns);
  return (
    <Panel title={`dbo.${view.ViewName}`} testId="view">
      <p>{view.Purpose}</p>
      <details><summary>Định nghĩa view</summary><Sql code={view.Definition} /></details>
      <div className="toolbar">
        <label className="field">Cột cần lọc
          <select value={filter.column} onChange={(e) => { setFilter({ ...filter, column: e.target.value }); setPage(1); }}>
            <option value="">Không lọc</option>
            {columns.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </label>
        <label className="field grow">Chứa
          <input value={filter.value} maxLength={100} disabled={!filter.column} aria-label="Giá trị lọc" onChange={(e) => { setFilter({ ...filter, value: e.target.value }); setPage(1); }} />
        </label>
        <ExportButtons url={(f) => `/api/lab/views/${view.ViewName}/export${qs({ column: filter.value ? filter.column : "", value: filter.column ? filter.value : "", format: f })}`} testId="export-view" />
      </div>
      <Async res={data}>{(d) => (
        <>
          <DataTable testId="view-rows" rows={d.rows} sort={sort} onSort={(s) => { setSort(s); setPage(1); }} empty="View không trả về dòng nào."
            columns={d.columns.map((c) => ({ key: c, label: c, render: (r: Record<string, unknown>) => cell(r[c]) }))} />
          <Pager total={d.total} page={page} pageSize={d.page_size} onPage={setPage} />
        </>
      )}</Async>
    </Panel>
  );
}

function Views({ selected }: { selected: string }) {
  const data = useApi<{ views: { ViewName: string; Purpose: string; Definition: string }[] }>("/api/lab/views");
  return (
    <Async res={data}>{(d) => {
      const view = d.views.find((v) => v.ViewName === selected) ?? d.views[0];
      return (
        <div className="split split-explorer">
          <Panel title={`View (${d.views.length})`}>
            <Picker items={d.views} id={(v) => v.ViewName} label={(v) => v.ViewName} selected={view.ViewName} onSelect={(v) => { window.location.hash = `#/lab/views/${v}`; }} />
          </Panel>
          <div><ViewData key={view.ViewName} view={view} /></div>
        </div>
      );
    }}</Async>
  );
}

function ModulePanel({ module, kind }: { module: Module; kind: "procedures" | "functions" }) {
  const options = paramOptions(useReference());
  const run = useAction((params: Record<string, string>) => postJson<Run & { statement?: string }>(`/api/lab/${kind}/${module.Name}/run`, { params }));
  return (
    <Panel title={module.Name} testId="module">
      <p>{module.Purpose}</p>
      <p className="note">Tham số: <code>{module.Signature ?? "không có"}</code></p>
      {module.Runnable ? (
        <>
          <ParamForm specs={module.Params} busy={run.busy} onRun={run.run} options={options} submit={kind === "procedures" ? "Thực thi" : "Gọi hàm"} />
          {run.error && <ErrorBox error={run.error} />}
          {run.result?.statement && <Sql code={run.result.statement} />}
          {run.result && <Results run={run.result} testId="module-result" />}
        </>
      ) : (
        <p className="note">{module.Name === "dbo.usp_ImportDailyPrices"
          ? <>Được thực thi từ <a href="#/data/import">Quản lý dữ liệu → Nhập tệp</a> với tệp thật.</>
          : module.Name.startsWith("ops.") ? <>Ứng dụng thực thi trong lúc <a href="#/data/sync">đồng bộ</a> và duyệt dữ liệu.</>
          : "Dùng trong bước xem trước và thủ tục nạp dữ liệu."}</p>
      )}
      <details open={!module.Runnable}><summary>Định nghĩa T-SQL</summary><Sql code={module.Definition} /></details>
    </Panel>
  );
}

function Modules({ kind, selected }: { kind: "procedures" | "functions"; selected: string }) {
  const data = useApi<{ procedures?: Module[]; functions?: Module[] }>(`/api/lab/${kind}`);
  return (
    <Async res={data}>{(d) => {
      const items = d[kind]!;
      const module = items.find((m) => m.Name === selected) ?? items[0];
      return (
        <div className="split split-explorer">
          <Panel title={`${kind === "procedures" ? "Thủ tục lưu trữ" : "Hàm người dùng"} (${items.length})`}>
            <Picker items={items} id={(m) => m.Name} label={(m) => m.Name} selected={module.Name} onSelect={(v) => { window.location.hash = `#/lab/${kind}/${v}`; }} />
          </Panel>
          <div><ModulePanel key={module.Name} module={module} kind={kind} /></div>
        </div>
      );
    }}</Async>
  );
}

const INTEGRITY = [
  ["PK", "Khóa chính"], ["FK", "Khóa ngoại"], ["UNIQUE", "UNIQUE"], ["NOTNULL", "NOT NULL"],
  ["CHECK", "CHECK"], ["DEFAULT", "DEFAULT"], ["TRIGGER", "Trigger"],
] as const;
const SCENARIOS = [["COMMIT", "COMMIT hai dòng"], ["ROLLBACK", "ROLLBACK hai dòng"], ["ERROR", "Lỗi giữa giao dịch"]] as const;

function Transactions() {
  const transaction = useAction((Scenario: string) => postJson<Run>("/api/lab/procedures/app.usp_RunTransactionDemo/run", { params: { Scenario } }));
  const integrity = useAction((Case: string) => postJson<Run>("/api/lab/procedures/app.usp_IntegrityDemo/run", { params: { Case } }));
  const outcome = integrity.result?.result_sets[0]?.rows[0] as { Attempted?: string; Outcome?: string; ErrorNumber?: number | null; ErrorMessage?: string | null; DefaultValue?: string | null } | undefined;
  return (
    <>
      <Panel title="Giao dịch (transaction)" note="Chỉ ghi vào bảng app.TransactionDemo, không chạm dữ liệu thị trường.">
        <div className="toolbar">
          {SCENARIOS.map(([id, label]) => <button key={id} type="button" className="btn" disabled={transaction.busy} onClick={() => transaction.run(id)}>{label}</button>)}
        </div>
        {transaction.error && <ErrorBox error={transaction.error} />}
        {transaction.result && <Results run={transaction.result} testId="transaction-result" />}
      </Panel>
      <Panel title="Ràng buộc toàn vẹn" note="Mỗi nút thử một thay đổi bị cấm trong giao dịch luôn được ROLLBACK.">
        <div className="toolbar">
          {INTEGRITY.map(([id, label]) => <button key={id} type="button" className="btn" disabled={integrity.busy} onClick={() => integrity.run(id)}>{label}</button>)}
        </div>
        {integrity.error && <ErrorBox error={integrity.error} />}
        {outcome && (
          <div className="alert alert-ok" role="status" data-testid="integrity-result">
            <strong>{outcome.Outcome === "BLOCKED" ? "Cơ sở dữ liệu đã chặn" : outcome.Outcome === "DEFAULT_APPLIED" ? "Đã áp dụng giá trị mặc định" : outcome.Outcome}</strong>
            <code>{outcome.Attempted}</code>
            {outcome.ErrorMessage && <span>Lỗi {outcome.ErrorNumber} (thông báo gốc của SQL Server): {outcome.ErrorMessage}</span>}
            {outcome.DefaultValue && <span>CreatedAt nhận giá trị {outcome.DefaultValue} dù câu lệnh không cung cấp.</span>}
          </div>
        )}
      </Panel>
      <Panel title="Đồng thời và chống trùng">
        <p>Các lần nạp vào cùng tập dữ liệu được xếp hàng bằng <code>sp_getapplock</code> trong giao dịch; khóa chống trùng là khóa chính
          <code> (DatasetId, InstrumentId, TradeDate)</code>; chỉ mục duy nhất có lọc từ chối nạp cùng một tệp hai lần. Mỗi tập dữ liệu chỉ có
          một lần đồng bộ đang chạy. Cơ sở dữ liệu bật READ_COMMITTED_SNAPSHOT nên trang đọc không bị chặn khi đang nạp.</p>
      </Panel>
      <Technical><p>Thủ tục <code>app.usp_RunTransactionDemo</code> và <code>app.usp_IntegrityDemo</code>; mở trong tab Thủ tục lưu trữ để đọc T-SQL.</p></Technical>
    </>
  );
}

interface Measurement { label: string; statement: string; result: Record<string, unknown>; median_ms: number; runs: number; logical_reads: number | null; rows_read: number | null; operators: string[] }

function PerformanceCase({ spec }: { spec: { id: string; title: string; explanation: string } }) {
  const measure = useAction(() => postJson<{ variants: Measurement[]; same_result: boolean }>(`/api/lab/performance/${spec.id}`, {}));
  return (
    <Panel title={spec.title} testId={`perf-${spec.id}`} actions={<button type="button" className="btn btn-primary" disabled={measure.busy} onClick={() => measure.run()}>{measure.busy ? "Đang đo…" : "Đo"}</button>}>
      <p>{spec.explanation}</p>
      {measure.error && <ErrorBox error={measure.error} />}
      {measure.result && (
        <>
          <DataTable testId="measurements" rows={measure.result.variants} columns={[
            { key: "label", label: "Đường truy cập" },
            { key: "operators", label: "Toán tử trong kế hoạch thực tế", render: (v) => v.operators.join(", ") },
            { key: "logical_reads", label: "Số trang đọc (logical reads)", numeric: true, render: (v) => int(v.logical_reads) },
            { key: "rows_read", label: "Số dòng đọc", numeric: true, render: (v) => int(v.rows_read) },
            { key: "median_ms", label: "Trung vị (ms)", numeric: true, render: (v) => num(v.median_ms) },
            { key: "result", label: "Kết quả", render: (v) => Object.values(v.result).map((x) => String(x)).join(" / ") },
          ]} />
          <p className="note">{measure.result.same_result ? "Hai đường truy cập trả về cùng kết quả." : "Kết quả khác nhau."} Thời gian là trung vị của {measure.result.variants[0].runs} lần chạy trên máy này.</p>
          {measure.result.variants.map((v) => <details key={v.label}><summary>Câu lệnh: {v.label}</summary><Sql code={v.statement} /></details>)}
        </>
      )}
    </Panel>
  );
}

function Performance() {
  const data = useApi<{ cases: { id: string; title: string; explanation: string }[] }>("/api/lab/performance");
  return <Async res={data}>{(d) => <>{d.cases.map((c) => <PerformanceCase key={c.id} spec={c} />)}</>}</Async>;
}

export function SqlLab({ tab, arg }: { tab: string; arg: string }) {
  const active = TABS.some((t) => t.id === tab) ? tab : "queries";
  return (
    <>
      <Tabs base="lab" tabs={TABS} active={active} />
      {active === "queries" && <Queries selected={arg} />}
      {active === "views" && <Views selected={arg} />}
      {active === "procedures" && <Modules key="procedures" kind="procedures" selected={arg} />}
      {active === "functions" && <Modules key="functions" kind="functions" selected={arg} />}
      {active === "transactions" && <Transactions />}
      {active === "performance" && <Performance />}
    </>
  );
}
