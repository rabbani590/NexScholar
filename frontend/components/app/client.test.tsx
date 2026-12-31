// @vitest-environment jsdom
import { act, renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { problem, serve } from "@/test/server";
import { useAction, useApi } from "./client";

describe("useApi", () => {
  it("loads, and asks again on reload", async () => {
    let n = 0;
    const calls = serve(() => ({ body: { n: ++n } }));
    const { result } = renderHook(() => useApi("/usage/me"));
    expect(result.current.loading).toBe(true);
    await waitFor(() => expect(result.current.data).toEqual({ n: 1 }));
    act(() => result.current.reload());
    await waitFor(() => expect(result.current.data).toEqual({ n: 2 }));
    expect(calls).toHaveLength(2);
  });

  it("gives the message of the server when a request fails", async () => {
    serve(() => problem(500, "The server is down."));
    const { result } = renderHook(() => useApi("/projects"));
    await waitFor(() => expect(result.current.error?.message).toBe("The server is down."));
    expect(result.current.loading).toBe(false);
  });

  it("asks nothing while the address is not known", () => {
    const calls = serve(() => ({}));
    const { result } = renderHook(() => useApi(null));
    expect(result.current.loading).toBe(false);
    expect(calls).toHaveLength(0);
  });

  it("ignores a late answer for the page the reader has left", async () => {
    const answers: Record<string, (r: Response) => void> = {};
    vi.stubGlobal("fetch", (url: string) => new Promise<Response>((ok) => (answers[url.replace(/^.*\/v1/, "")] = ok)));
    const { result, rerender } = renderHook(({ path }) => useApi(path), {
      initialProps: { path: "/projects/a" as `/projects/${string}` },
    });
    rerender({ path: "/projects/b" });
    await act(async () => answers["/projects/b"](Response.json({ title: "B" })));
    await act(async () => answers["/projects/a"](Response.json({ title: "A" })));
    expect(result.current.data).toEqual({ title: "B" });
  });
});

describe("useAction", () => {
  it("keeps the error for the page and does not throw", async () => {
    const { result } = renderHook(() => useAction(async () => Promise.reject(new Error("No room"))));
    await act(async () => expect(await result.current.run()).toBeUndefined());
    expect(result.current.error?.message).toBe("No room");
    expect(result.current.pending).toBe(false);
  });
});
