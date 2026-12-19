import { useEffect, useState, type FormEvent } from "react";
import { download, postForm, postJson, qs } from "../api";
import { Async, DataTable, Empty, ErrorBox, ExportButtons, Panel, ResultGrid, Stat, Tabs, Technical, day, int, num, pct, sortRows, stored, toApiError, tone, useAction, vn, when, type Sort } from "../components";
import { useReference } from "../context";
import type { SyncJob } from "../types";
import { useApi } from "../useApi";

const TABS = [
  { id: "datasets", label: "Tập dữ liệu" },
  { id: "import", label: "Nhập tệp" },
  { id: "history", label: "Lịch sử nhập" },
  { id: "export", label: "Xuất dữ liệu" },
  { id: "sync", label: "Đồng bộ" },
  { id: "quality", label: "Chất lượng dữ liệu" },
];

function Datasets() {
  const { datasets } = useReference();
  return (
    <>
      <Panel title="Tập dữ liệu" note="Dữ liệu từ nhà cung cấp và tệp người dùng tải lên nằm ở hai tập riêng, không bao giờ trộn lẫn.">
        <DataTable testId="datasets" rows={datasets} columns={[
          { key: "DatasetCode", label: "Tập dữ liệu" },
          { key: "SourceName", label: "Nguồn" },
          { key: "AdjustmentBasis", label: "Cơ sở giá", render: (d) => vn(d.AdjustmentBasis) },
          { key: "Observations", label: "Quan sát", numeric: true },
          { key: "Instruments", label: "Số mã", numeric: true },
          { key: "Sessions", label: "Số phiên", numeric: true },
          { key: "FirstDate", label: "Từ", render: (d) => day(d.FirstDate) },
          { key: "LastDate", label: "Đến", render: (d) => day(d.LastDate) },
          { key: "LastLoadedAt", label: "Nạp lần cuối", render: (d) => when(d.LastLoadedAt) },
        ]} />
      </Panel>
      {datasets.map((d) => (
        <Panel key={d.DatasetId} title={d.DatasetCode}>
          <p>{d.Description}</p>
          <dl className="facts facts-wide">
            <dt>Đơn vị giá</dt><dd>{d.PriceUnit}</dd>
            <dt>Phạm vi sử dụng</dt><dd>{d.UsageNote}</dd>
          </dl>
        </Panel>
      ))}
      <Technical><p>View <code>dbo.vw_DatasetSummary</code> trên <code>dbo.Dataset</code>, <code>dbo.DataSource</code>, <code>dbo.DailyPrice</code> và <code>ops.ImportBatch</code>.</p></Technical>
    </>
  );
}

/* ------------------------------------------------------------ import */
interface Preview {
  token: string; file_name: string; sha256: string; total: number; already_imported_batch: number | null;
  counts: { INSERT: number; DUPLICATE: number; FLAG: number; REJECT: number };
  rows: Record<string, unknown>[];
}
interface Batch { BatchId: number; Status: string; RowsReceived: number; RowsAccepted: number; RowsDuplicate: number; RowsFlagged: number; RowsRejected: number; FailureReason: string | null }

