import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, api, apiUrl, errorFrom, parseSse, type SseEvent } from "@/lib/api";
import { safeNext } from "@/lib/auth";

function streamOf(...chunks: string[]) {
  const encoder = new TextEncoder();
  return new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk));
      controller.close();
    },
  });
}
async function collect(stream: ReadableStream<Uint8Array>) {
  const events: SseEvent[] = [];
  for await (const event of parseSse(stream)) events.push(event);
  return events;
}

afterEach(() => vi.unstubAllGlobals());

describe("apiUrl", () => {
  it("drops empty query values and keeps zero and false", () => {
    expect(apiUrl("projects", { q: "", status: undefined, offset: 0, archived: false })).toBe(
      "/api/v1/projects?offset=0&archived=false",
    );
  });
});

describe("parseSse", () => {
  it("joins events that are split across chunks", async () => {
    expect(
      await collect(streamOf("event: del", 'ta\ndata: {"text":"a', 'b"}\n', "\nevent: done\ndata: {}\n\n")),
    ).toEqual([
      { event: "delta", data: { text: "ab" } },
      { event: "done", data: {} },
    ]);
  });
  it("handles CRLF split between chunks, comments and a missing final blank line", async () => {
    expect(await collect(streamOf(": ping\r\n\r", "\nevent: delta\r", "\ndata: hi\r\n\r\n", "data: last"))).toEqual([
      { event: "delta", data: "hi" },
      { event: "message", data: "last" },
    ]);
  });
});

describe("errors", () => {
  it("reads the contract error shape", async () => {
    const err = await errorFrom(
      Response.json({ error: { code: "not_configured", message: "Payments are not set up." } }, { status: 503 }),
    );
    expect(err).toMatchObject({ status: 503, code: "not_configured", message: "Payments are not set up." });
  });
  it("reads FastAPI validation errors and plain proxy failures", async () => {
    expect((await errorFrom(Response.json({ detail: [{ msg: "Invalid email" }] }, { status: 422 }))).message).toBe(
      "Invalid email",
    );
    expect((await errorFrom(new Response("Bad gateway", { status: 502 }))).message).toMatch(/not responding/);
  });
  it("reports a lost connection as an ApiError", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("failed")));
    await expect(api.get("/me")).rejects.toBeInstanceOf(ApiError);
  });
});

describe("requests", () => {
  it("sends the CSRF token on writes only", async () => {
    const fetchMock = vi.fn().mockImplementation(async () => new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    vi.stubGlobal("document", { cookie: "a=1; nx_csrf=tok%3D" });
    await api.post("/auth/logout");
    await api.get("/me");
    expect(fetchMock.mock.calls[0][1].headers["X-CSRF-Token"]).toBe("tok=");
    expect(fetchMock.mock.calls[1][1].headers["X-CSRF-Token"]).toBeUndefined();
  });
});

describe("safeNext", () => {
  it("allows local paths only", () => {
    expect(safeNext("/projects?id=1")).toBe("/projects?id=1");
    for (const bad of [
      "https://evil.test",
      "//evil.test",
      "/\\evil.test",
      "/.//evil.test",
      "javascript:alert(1)",
      "",
      null,
    ]) {
      expect(safeNext(bad)).toBe("/dashboard");
    }
  });
});
