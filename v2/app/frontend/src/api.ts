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
const TIMEOUT_MS = 30_000;

async function request<T>(path: string, init: RequestInit, signal?: AbortSignal): Promise<T> {
  const timeout = new AbortController();
  const timer = setTimeout(() => timeout.abort(), TIMEOUT_MS);
  signal?.addEventListener("abort", () => timeout.abort(), { once: true });
  let res: Response;
  try {
    res = await fetch(BASE + path, { ...init, signal: timeout.signal, headers: { Accept: "application/json" } });
  } catch (e) {
    if (signal?.aborted) throw e;
    throw new ApiError(0, "NETWORK", "Không kết nối được tới API.", null);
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

/** Query string without undefined/null/empty values. */
export function qs(params: Record<string, string | number | boolean | null | undefined>): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "" && v !== false) p.set(k, String(v));
  const s = p.toString();
  return s ? `?${s}` : "";
}