function Import() {
  const { datasets, reload } = useReference();
  const target = datasets.find((d) => d.SourceKind === "USER_UPLOAD");
  const [file, setFile] = useState<File | null>(null);
  const [onReject, setOnReject] = useState("ABORT");
  const preview = useAction(async (chosen: File) => {
    const form = new FormData();
    form.set("dataset_id", String(target!.DatasetId));
    form.set("file", chosen);
    return postForm<Preview>("/api/data/import/preview", form);
  });
  const confirm = useAction(async (token: string) => {
    const batch = await postJson<Batch>("/api/data/import/confirm", { token, on_reject: onReject });
    reload();
    return batch;
  });
  const template = useAction((format: string) => download(`/api/data/template${qs({ format })}`));
  if (!target) return <Empty>Không có tập dữ liệu nào nhận tệp tải lên.</Empty>;
  const p = preview.result;
  return (
    <>
      <Panel title="1. Chọn tệp" note={`Dữ liệu được nạp vào ${target.DatasetCode}, đánh dấu chưa kiểm chứng và không trộn với dữ liệu nhà cung cấp.`}>
        <p>Các cột: <code>Ticker, TradeDate (YYYY-MM-DD), Open, High, Low, Close, Volume</code>. Tệp CSV (UTF-8) hoặc XLSX, tối đa 5 MB và 50.000 dòng; dấu thập phân là dấu chấm.</p>
        <div className="toolbar">
          <button type="button" className="btn" onClick={() => template.run("csv")}>Tải tệp mẫu CSV</button>
          <button type="button" className="btn" onClick={() => template.run("xlsx")}>Tải tệp mẫu XLSX</button>
        </div>
        <form className="toolbar" onSubmit={(e: FormEvent) => { e.preventDefault(); if (file) { confirm.reset(); preview.run(file); } }}>
          <label className="field grow">Tệp
            <span className="file-pick">
              <input type="file" accept=".csv,.xlsx" data-testid="file" onChange={(e) => { setFile(e.target.files?.[0] ?? null); preview.reset(); confirm.reset(); }} />
              <span className="file-btn" aria-hidden="true">Chọn tệp…</span>
              <span className="file-name">{file ? file.name : "Chưa chọn tệp nào"}</span>
            </span>
          </label>
          <button type="submit" className="btn btn-primary" disabled={!file || preview.busy}>{preview.busy ? "Đang kiểm tra…" : "Xem trước"}</button>
        </form>
        {preview.error && <ErrorBox error={preview.error} />}
      </Panel>
      {p && (
        <Panel title="2. Kiểm tra trước khi nạp" testId="preview" note={`${p.file_name} · SHA-256 ${p.sha256.slice(0, 16)}… · chưa ghi dòng nào vào cơ sở dữ liệu`}>
          <div className="stats">
            <Stat id="rows" label="Số dòng trong tệp" value={int(p.total)} />
            <Stat id="new" label="Dòng mới" value={int(p.counts.INSERT)} />
            <Stat id="duplicate" label="Trùng lặp (bỏ qua)" value={int(p.counts.DUPLICATE)} />
            <Stat id="rejected" label="Bị từ chối" value={int(p.counts.REJECT)} />
          </div>
          {p.already_imported_batch !== null && <div className="alert alert-error" role="alert"><strong>Đúng tệp này đã được nạp (lô {p.already_imported_batch}). Nếu xác nhận sẽ bị từ chối.</strong></div>}
          <ResultGrid testId="preview-rows" size={15} translate
            columns={["RowNumber", "Disposition", "ReasonCode", "TradeDate", "OpenPrice", "HighPrice", "LowPrice", "ClosePrice", "Volume", "RawRecord"]} rows={p.rows} />
          {confirm.result === null && (
            <div className="toolbar">
              <label className="field">Nếu có dòng bị từ chối
                <select value={onReject} onChange={(e) => setOnReject(e.target.value)} aria-label="Nếu có dòng bị từ chối">
                  <option value="ABORT">Hủy: không nạp dòng nào</option>
                  <option value="SKIP">Bỏ qua: chỉ nạp dòng hợp lệ</option>
                </select>
              </label>
              <button type="button" className="btn btn-primary" disabled={confirm.busy} onClick={() => confirm.run(p.token)}>{confirm.busy ? "Đang nạp…" : "Xác nhận nạp"}</button>
            </div>
          )}
          {confirm.error && <ErrorBox error={confirm.error} />}
          {confirm.result && (
            <div className={`alert ${confirm.result.Status === "LOADED" ? "alert-ok" : "alert-error"}`} role="status" data-testid="import-result">
              <strong>Lô {confirm.result.BatchId}: {confirm.result.Status === "LOADED"
                ? `đã nạp ${int(confirm.result.RowsAccepted)} dòng, bỏ qua ${int(confirm.result.RowsDuplicate)} dòng trùng, từ chối ${int(confirm.result.RowsRejected)} dòng.`
                : confirm.result.FailureReason}</strong>
              <small><a href="#/data/history">Mở lịch sử nhập</a></small>
            </div>
          )}
        </Panel>
      )}
      <Technical>
        <p>Dòng được đưa vào bảng tạm <code>stg.PriceImport</code>. Hàm <code>dbo.fn_ClassifyImport</code> áp dụng mọi quy tắc cho bản xem trước, và thủ tục
          <code> dbo.usp_ImportDailyPrices</code> dùng lại đúng hàm đó trong một giao dịch có khóa ứng dụng theo tập dữ liệu.
          Tệp được nhận diện bằng mã băm SHA-256 nên không thể nạp hai lần.</p>
      </Technical>
    </>
  );
}

/* ------------------------------------------------------------ import history */
interface Ledger { BatchId: number; DatasetCode: string; Channel: string; SourceLabel: string; Status: string; RowsReceived: number; RowsAccepted: number; RowsDuplicate: number; RowsFlagged: number; RowsRejected: number; StoredRows: number; CreatedAt: string }

