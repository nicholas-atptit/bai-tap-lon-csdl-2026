import type { ReactNode } from "react";
import { useApi, type Resource } from "./useApi";
import type { SqlMapEntry } from "./types";

/** Formatting. null/undefined is ALWAYS a dash — a missing value is never rendered as 0. */
export const DASH = "—";
export function num(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || Number.isNaN(v)) return DASH;
  return new Intl.NumberFormat("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(v);
}
export function int(v: number | null | undefined): string {
  if (v === null || v === undefined) return DASH;
  return new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 }).format(v);
}
export const pct = (v: number | null | undefined, digits = 2) => (v === null || v === undefined ? DASH : `${num(v, digits)}%`);
export const text = (v: string | null | undefined) => (v === null || v === undefined || v === "" ? DASH : v);
export const flag = (v: boolean | null | undefined) => (v === null || v === undefined ? DASH : v ? "Có" : "Không");

export function Card({ title, children, actions }: { title?: string; children: ReactNode; actions?: ReactNode }) {
  return (
    <section className="card">
      {(title || actions) && (
        <header className="card-head">
          {title && <h2>{title}</h2>}
          {actions}
        </header>
      )}
      {children}
    </section>
  );
}

export function Kpi({ id, label, value, hint }: { id: string; label: string; value: string; hint?: string }) {
  return (
    <div className="kpi">
      <span className="kpi-label">{label}</span>
      <strong data-testid={`kpi-${id}`}>{value}</strong>
      {hint && <small>{hint}</small>}
    </div>
  );
}

export function ErrorBox({ error }: { error: { status: number; code: string; message: string; requestId: string | null } }) {
  return (
    <div role="alert" className="error-box">
      <strong>Lỗi {error.status || ""} · {error.code}</strong>
      <p>{error.message}</p>
      {error.requestId && <small>Mã yêu cầu: {error.requestId}</small>}
    </div>
  );
}

/** Renders loading / error / content for a useApi resource. */
export function Async<T>({ res, children }: { res: Resource<T>; children: (data: T) => ReactNode }) {
  if (res.status === "error") return <ErrorBox error={res.error} />;
  if (res.status !== "success") return <p className="muted" aria-busy="true">Đang tải từ SQL Server…</p>;
  return <>{children(res.data)}</>;
}

export function Table({ head, children, caption, testId }: { head: string[]; children: ReactNode; caption?: string; testId?: string }) {
  return (
    <div className="table-wrap">
      <table data-testid={testId}>
        {caption && <caption>{caption}</caption>}
        <thead>
          <tr>{head.map((h) => <th key={h} scope="col">{h}</th>)}</tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}

export function Pager({ total, limit, offset, onChange }: { total: number; limit: number; offset: number; onChange: (offset: number) => void }) {
  const from = total === 0 ? 0 : offset + 1;
  const to = Math.min(total, offset + limit);
  return (
    <nav className="pager" aria-label="Phân trang">
      <button type="button" disabled={offset <= 0} onClick={() => onChange(Math.max(0, offset - limit))}>‹ Trước</button>
      <span data-testid="pager-range">{from}–{to} / {total}</span>
      <button type="button" disabled={offset + limit >= total} onClick={() => onChange(offset + limit)}>Sau ›</button>
    </nav>
  );
}

/** "Which SQL object produced this screen?" — read from the live registry, so the defence answer cannot drift from the code. */
export function SqlSource({ ids }: { ids: string[] }) {
  const map = useApi<{ items: SqlMapEntry[] }>("/v1/meta/sql-map");
  if (map.status !== "success") return null;
  const rows = map.data.items.filter((e) => ids.includes(e.id));
  return (
    <aside className="sql-source" aria-label="Đối tượng SQL của màn hình này">
      <strong>Nguồn SQL</strong>
      {rows.map((e) => (
        <p key={e.id} data-testid={`sql-source-${e.id}`}>
          <code>{e.method} {e.path}</code> → {e.objects.map((o) => <code key={o}>{o}</code>)}
          <span className="muted"> · vai trò DB: {e.role}</span>
        </p>
      ))}
    </aside>
  );
}

export const statusClass = (s: string) => `pill pill-${s.toLowerCase().replace(/[^a-z]/g, "")}`;
