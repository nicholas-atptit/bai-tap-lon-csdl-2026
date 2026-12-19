import { useState, type ReactNode } from "react";
import { ApiError, downloadExport } from "./api";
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
export const flag = (v: boolean | null | undefined) => (v === null || v === undefined ? DASH : v ? "Yes" : "No");
/** Compact timestamp: "2026-12-19T03:30:54" -> "2026-12-19 03:30". Missing value stays a dash. */
export function stamp(v: string | null | undefined): string {
  if (!v) return DASH;
  return v.replace("T", " ").slice(0, 16);
}

export function Card({ title, children, actions, subtitle }: { title?: string; children: ReactNode; actions?: ReactNode; subtitle?: string }) {
  return (
    <section className="card">
      {(title || actions) && (
        <header className="card-head">
          <div>
            {title && <h2>{title}</h2>}
            {subtitle && <p className="card-sub">{subtitle}</p>}
          </div>
          {actions && <div className="card-actions">{actions}</div>}
        </header>
      )}
      {children}
    </section>
  );
}

export function Kpi({ id, label, value, hint, tone }: { id: string; label: string; value: string; hint?: string; tone?: "up" | "down" | "flat" }) {
  return (
    <div className={`kpi${tone ? ` kpi-${tone}` : ""}`}>
      <span className="kpi-label">{label}</span>
      <strong data-testid={`kpi-${id}`}>{value}</strong>
      {hint && <small>{hint}</small>}
    </div>
  );
}

export function ErrorBox({ error }: { error: { status: number; code: string; message: string; requestId: string | null } }) {
  return (
    <div role="alert" className="error-box">
      <strong>Error {error.status || ""} · {error.code}</strong>
      <p>{error.message}</p>
      {error.requestId && <small>Request ID: {error.requestId}</small>}
    </div>
  );
}

/** Renders loading / error / content for a useApi resource. */
export function Async<T>({ res, children }: { res: Resource<T>; children: (data: T) => ReactNode }) {
  if (res.status === "error") return <ErrorBox error={res.error} />;
  if (res.status !== "success") return <p className="muted" aria-busy="true">Loading from SQL Server…</p>;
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
  const page = Math.floor(offset / limit) + 1;
  const pages = Math.max(1, Math.ceil(total / limit));
  return (
    <nav className="pager" aria-label="Pagination">
      <button type="button" className="btn btn-ghost" disabled={offset <= 0} onClick={() => onChange(Math.max(0, offset - limit))}>‹ Previous</button>
      <span data-testid="pager-range">{from}–{to} / {total}</span>
      <span className="muted pager-page">page {page} of {pages}</span>
      <button type="button" className="btn btn-ghost" disabled={offset + limit >= total} onClick={() => onChange(offset + limit)}>Next ›</button>
    </nav>
  );
}

/** "Which SQL object produced this screen?" — read from the live registry, so the defence answer cannot drift from the code. */
export function SqlSource({ ids }: { ids: string[] }) {
  const map = useApi<{ items: SqlMapEntry[] }>("/v1/meta/sql-map");
  if (map.status !== "success") return null;
  const rows = map.data.items.filter((e) => ids.includes(e.id));
  if (!rows.length) return null;
  return (
    <aside className="sql-source" aria-label="SQL objects behind this screen">
      <strong>SQL provenance</strong>
      {rows.map((e) => (
        <p key={e.id} data-testid={`sql-source-${e.id}`}>
          <code>{e.method} {e.path}</code> → {e.objects.map((o) => <code key={o}>{o}</code>)}
          <span className="muted"> · database role: {e.role}</span>
        </p>
      ))}
    </aside>
  );
}

export const statusClass = (s: string) => `pill pill-${s.toLowerCase().replace(/[^a-z]/g, "")}`;

/** Export menu for query results, view previews and table pages (CSV / XLSX / JSON from the API). */
export function ExportMenu({ payload, testId }: { payload: Record<string, unknown>; testId?: string }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [done, setDone] = useState<string | null>(null);
  async function run(format: string) {
    setBusy(true);
    setError(null);
    setDone(null);
    try {
      await downloadExport("/v1/workstation/export", { ...payload, format });
      setDone(format.toUpperCase());
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, "EXPORT_FAILED", String(e), null));
    } finally {
      setBusy(false);
    }
  }
  return (
    <span className="export-menu" data-testid={testId}>
      <span className="muted">Export</span>
      {(["csv", "xlsx", "json"] as const).map((f) => (
        <button key={f} type="button" className="btn btn-ghost btn-sm" disabled={busy} onClick={() => run(f)} data-testid={`export-${f}`}>
          {f.toUpperCase()}
        </button>
      ))}
      {done && <span className="ok-text" role="status">Downloaded {done}</span>}
      {error && <span className="error-text" role="alert">{error.code}: {error.message}</span>}
    </span>
  );
}

/** Generic read-only result grid for SQL result sets whose columns come from the server. */
export function ResultGrid({ columns, rows, testId }: { columns: string[]; rows: Record<string, unknown>[]; testId?: string }) {
  if (!rows.length) return <p className="muted">The query returned no rows.</p>;
  return (
    <div className="table-wrap">
      <table data-testid={testId}>
        <thead>
          <tr>{columns.map((c) => <th key={c} scope="col">{c}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>
              {columns.map((c) => {
                const v = row[c];
                const s = v === null || v === undefined ? DASH : typeof v === "boolean" ? (v ? "Yes" : "No") : String(v);
                return <td key={c} className={typeof v === "number" ? "r" : undefined} data-col={c}>{s}</td>;
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