function History() {
  const data = useApi<{ rows: Ledger[] }>("/api/data/imports");
  const [batch, setBatch] = useState<number | null>(null);
  const rejects = useApi<{ rows: Record<string, unknown>[] }>(batch === null ? null : `/api/data/imports/${batch}/rejects`);
  return (
    <>
      <Panel title="Sổ nhập liệu" note="Mọi lần nạp, kể cả lần bị từ chối. Với lô đã nạp: Nhận = Đã nạp + Trùng + Chờ duyệt + Từ chối.">
        <Async res={data}>{(d) => (
          <DataTable testId="ledger" scroll rows={d.rows} empty="Chưa có lần nạp nào." selected={(r) => r.BatchId === batch} columns={[
            { key: "BatchId", label: "Lô", numeric: true },
            { key: "CreatedAt", label: "Thời điểm", render: (r) => when(r.CreatedAt) },
            { key: "DatasetCode", label: "Tập dữ liệu" },
            { key: "SourceLabel", label: "Nguồn", render: (r) => stored(r.SourceLabel) },
            { key: "Status", label: "Trạng thái", render: (r) => vn(r.Status) },
            { key: "RowsReceived", label: "Nhận", numeric: true },
            { key: "RowsAccepted", label: "Đã nạp", numeric: true },
            { key: "RowsDuplicate", label: "Trùng", numeric: true },
            { key: "RowsFlagged", label: "Chờ duyệt", numeric: true },
            { key: "RowsRejected", label: "Từ chối", numeric: true, render: (r) => (r.RowsRejected ? <button type="button" className="link" onClick={() => setBatch(r.BatchId)}>{int(r.RowsRejected)}</button> : "0") },
          ]} />
        )}</Async>
      </Panel>
      {batch !== null && (
        <Panel title={`Dòng bị từ chối của lô ${batch}`} actions={<ExportButtons url={(f) => `/api/data/imports/${batch}/rejects/export${qs({ format: f })}`} testId="export-rejects" />}>
          <Async res={rejects}>{(d) => <ResultGrid testId="rejects" translate columns={["RowNumber", "ReasonCode", "ReasonDetail", "RawRecord"]} rows={d.rows} />}</Async>
        </Panel>
      )}
      <Technical><p>View <code>dbo.vw_ImportLedger</code> và bảng <code>ops.ImportReject</code>.</p></Technical>
    </>
  );
}

/* ------------------------------------------------------------ export */
function Export() {
  const { datasets } = useReference();
  const [f, setF] = useState({ dataset_id: 1, tickers: "FPT", start: "", end: "", layout: "full" });
  const set = (patch: Partial<typeof f>) => setF((v) => ({ ...v, ...patch }));
  return (
    <Panel title="Xuất dữ liệu giá đã lưu" note="Tệp chứa đúng những dòng khớp bộ lọc trong cơ sở dữ liệu.">
      <div className="toolbar">
        <label className="field">Tập dữ liệu
          <select value={f.dataset_id} onChange={(e) => set({ dataset_id: Number(e.target.value) })}>
            {datasets.map((d) => <option key={d.DatasetId} value={d.DatasetId}>{d.DatasetCode}</option>)}
          </select>
        </label>
        <label className="field grow">Các mã (cách nhau bằng dấu phẩy, để trống = tất cả)<input value={f.tickers} onChange={(e) => set({ tickers: e.target.value })} aria-label="Các mã" /></label>
        <label className="field">Từ ngày <input type="date" value={f.start} onChange={(e) => set({ start: e.target.value })} /></label>
        <label className="field">Đến ngày <input type="date" value={f.end} onChange={(e) => set({ end: e.target.value })} /></label>
        <label className="field">Định dạng cột
          <select value={f.layout} onChange={(e) => set({ layout: e.target.value })}>
            <option value="full">Đầy đủ kèm nguồn</option>
            <option value="import">Đúng mẫu nhập</option>
          </select>
        </label>
      </div>
      <ExportButtons url={(format) => `/api/data/export${qs({ ...f, format })}`} testId="export-prices" />
      <p className="note">Danh mục, lịch sử giá, kết quả truy vấn, view và bảng cũng xuất được ngay tại trang của chúng.
        Ô chữ mà bảng tính có thể hiểu là công thức được thêm dấu nháy đơn phía trước.</p>
      <Technical><p>Truy vấn JOIN có tham số trên <code>dbo.DailyPrice</code>, <code>dbo.Instrument</code>, <code>dbo.Exchange</code>, <code>dbo.Dataset</code> và <code>dbo.DataSource</code>.</p></Technical>
    </Panel>
  );
}

