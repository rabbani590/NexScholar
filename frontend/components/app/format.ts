export const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");
export const date = (d?: string | null) =>
  d ? new Date(d).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : "—";
export const dateTime = (d?: string | null) =>
  d
    ? new Date(d).toLocaleString(undefined, {
        day: "numeric",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      })
    : "—";
export const money = (n?: number | string | null, currency = "USD") => {
  if (n === undefined || n === null || n === "") return "—";
  return new Intl.NumberFormat(undefined, { style: "currency", currency, maximumFractionDigits: 2 }).format(Number(n));
};
export const num = (n?: number | string | null) => (n === undefined || n === null ? "—" : Number(n).toLocaleString());
export const compact = (n?: number | null) =>
  n === undefined || n === null
    ? "—"
    : new Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 1 }).format(n);
export const bytes = (n?: number | null) => {
  if (n === undefined || n === null) return "—";
  const u = ["B", "KB", "MB", "GB", "TB"];
  let i = 0;
  while (n >= 1024 && i < u.length - 1) {
    n /= 1024;
    i++;
  }
  return `${n.toFixed(i ? 1 : 0)} ${u[i]}`;
};
export const label = (s?: string | null) => (s ? s.replace(/[_-]+/g, " ").replace(/^./, (c) => c.toUpperCase()) : "—");
/** Text areas hold one entry per line; the API may hold a list or a string. */
export const toLines = (v: unknown): string =>
  Array.isArray(v)
    ? v.map((x) => (typeof x === "string" ? x : JSON.stringify(x))).join("\n")
    : typeof v === "string"
      ? v
      : "";
export const fromLines = (s: string): string[] =>
  s
    .split("\n")
    .map((x) => x.trim())
    .filter(Boolean);

export type Person = { family: string; given?: string };
export const personName = (p: { family?: string | null; given?: string | null } | string) =>
  typeof p === "string" ? p : [p.given, p.family].filter(Boolean).join(" ");
/** "Family, Given" or "Given Family", one per line. */
export const toPerson = (s: string): Person => {
  if (s.includes(",")) {
    const [family, given = ""] = s.split(",");
    return { family: family.trim(), given: given.trim() };
  }
  const w = s.trim().split(/\s+/);
  return { family: w[w.length - 1], given: w.slice(0, -1).join(" ") };
};
export const citeKey = (authors: (Person | string)[], year?: number | null, title = "") => {
  const f = authors.map((a) => (typeof a === "string" ? toPerson(a).family : a.family));
  return `(${f.length === 0 ? title : f.length === 1 ? f[0] : f.length === 2 ? `${f[0]} & ${f[1]}` : `${f[0]} et al.`}, ${year ?? "n.d."})`;
};
/** Money stored in the currency's smallest unit. */
export const minor = (n?: number | null, currency = "USD", short = false) => {
  if (n === undefined || n === null) return "—";
  const f = new Intl.NumberFormat(undefined, { style: "currency", currency });
  const v = n / 10 ** (f.resolvedOptions().maximumFractionDigits ?? 2);
  return short && Number.isInteger(v)
    ? new Intl.NumberFormat(undefined, { style: "currency", currency, maximumFractionDigits: 0 }).format(v)
    : f.format(v);
};
export const toMinor = (v: string, currency = "USD") =>
  Math.round(
    Number(v) *
      10 ** (new Intl.NumberFormat("en", { style: "currency", currency }).resolvedOptions().maximumFractionDigits ?? 2),
  );
