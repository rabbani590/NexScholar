/**
 * Browser client for the NexScholar API.
 *
 * Requests go to /api/v1 on this origin and are forwarded by the rewrite in next.config.ts,
 * so the httpOnly session cookie is first-party. Call these from client components.
 */
export const API_BASE = "/api/v1";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly details?: unknown,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export type Query = Record<string, string | number | boolean | null | undefined>;
type Options = { query?: Query; signal?: AbortSignal; headers?: Record<string, string> };

export function apiUrl(path: string, query?: Query): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value !== undefined && value !== null && value !== "") params.set(key, String(value));
  }
  const qs = params.toString();
  return `${API_BASE}${path.startsWith("/") ? path : `/${path}`}${qs ? `?${qs}` : ""}`;
}

function csrfToken(): string | undefined {
  if (typeof document === "undefined") return undefined;
  const pair = document.cookie.split("; ").find((c) => c.startsWith("nx_csrf="));
  return pair ? decodeURIComponent(pair.slice("nx_csrf=".length)) : undefined;
}

/** Turns any failed response into an ApiError, including FastAPI's own 422 shape and non-JSON proxy errors. */
export async function errorFrom(res: Response): Promise<ApiError> {
  const body: unknown = await res.json().catch(() => null);
  if (body && typeof body === "object") {
    const { error, detail } = body as {
      error?: { code?: string; message?: string; details?: unknown };
      detail?: unknown;
    };
    if (error?.message) return new ApiError(res.status, error.code ?? "error", error.message, error.details);
    if (typeof detail === "string") return new ApiError(res.status, "error", detail);
    if (Array.isArray(detail)) {
      const first = detail[0] as { msg?: string } | undefined;
      return new ApiError(res.status, "validation_error", first?.msg ?? "Some fields are not valid.", detail);
    }
  }
  const message =
    res.status === 401
      ? "Please sign in to continue."
      : res.status === 429
        ? "Too many requests. Wait a moment, then try again."
        : res.status >= 500
          ? "The NexScholar service is not responding. Try again shortly."
          : `The request failed (${res.status}).`;
  return new ApiError(res.status, `http_${res.status}`, message);
}

export async function send(method: string, path: string, body: unknown, options: Options): Promise<Response> {
  const headers: Record<string, string> = { Accept: "application/json", ...options.headers };
  const token = method === "GET" ? undefined : csrfToken();
  if (token) headers["X-CSRF-Token"] = token;
  let payload: BodyInit | undefined;
  if (body instanceof FormData) {
    payload = body; // the browser sets the multipart boundary
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  let res: Response;
  try {
    res = await fetch(apiUrl(path, options.query), {
      method,
      headers,
      body: payload,
      credentials: "same-origin",
      signal: options.signal,
    });
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === "AbortError") throw cause;
    throw new ApiError(0, "network_error", "Could not reach NexScholar. Check your connection and try again.");
  }
  if (!res.ok) throw await errorFrom(res);
  return res;
}

export function saveBlob(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  Object.assign(document.createElement("a"), { href: url, download: name }).click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
export async function saveResponse(res: Response, fallbackName: string) {
  const name = /filename="?([^";]+)"?/.exec(res.headers.get("Content-Disposition") ?? "")?.[1] ?? fallbackName;
  saveBlob(await res.blob(), name);
}

async function json<T>(method: string, path: string, body: unknown, options: Options): Promise<T> {
  const res = await send(method, path, body, options);
  const text = await res.text();
  return (text ? JSON.parse(text) : undefined) as T;
}

export const api = {
  get: <T>(path: string, options: Options = {}) => json<T>("GET", path, undefined, options),
  post: <T = void>(path: string, body?: unknown, options: Options = {}) => json<T>("POST", path, body, options),
  put: <T = void>(path: string, body?: unknown, options: Options = {}) => json<T>("PUT", path, body, options),
  patch: <T = void>(path: string, body?: unknown, options: Options = {}) => json<T>("PATCH", path, body, options),
  delete: <T = void>(path: string, body?: unknown, options: Options = {}) => json<T>("DELETE", path, body, options),

  /** Multipart upload. `fields` are sent beside the file, for example { project_id }. */
  upload<T>(path: string, file: File, fields: Record<string, string> = {}, options: Options = {}) {
    const form = new FormData();
    form.append("file", file);
    for (const [key, value] of Object.entries(fields)) form.append(key, value);
    return json<T>("POST", path, form, options);
  },

  /** Fetches a file and saves it, so that an error arrives as an ApiError and not as a downloaded JSON page. */
  async download(path: string, fallbackName: string, options: Options = {}) {
    const res = await send("GET", path, undefined, { ...options, headers: { Accept: "*/*", ...options.headers } });
    await saveResponse(res, fallbackName);
  },

  /** POST that answers with server-sent events: for await (const { event, data } of api.stream(...)). */
  async *stream(path: string, body?: unknown, options: Options = {}): AsyncGenerator<SseEvent> {
    const res = await send("POST", path, body, {
      ...options,
      headers: { Accept: "text/event-stream", ...options.headers },
    });
    if (res.body) yield* parseSse(res.body);
  },
};

export type SseEvent<T = unknown> = { event: string; data: T };

export async function* parseSse(stream: ReadableStream<Uint8Array>): AsyncGenerator<SseEvent> {
  const reader = stream.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      buffer += done ? decoder.decode() : decoder.decode(value, { stream: true });
      // Hold back a trailing CR: its LF may arrive in the next chunk.
      const hold = !done && buffer.endsWith("\r");
      const blocks = (hold ? buffer.slice(0, -1) : buffer).replace(/\r\n?/g, "\n").split("\n\n");
      buffer = (blocks.pop() ?? "") + (hold ? "\r" : "");
      if (done && buffer.trim()) blocks.push(buffer);
      for (const block of blocks) {
        const parsed = parseBlock(block);
        if (parsed) yield parsed;
      }
      if (done) return;
    }
  } finally {
    await reader.cancel().catch(() => undefined);
  }
}

function parseBlock(block: string): SseEvent | null {
  let event = "message";
  const data: string[] = [];
  for (const line of block.split("\n")) {
    if (line.startsWith("event:")) event = line.slice(6).trim();
    else if (line.startsWith("data:")) data.push(line.slice(5).replace(/^ /, ""));
  }
  if (!data.length) return null;
  const raw = data.join("\n");
  try {
    return { event, data: JSON.parse(raw) };
  } catch {
    return { event, data: raw };
  }
}