/* ------------------------------------------------------------ synchronization */
interface SyncState {
  schedule: { IsEnabled: boolean; IntervalMinutes: number; HistoryStartDate: string };
  worker: { Status: string; LastSeenAt: string; Note: string | null } | null;
  running: boolean; progress: { done: number; total: number; ticker: string } | null; jobs: SyncJob[];
  freshness: { LastSession: string | null; LastSuccessAt: string | null };
}

function Sync() {
  const data = useApi<SyncState>("/api/sync");
  const [state, setState] = useState<SyncState | null>(null);
  const [job, setJob] = useState<number | null>(null);
  const [interval, setIntervalValue] = useState("");
  const items = useApi<{ items: Record<string, unknown>[] }>(job === null ? null : `/api/sync/jobs/${job}`);
  const { reload } = useReference();
  const start = useAction(async (mode: string) => { await postJson("/api/sync/run", { mode }); data.refresh(); });
  const save = useAction(async (enabled: boolean, minutes: number) => { await postJson("/api/sync/schedule", { enabled, interval_minutes: minutes }); data.refresh(); });
  const check = useAction(() => postJson<{ rows: Record<string, unknown>[] }>("/api/sync/cross-check", {}));
  const refresh = data.refresh;
  useEffect(() => { if (data.status === "success") setState(data.data); }, [data.status, data.data]);
  const running = state?.running ?? false;
  useEffect(() => {
    const timer = window.setInterval(refresh, running ? 1500 : 15_000);
    return () => window.clearInterval(timer);
  }, [running, refresh]);
  const [wasRunning, setWasRunning] = useState(false);
  useEffect(() => {
    if (wasRunning && !running) reload();
    setWasRunning(running);
  }, [running, wasRunning, reload]);
  if (data.status === "error" && !state) return <ErrorBox error={data.error} />;
  if (!state) return <p className="state">Đang tải…</p>;
  const latest = state.jobs[0];
  const minutes = Number(interval || state.schedule.IntervalMinutes);
  return (
    <>
      <div className="stats">
        <Stat id="last-session" label="Phiên mới nhất đã lưu" value={day(state.freshness.LastSession)} hint="dữ liệu cuối ngày; giá hôm nay được lưu sau 15:15" />
        <Stat id="last-success" label="Lần chạy thành công gần nhất" value={when(state.freshness.LastSuccessAt)} />
        <Stat id="job-status" label="Lần chạy gần nhất" value={vn(latest?.Status)} hint={latest ? `${vn(latest.Mode).toLowerCase()}, ${int(latest.RowsInserted)} dòng mới` : undefined} />
        <Stat id="worker" label="Tiến trình tự động" value={vn(state.worker?.Status)} hint={state.worker?.Note ? stored(state.worker.Note) : undefined} />
      </div>
      <Panel title="Chạy ngay" note="Chỉ tải phần còn thiếu, cộng vài phiên gần nhất để phát hiện giá bị điều chỉnh. Chạy hai lần không tạo dòng trùng.">
        <div className="toolbar">
          <button type="button" className="btn btn-primary" disabled={start.busy || running} onClick={() => start.run("MANUAL")}>Đồng bộ ngay</button>
          <button type="button" className="btn" disabled={start.busy || running} onClick={() => start.run("BACKFILL")}>Rà soát toàn bộ lịch sử</button>
          {running && <span role="status" className="note" data-testid="sync-progress">
            Đang chạy{state.progress ? `: ${state.progress.done}/${state.progress.total} ${state.progress.ticker}` : "…"}</span>}
        </div>
        {start.error && <ErrorBox error={start.error} />}
      </Panel>
      <Panel title="Đồng bộ tự động">
        <form className="toolbar" onSubmit={(e) => { e.preventDefault(); save.run(true, minutes); }}>
          <span>{state.schedule.IsEnabled ? "Đang bật" : "Đang tắt"}, lịch sử từ {day(state.schedule.HistoryStartDate)}</span>
          <label className="field">Chu kỳ (phút, 15–1440)
            <input type="number" min={15} max={1440} value={interval || state.schedule.IntervalMinutes} onChange={(e) => setIntervalValue(e.target.value)} />
          </label>
          <button type="submit" className="btn" disabled={save.busy}>{state.schedule.IsEnabled ? "Lưu chu kỳ" : "Bật"}</button>
          {state.schedule.IsEnabled && <button type="button" className="btn" disabled={save.busy} onClick={() => save.run(false, minutes)}>Tắt</button>}
        </form>
        {save.error && <ErrorBox error={save.error} />}
      </Panel>
      <Panel title="Lịch sử đồng bộ" note="Lần chạy dừng giữa chừng được lần sau đóng lại là thất bại, nên không có lần nào treo mãi.">
        <DataTable testId="sync-jobs" scroll rows={state.jobs} selected={(r) => r.JobId === job} empty="Chưa chạy đồng bộ lần nào." columns={[
          { key: "JobId", label: "Lần", render: (r) => <button type="button" className="link" onClick={() => setJob(r.JobId)}>{r.JobId}</button> },
          { key: "StartedAt", label: "Bắt đầu", render: (r) => when(r.StartedAt) },
          { key: "Mode", label: "Chế độ", render: (r) => vn(r.Mode) },
          { key: "Status", label: "Trạng thái", render: (r) => vn(r.Status) },
          { key: "Seconds", label: "Giây", numeric: true },
          { key: "RowsFetched", label: "Tải về", numeric: true },
          { key: "RowsInserted", label: "Mới", numeric: true },
          { key: "RowsFlagged", label: "Chờ duyệt", numeric: true },
          { key: "FailedInstruments", label: "Mã lỗi", numeric: true },
          { key: "ErrorMessage", label: "Thông báo" },
        ]} />
      </Panel>
      {job !== null && (
        <Panel title={`Lần ${job}: kết quả từng mã`}>
          <Async res={items}>{(d) => <ResultGrid testId="sync-items" size={15} translate
            columns={["Ticker", "Status", "RowsFetched", "RowsInserted", "RowsFlagged", "RowsRejected", "LastBarDate", "ErrorMessage"]} rows={d.items} />}</Async>
        </Panel>
      )}
      <Panel title="Đối chiếu nhà cung cấp" note="So giá đóng cửa DNSE mới nhất đã lưu với giá chưa điều chỉnh của VNDIRECT. Chỉ đọc.">
        <button type="button" className="btn" disabled={check.busy} onClick={() => check.run()}>{check.busy ? "Đang đối chiếu…" : "Đối chiếu ngay"}</button>
        {check.error && <ErrorBox error={check.error} />}
        {check.result && <ResultGrid testId="cross-check" translate columns={["ticker", "stored_date", "stored_close", "vndirect_date", "vndirect_close", "status"]} rows={check.result.rows} />}
      </Panel>
      <Technical><p>Mỗi lần chạy là một dòng trong <code>ops.SyncJob</code> (mở bằng <code>ops.usp_StartSyncJob</code>, đóng bằng <code>ops.usp_FinishSyncJob</code>);
        chỉ mục duy nhất có lọc cho phép mỗi tập dữ liệu chỉ một lần đang chạy. Giá đi qua <code>dbo.usp_ImportDailyPrices</code>.</p></Technical>
    </>
  );
}

