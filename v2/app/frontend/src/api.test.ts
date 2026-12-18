import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, getJson, postForm, qs } from "./api";

const reply = (status: number, body: unknown, headers: Record<string, string> = {}) =>
  vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(body), { status, headers }));
afterEach(() => vi.restoreAllMocks());

describe("qs", () => {
  it("drops empty, null, undefined and false values and encodes the rest", () => {
    expect(qs({ a: "x y", b: "", c: null, d: undefined, e: false, f: true, g: 0 })).toBe("?a=x+y&f=true&g=0");
    expect(qs({})).toBe("");
  });
});

describe("getJson", () => {
  it("returns the parsed body on 200 and calls the same-origin path (no host)", async () => {
    const spy = reply(200, { ok: 1 });
    await expect(getJson("/v1/overview")).resolves.toEqual({ ok: 1 });
    expect(spy.mock.calls[0][0]).toBe("/v1/overview");
  });
  it("maps the API error contract {detail, code, request_id} to ApiError", async () => {
    reply(422, { detail: "Chọn 2 hoặc 3 mã khác nhau.", code: "VALIDATION_ERROR", request_id: "abc123", batch: { batch_id: 7 } });
    const err = await getJson("/v1/x").catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 422, code: "VALIDATION_ERROR", message: "Chọn 2 hoặc 3 mã khác nhau.", requestId: "abc123", extra: { batch: { batch_id: 7 } } });
  });
  it("falls back to the X-Request-ID header and HTTP_ERROR for a non-contract body", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("<html>", { status: 502, headers: { "x-request-id": "hdr1" } }));
    const err = await getJson("/v1/x").catch((e) => e);
    expect(err).toMatchObject({ status: 502, code: "HTTP_ERROR", requestId: "hdr1" });
  });
  it("reports NETWORK when the server is unreachable", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("failed"));
    await expect(getJson("/v1/x")).rejects.toMatchObject({ code: "NETWORK", status: 0 });
  });
});

describe("postForm", () => {
  it("sends multipart FormData with POST", async () => {
    const spy = reply(201, { batch: { batch_id: 1 } });
    const f = new FormData();
    f.set("dataset_id", "3");
    await postForm("/v1/imports", f);
    const init = spy.mock.calls[0][1]!;
    expect(init.method).toBe("POST");
    expect(init.body).toBe(f);
  });
});
