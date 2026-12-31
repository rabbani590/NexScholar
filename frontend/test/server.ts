import { vi } from "vitest";

type Answer = { status?: number; body?: unknown };
/** Stands in for the API. Answer with a value, or with `null` for a request that never comes back. */
export function serve(answer: (path: string, method: string, init?: RequestInit) => Answer | null) {
  const calls: { path: string; method: string; body?: unknown }[] = [];
  vi.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) => {
    const path = String(input).replace(/^.*\/api\/v1/, "");
    const method = init?.method ?? "GET";
    calls.push({ path, method, body: typeof init?.body === "string" ? JSON.parse(init.body) : undefined });
    const a = answer(path, method, init);
    if (!a) return new Promise(() => {});
    const status = a.status ?? 200;
    return Promise.resolve(
      new Response(status === 204 ? null : JSON.stringify(a.body ?? {}), {
        status,
        headers: { "Content-Type": "application/json" },
      }),
    );
  });
  return calls;
}
export const problem = (status: number, message: string, code = "internal"): Answer => ({
  status,
  body: { error: { code, message, details: null } },
});
