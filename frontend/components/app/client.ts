"use client";
import { useCallback, useEffect, useRef, useState } from "react";

import type { AnswerOf, BodyOf, Known } from "@/lib/routes";
import { api as base, ApiError, saveBlob, saveResponse, send } from "@/lib/api";
export { ApiError, saveBlob };
export type { AnswerOf, BodyOf, Shape } from "@/lib/routes";

/** The shared client from lib/api, with bodies and answers typed by the address. */
export const api = {
  get: <const P extends string>(p: P & Known<P, "get">) => base.get<AnswerOf<P>>(p),
  post: <const P extends string>(p: P & Known<P, "post">, b?: BodyOf<P, "post">) =>
    base.post<AnswerOf<P, "post">>(p, b ?? {}),
  put: <const P extends string>(p: P & Known<P, "put">, b?: BodyOf<P, "put">) =>
    base.put<AnswerOf<P, "put">>(p, b ?? {}),
  patch: <const P extends string>(p: P & Known<P, "patch">, b: BodyOf<P, "patch">) =>
    base.patch<AnswerOf<P, "patch">>(p, b),
  del: <const P extends string>(p: P & Known<P, "delete">, b?: BodyOf<P, "delete">) =>
    base.delete<AnswerOf<P, "delete">>(p, b),
  download: (path: string, name: string) => base.download(path, name),
  /** An export that takes its settings in the body. Some answer with the text itself inside JSON. */
  async postDownload(path: string, name: string, body: unknown) {
    const res = await send("POST", path, body, { headers: { Accept: "*/*" } });
    if (!res.headers.get("content-type")?.includes("application/json") || res.headers.has("content-disposition"))
      return saveResponse(res, name);
    const d = await res.json();
    const text = typeof d === "string" ? d : (d.content ?? d.text);
    if (typeof text !== "string") throw new ApiError(res.status, "export", "The export came back empty.");
    saveBlob(new Blob([text], { type: "text/plain" }), d.filename ?? name);
  },
};

export const qs = (o: Record<string, unknown>): "" | `?${string}` => {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(o)) if (v !== undefined && v !== null && v !== "") p.set(k, String(v));
  const s = p.toString();
  return s ? `?${s}` : "";
};

/** The rows of a list that may not be here yet. */
export const items = <D extends { items: unknown[] } | unknown[] | null | undefined>(d: D): RowOf<D>[] =>
  (Array.isArray(d) ? d : (d?.items ?? [])) as RowOf<D>[];
type RowOf<D> = D extends { items: (infer T)[] } | (infer T)[] ? T : never;

/** GET with loading, error and reload. Pass null to hold the request. */
export function useApi<const P extends string>(path: (P & Known<P, "get">) | null) {
  type T = AnswerOf<P>;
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
    base.get<T>(path).then(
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

export type SseEvent = { event: string; data: unknown };

/** POST and read the reply as server-sent events. */
export async function streamPost<E extends SseEvent>(
  path: string,
  body: unknown,
  onEvent: (e: E) => void,
  signal?: AbortSignal,
) {
  for await (const e of base.stream(path, body, { signal })) onEvent(e as E);
}
