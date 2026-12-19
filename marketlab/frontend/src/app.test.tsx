import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, getJson, qs } from "./api";
import { App, readHash } from "./App";
import { DASH, num, pct, sortRows, when } from "./components";

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });

afterEach(() => {
  vi.unstubAllGlobals();
  window.location.hash = "";
});

describe("formatting", () => {
  it("shows a missing value as a dash, never as zero", () => {
    expect([num(null), num(undefined), pct(null), when(null)]).toEqual([DASH, DASH, DASH, DASH]);
    expect(num(1234.5)).toBe("1.234,50");
    expect(pct(2)).toBe("+2,00%");
  });
  it("sorts numbers numerically and keeps missing values last", () => {
    const rows = [{ v: 2 }, { v: null }, { v: 10 }];
    expect(sortRows(rows, { key: "v", desc: false }).map((r) => r.v)).toEqual([2, 10, null]);
    expect(sortRows(rows, { key: "v", desc: true }).map((r) => r.v)).toEqual([10, 2, null]);
  });
  it("leaves empty parameters out of the query string", () => {
    expect(qs({ a: "", b: null, c: undefined, d: false, e: 0, f: "x y" })).toBe("?e=0&f=x+y");
  });
});

describe("api errors", () => {
  it("carries the server message and request id", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json({ detail: "Không tìm thấy mã chứng khoán.", code: "SQL_51010", request_id: "abc" }, 404)));
    await expect(getJson("/api/x")).rejects.toMatchObject({ status: 404, code: "SQL_51010", message: "Không tìm thấy mã chứng khoán.", requestId: "abc" });
  });
  it("explains an unreachable service", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("failed"); }));
    await expect(getJson("/api/x")).rejects.toBeInstanceOf(ApiError);
  });
});

describe("application shell", () => {
  it("parses the address and falls back to the overview", () => {
    window.location.hash = "#/market/instrument/FPT";
    expect(readHash()).toEqual({ module: "market", tab: "instrument", arg: "FPT" });
    window.location.hash = "#/nothing";
    expect(readHash().module).toBe("overview");
  });
  it("offers exactly the five modules and reports a database that cannot be reached", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json({ detail: "Không kết nối được tới SQL Server.", code: "DATABASE_UNAVAILABLE" }, 503)));
    render(<App />);
    const links = screen.getByRole("navigation", { name: "Phân hệ" }).querySelectorAll("a");
    expect([...links].map((a) => a.textContent)).toEqual(["Tổng quan", "Dữ liệu thị trường", "Quản lý dữ liệu", "Khám phá cơ sở dữ liệu", "Thực hành SQL"]);
    await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("Không kết nối được tới SQL Server."));
    expect(screen.getByRole("status").textContent).toContain("Không kết nối được cơ sở dữ liệu");
  });
});
