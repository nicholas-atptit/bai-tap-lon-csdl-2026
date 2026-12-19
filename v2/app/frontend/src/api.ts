/** Thin typed client. Adapted from the cloud project's api.ts (error contract, timeout/abort) — but with NO default host: calls are same-origin (/v1/...). */
export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public requestId: string | null,
    public extra: Record<string, unknown> = {},
  ) {
    super(message);
    this.name = "ApiError";
  }
}

const BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";
const TIMEOUT_MS = 120_000;

async function request<T>(path: string, init: RequestInit, signal?: AbortSignal): Promise<T> {
  const timeout = new AbortController();
  const timer = setTimeout(() => timeout.abort(), TIMEOUT_MS);
  signal?.addEventListener("abort", () => timeout.abort(), { once: true });
  let res: Response;
  try {
    res = await fetch(BASE + path, { ...init, signal: timeout.signal, headers: { Accept: "application/json" } });
  } catch (e) {
    if (signal?.aborted) throw e;
    throw new ApiError(0, "NETWORK", "The API could not be reached. Check that the service is running.", null);
  } finally {
    clearTimeout(timer);
  }
  let body: unknown = null;
  try {
    body = await res.json();
  } catch {
    /* non-JSON body */
  }
  if (!res.ok) {
    const b = (body ?? {}) as Record<string, unknown>;
    const { detail, code, request_id, ...extra } = b;
    throw new ApiError(
      res.status,
      typeof code === "string" ? code : "HTTP_ERROR",
      typeof detail === "string" ? detail : `HTTP ${res.status}`,
      typeof request_id === "string" ? request_id : res.headers.get("x-request-id"),
      extra,
    );
  }
  return body as T;
}

export const getJson = <T,>(path: string, signal?: AbortSignal) => request<T>(path, { method: "GET" }, signal);
export const postForm = <T,>(path: string, form: FormData) => request<T>(path, { method: "POST", body: form });
export const postJson = <T,>(path: string, payload: unknown, signal?: AbortSignal) =>
  request<T>(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) }, signal);

/** Trigger a browser download from a JSON POST (CSV / XLSX / JSON export). */
export async function downloadExport(path: string, payload: unknown): Promise<void> {
  const res = await fetch(BASE + path, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "*/*" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    let detail = `Export failed (HTTP ${res.status})`;
    try {
      const b = (await res.json()) as { detail?: string; code?: string };
      detail = b.detail ?? detail;
    } catch {
      /* keep default */
    }
    throw new ApiError(res.status, "EXPORT_FAILED", detail, res.headers.get("x-request-id"));
  }
  const blob = await res.blob();
  const cd = res.headers.get("content-disposition") ?? "";
  const m = /filename="([^"]+)"/.exec(cd);
  const name = m ? m[1] : "marketlab_export";
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}

/** Query string without undefined/null/empty values. */
export function qs(params: Record<string, string | number | boolean | null | undefined>): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "" && v !== false) p.set(k, String(v));
  const s = p.toString();
  return s ? `?${s}` : "";
}
