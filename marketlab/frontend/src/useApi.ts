import { useCallback, useEffect, useState } from "react";
import { ApiError, getJson } from "./api";

export type Resource<T> =
  | { status: "idle" | "loading"; path: string | null; data?: undefined; error?: undefined }
  | { status: "success"; path: string; data: T; error?: undefined }
  | { status: "error"; path: string; data?: undefined; error: ApiError };

/** GET `path` (null = do nothing). Re-fetches when the path changes or refresh() is called; stale responses are aborted. */
export function useApi<T>(path: string | null) {
  const [state, setState] = useState<Resource<T>>({ status: "idle", path });
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    if (!path) {
      setState({ status: "idle", path });
      return;
    }
    const controller = new AbortController();
    // A refresh of the same path keeps the current data on screen, so nothing below is unmounted.
    setState((previous) => (previous.status === "success" && previous.path === path ? previous : { status: "loading", path }));
    getJson<T>(path, controller.signal).then(
      (data) => !controller.signal.aborted && setState({ status: "success", path, data }),
      (error) => !controller.signal.aborted && setState({ status: "error", path, error: error instanceof ApiError ? error : new ApiError(0, "UNKNOWN", String(error), null) }),
    );
    return () => controller.abort();
  }, [path, revision]);
  const refresh = useCallback(() => setRevision((n) => n + 1), []);
  // never show the previous path's data under a new path
  return { ...(state.path === path ? state : ({ status: "loading", path } as Resource<T>)), refresh };
}
