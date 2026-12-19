/** Same-origin client for /api. Every error carries the server's message and request id. */
export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public requestId: string | null = null) {
    super(message);
    this.name = "ApiError";
  }
}

const TIMEOUT_MS = 120_000;

async function send(path: string, init: RequestInit, signal?: AbortSignal): Promise<Response> {
  const timeout = new AbortController();
  const timer = setTimeout(() => timeout.abort(), TIMEOUT_MS);
  signal?.addEventListener("abort", () => timeout.abort(), { once: true });
  let res: Response;
  try {
    res = await fetch(path, { ...init, signal: timeout.signal, headers: { Accept: "application/json", ...init.headers } });
  } catch (e) {
    if (signal?.aborted) throw e;
    throw new ApiError(0, "NETWORK", "Không kết nối được dịch vụ ứng dụng. Hãy kiểm tra ứng dụng còn đang chạy.");
  } finally {
    clearTimeout(timer);
  }
  if (!res.ok) {
    const body = (await res.json().catch(() => ({}))) as { detail?: string; code?: string; request_id?: string };
    throw new ApiError(res.status, body.code ?? "HTTP_ERROR", body.detail ?? `HTTP ${res.status}`, body.request_id ?? null);
  }
  return res;
}

const jsonInit = (payload: unknown): RequestInit => ({
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
});

export const getJson = async <T,>(path: string, signal?: AbortSignal) => (await send(path, { method: "GET" }, signal)).json() as Promise<T>;
export const postJson = async <T,>(path: string, payload: unknown) => (await send(path, jsonInit(payload))).json() as Promise<T>;
export const postForm = async <T,>(path: string, form: FormData) => (await send(path, { method: "POST", body: form })).json() as Promise<T>;

/** Download a file produced by the API (GET, or POST when a payload is given). Returns the exported row count. */
export async function download(path: string, payload?: unknown): Promise<number | null> {
  const res = await send(path, payload === undefined ? { method: "GET" } : jsonInit(payload));
  const blob = await res.blob();
  const name = /filename="([^"]+)"/.exec(res.headers.get("content-disposition") ?? "")?.[1] ?? "marketlab_export";
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
  const rows = res.headers.get("x-row-count");
  return rows === null ? null : Number(rows);
}

/** Query string without empty values. */
export function qs(params: Record<string, string | number | boolean | null | undefined>): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "" && v !== false) p.set(k, String(v));
  const s = p.toString();
  return s ? `?${s}` : "";
}