/* ------------------------------------------------------------ quality */
interface Quality {
  checks: { CheckName: string; Meaning: string; Findings: number | null }[];
  coverage: Record<string, unknown>[];
  large_moves: { Ticker: string; TradeDate: string; PreviousClose: number; ClosePrice: number; ReturnPct: number; DailyPriceLimitPct: number }[];
  revisions: { RevisionId: number; Ticker: string; TradeDate: string; OldClose: number; NewClose: number; OldVolume: number; NewVolume: number }[];
}

function Quality() {
  const { datasets } = useReference();
  const [datasetId, setDatasetId] = useState(1);
  const data = useApi<Quality>(`/api/data/quality${qs({ dataset_id: datasetId })}`);
  const [sort, setSort] = useState<Sort>({ key: "MissingSessions", desc: true });
  const [error, setError] = useState<ReturnType<typeof toApiError> | null>(null);
  async function resolve(id: number, action: string) {
    try {
      setError(null);
      await postJson(`/api/data/revisions/${id}`, { action });
      data.refresh();
    } catch (e) {
      setError(toApiError(e));
    }
  }
  return (
    <>
      <div className="toolbar">
        <label className="field">Tập dữ liệu
          <select value={datasetId} onChange={(e) => setDatasetId(Number(e.target.value))}>
            {datasets.map((d) => <option key={d.DatasetId} value={d.DatasetId}>{d.DatasetCode}</option>)}
          </select>
        </label>
      </div>
      <Async res={data}>{(d) => (
        <>
          <Panel title="Các phép kiểm tra" note="Một phát hiện là điều cần xem lại, chưa chắc là lỗi.">
            <DataTable testId="quality-checks" rows={d.checks} columns={[
              { key: "CheckName", label: "Mã kiểm tra" },
              { key: "Meaning", label: "Ý nghĩa" },
              { key: "Findings", label: "Số phát hiện", numeric: true, render: (c) => int(c.Findings ?? 0) },
            ]} />
          </Panel>
          <Panel title="Giá bị điều chỉnh đang chờ duyệt" note="Lịch sử đã lưu không bao giờ bị ghi đè khi chưa có quyết định.">
            {error && <ErrorBox error={error} />}
            <DataTable testId="revisions" rows={d.revisions} empty="Không có điều chỉnh nào đang chờ." columns={[
              { key: "Ticker", label: "Mã" }, { key: "TradeDate", label: "Ngày", render: (r) => day(r.TradeDate) },
              { key: "OldClose", label: "Giá đã lưu", numeric: true }, { key: "NewClose", label: "Giá nhà cung cấp", numeric: true },
              { key: "OldVolume", label: "KL đã lưu", numeric: true }, { key: "NewVolume", label: "KL nhà cung cấp", numeric: true },
              { key: "actions", label: "Quyết định", render: (r) => (
                <span className="actions">
                  <button type="button" className="btn btn-sm" onClick={() => resolve(r.RevisionId, "APPLIED")}>Áp dụng</button>
                  <button type="button" className="btn btn-sm" onClick={() => resolve(r.RevisionId, "DISMISSED")}>Bỏ qua</button>
                </span>
              ) },
            ]} />
          </Panel>
          <Panel title="Biến động vượt biên độ ngày" note="Với giá đã điều chỉnh, đây thường là dấu hiệu sự kiện doanh nghiệp.">
            <DataTable testId="large-moves" scroll rows={d.large_moves} empty="Không có." columns={[
              { key: "Ticker", label: "Mã", render: (r) => <a href={`#/market/instrument/${r.Ticker}`}>{r.Ticker}</a> },
              { key: "TradeDate", label: "Ngày", render: (r) => day(r.TradeDate) },
              { key: "PreviousClose", label: "Giá trước", numeric: true, render: (r) => num(r.PreviousClose) },
              { key: "ClosePrice", label: "Đóng cửa", numeric: true, render: (r) => num(r.ClosePrice) },
              { key: "ReturnPct", label: "Thay đổi", numeric: true, render: (r) => <span className={tone(r.ReturnPct)}>{pct(r.ReturnPct)}</span> },
              { key: "DailyPriceLimitPct", label: "Biên độ", numeric: true, render: (r) => `${num(r.DailyPriceLimitPct, 0)}%` },
            ]} />
          </Panel>
          <Panel title="Độ phủ so với lịch giao dịch">
            <DataTable testId="coverage" scroll rows={sortRows(d.coverage, sort)} sort={sort} onSort={setSort} empty="Tập dữ liệu này chưa có dữ liệu." columns={[
              { key: "Ticker", label: "Mã" }, { key: "ExchangeCode", label: "Sàn" },
              { key: "Observations", label: "Quan sát", numeric: true }, { key: "FirstDate", label: "Từ" }, { key: "LastDate", label: "Đến" },
              { key: "ExpectedSessions", label: "Phải có", numeric: true }, { key: "MissingSessions", label: "Còn thiếu", numeric: true },
            ]} />
          </Panel>
        </>
      )}</Async>
      <Technical><p>View <code>dbo.vw_DataQuality</code> và <code>dbo.vw_InstrumentCoverage</code>; điều chỉnh giá được xử lý bằng
        <code> ops.usp_ResolvePriceRevision</code> trong một giao dịch.</p></Technical>
    </>
  );
}

export function DataManagement({ tab }: { tab: string }) {
  const active = TABS.some((t) => t.id === tab) ? tab : "datasets";
  return (
    <>
      <Tabs base="data" tabs={TABS} active={active} />
      {active === "datasets" && <Datasets />}
      {active === "import" && <Import />}
      {active === "history" && <History />}
      {active === "export" && <Export />}
      {active === "sync" && <Sync />}
      {active === "quality" && <Quality />}
    </>
  );
}
