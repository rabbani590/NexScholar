/* eslint-disable @typescript-eslint/no-explicit-any */
"use client";
import { useCallback, useEffect, useRef, useState } from "react";

import { api as base, ApiError, apiUrl, errorFrom } from "@/lib/api";
export { ApiError };

/** The shared client from lib/api, plus the untyped defaults and POST downloads these screens need. */
export const api = {
  get: <T = any>(p: string) => base.get<T>(p),
  post: <T = any>(p: string, b: unknown = {}) => base.post<T>(p, b),
  put: <T = any>(p: string, b: unknown = {}) => base.put<T>(p, b),
  patch: <T = any>(p: string, b: unknown = {}) => base.patch<T>(p, b),
  del: <T = any>(p: string, b?: unknown) => base.delete<T>(p, b),
  download: (path: string, name: string) => base.download(path, name),
  async postDownload(path: string, name: string, body: unknown) {
    const m = document.cookie.match(/(?:^|; )nx_csrf=([^;]+)/);
    const res = await fetch(apiUrl(path), {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": m ? decodeURIComponent(m[1]) : "" },
      body: JSON.stringify(body),
    });
    if (!res.ok) throw await errorFrom(res);
    if (res.headers.get("content-type")?.includes("application/json") && !res.headers.get("content-disposition")) {
      const d = await res.json();
      const text = typeof d === "string" ? d : (d.content ?? d.text);
      if (typeof text !== "string") throw new ApiError(res.status, "export", "The export came back empty.");
      saveBlob(new Blob([text], { type: "text/plain" }), d.filename ?? name);
      return;
    }
    saveBlob(await res.blob(), res.headers.get("content-disposition")?.match(/filename="?([^";]+)"?/)?.[1] ?? name);
  },
};
export function saveBlob(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  Object.assign(document.createElement("a"), { href: url, download: name }).click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

export const qs = (o: Record<string, unknown>) => {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(o)) if (v !== undefined && v !== null && v !== "") p.set(k, String(v));
  const s = p.toString();
  return s ? `?${s}` : "";
};

export const items = <T = any>(d: any): T[] => (Array.isArray(d) ? d : Array.isArray(d?.items) ? d.items : []);

/** GET with loading, error and reload. Pass null to hold the request. */
export function useApi<T = any>(path: string | null) {
  const [data, setData] = useState<T | undefined>();
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(path !== null);
  const [tick, setTick] = useState(0);
  const last = useRef<string | null>(null);
  useEffect(() => {
    if (path === null) {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- a held request is not loading
      setLoading(false);
      return;
    }
    let live = true;
    if (last.current !== path) {
      setData(undefined);
      last.current = path;
    }
    setLoading(true);
    setError(null);
    api.get<T>(path).then(
      (d) => {
        if (live) {
          setData(d);
          setLoading(false);
        }
      },
      (e) => {
        if (live) {
          setError(e);
          setLoading(false);
        }
      },
    );
    return () => {
      live = false;
    };
  }, [path, tick]);
  const reload = useCallback(() => setTick((t) => t + 1), []);
  return { data, error, loading, reload, setData };
}

/** Run a mutation with pending and error state. */
export function useAction<A extends unknown[], R>(fn: (...a: A) => Promise<R>) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const run = async (...a: A): Promise<R | undefined> => {
    setPending(true);
    setError(null);
    try {
      return await fn(...a);
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, "client", (e as Error).message));
      return undefined;
    } finally {
      setPending(false);
    }
  };
  return { run, pending, error, setError };
}

export type SseEvent = { event: string; data: any };

/** POST and read the reply as server-sent events. */
export async function streamPost(path: string, body: unknown, onEvent: (e: SseEvent) => void, signal?: AbortSignal) {
  for await (const e of base.stream(path, body, { signal })) onEvent(e as SseEvent);
}
