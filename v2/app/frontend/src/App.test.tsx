import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";

const dataset = (id: number, code: string) => ({
  DatasetId: id, DatasetCode: code, MarketCode: "DEMO", CurrencyCode: "VND", DataKind: "SYNTHETIC", PriceBasis: "SOURCE_CLOSE", PriceUnit: "x", AdjustmentBasis: "UNADJUSTED",
  RightsStatus: "SYNTHETIC_OWN", ObservedThrough: "2025-02-19", UniverseIndexId: null, PriceRows: 280, StocksWithPrices: 8, TradingDays: 42, FirstTradingDay: "2025-01-02",
  LastTradingDay: "2025-02-28", ModelRuns: 2, ImportBatches: 1,
});
const overview = { Datasets: 3, Stocks: 8, PriceRows: 534, TradingDays: 126, ModelRuns: 4, Predictions: 482, ImportBatches: 2, OpenImportBatches: 0, FailedImportBatches: 0, RejectedRows: 0, LastPriceDate: "2025-02-19" };
const sqlmap = { items: [{ id: "overview", screen: "Tong quan", method: "GET", path: "/v1/overview", role: "reader", objects: ["api.vw_Overview"], core: [], what: "x" }] };

let routes: Record<string, () => Response>;
beforeEach(() => {
  routes = {
    "/v1/datasets": () => Response.json({ items: [dataset(1, "SYNTHETIC_DEMO_V1"), dataset(2, "SYNTHETIC_DEMO_V2_ALT")] }),
    "/v1/overview": () => Response.json(overview),
    "/v1/meta/sql-map": () => Response.json(sqlmap),
  };
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const path = String(input).split("?")[0];
    const h = routes[path];
    return h ? h() : Response.json({ detail: "không có route giả", code: "NOT_FOUND", request_id: "t" }, { status: 404 });
  });
  window.location.hash = "";
});
afterEach(() => vi.restoreAllMocks());

describe("App", () => {
  it("shows exactly the numbers the API returned (nothing hard-coded) and the SQL object behind the screen", async () => {
    render(<App />);
    expect(await screen.findByTestId("kpi-PriceRows")).toHaveTextContent("534");
    expect(screen.getByTestId("kpi-Predictions")).toHaveTextContent("482");
    expect(screen.getByTestId("kpi-LastPriceDate")).toHaveTextContent("2025-02-19");
    expect(await screen.findByTestId("sql-source-overview")).toHaveTextContent("api.vw_Overview");
  });
  it("renders another API value when the API says otherwise (guards against hard-coded KPIs)", async () => {
    routes["/v1/overview"] = () => Response.json({ ...overview, PriceRows: 777, LastPriceDate: null });
    render(<App />);
    expect(await screen.findByTestId("kpi-PriceRows")).toHaveTextContent("777");
    expect(screen.getByTestId("kpi-LastPriceDate")).toHaveTextContent("—");
  });
  it("shows the standard error body (code, message, request id) when the API fails", async () => {
    routes["/v1/overview"] = () => Response.json({ detail: "Loi co so du lieu.", code: "DATABASE_ERROR", request_id: "req-42" }, { status: 500 });
    render(<App />);
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("DATABASE_ERROR");
    expect(alert).toHaveTextContent("req-42");
  });
  it("navigates by hash and passes the selected dataset in the request", async () => {
    const seen: string[] = [];
    routes["/v1/datasets/2/stocks"] = () => Response.json({ total: 0, limit: 10, offset: 0, items: [] });
    routes["/v1/datasets/1/stocks"] = () => Response.json({ total: 0, limit: 10, offset: 0, items: [] });
    const f = globalThis.fetch as unknown as ReturnType<typeof vi.fn>;
    f.mockImplementation(async (input: RequestInfo | URL) => {
      seen.push(String(input));
      const h = routes[String(input).split("?")[0]];
      return h ? h() : Response.json({}, { status: 404 });
    });
    window.location.hash = "#/stocks";
    render(<App />);
    const user = userEvent.setup();
    await waitFor(() => expect(seen.some((u) => u.startsWith("/v1/datasets/1/stocks?"))).toBe(true));
    await user.selectOptions(screen.getByLabelText("Dataset"), "2");
    await waitFor(() => expect(seen.some((u) => u.startsWith("/v1/datasets/2/stocks?"))).toBe(true));
    expect(screen.getByRole("link", { name: "Danh mục cổ phiếu" })).toHaveAttribute("aria-current", "page");
  });
  it("import form posts multipart to /v1/imports and shows the server-computed ledger result", async () => {
    const calls: { url: string; body: FormData }[] = [];
    const f = globalThis.fetch as unknown as ReturnType<typeof vi.fn>;
    f.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (init?.method === "POST") {
        calls.push({ url, body: init.body as FormData });
        return Response.json({ label: "p.csv", batch: { batch_id: 9, status: "CLOSED", rows_received: 6, rows_accepted: 6, rows_already_present: 0, rows_rejected: 0, sha256: "a".repeat(64), failure_reason: null } }, { status: 201 });
      }
      const h = routes[url.split("?")[0]];
      return h ? h() : Response.json({}, { status: 404 });
    });
    window.location.hash = "#/data";
    render(<App />);
    const user = userEvent.setup();
    const form = await screen.findByRole("form", { name: "Nhập CSV" });
    await user.upload(within(form).getByLabelText(/Tệp CSV/), new File(["Ticker,TradeDate\n"], "p.csv", { type: "text/csv" }));
    await user.click(within(form).getByLabelText(/SKIP/));
    await user.click(within(form).getByRole("button", { name: "Nhập" }));
    expect(await screen.findByTestId("import-accepted")).toHaveTextContent("6");
    expect(calls).toHaveLength(1);
    expect(calls[0].url).toBe("/v1/imports");
    expect(calls[0].body.get("dataset_id")).toBe("1");
    expect(calls[0].body.get("on_reject")).toBe("SKIP");
    expect((calls[0].body.get("file") as File).name).toBe("p.csv");
  });
  it("shows the SQL error and the failed batch when an ABORT import is refused", async () => {
    const f = globalThis.fetch as unknown as ReturnType<typeof vi.fn>;
    f.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "POST")
        return Response.json({ detail: "Nhập bị hủy (ABORT): 3 dòng bị từ chối.", code: "SQL_51053", request_id: "r9", batch: { batch_id: 11, status: "FAILED" } }, { status: 422 });
      const h = routes[String(input).split("?")[0]];
      return h ? h() : Response.json({}, { status: 404 });
    });
    window.location.hash = "#/data";
    render(<App />);
    const user = userEvent.setup();
    await user.upload(await screen.findByLabelText(/Tệp CSV/), new File(["x"], "bad.csv", { type: "text/csv" }));
    await user.click(screen.getByRole("button", { name: "Nhập" }));
    const box = await screen.findByTestId("import-error");
    expect(box).toHaveTextContent("SQL_51053");
    expect(box).toHaveTextContent("#11");
  });
});

it("distinguishes an empty catalogue from a pending request", async () => {
  vi.mocked(globalThis.fetch).mockResolvedValue(Response.json({ items: [] }));
  render(<App />);
  expect(await screen.findByText("Chưa có dataset trong SQL Server.")).toBeVisible();
  expect(screen.queryByText(/Đang tải danh sách/)).toBeNull();
});
