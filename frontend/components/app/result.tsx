/* eslint-disable @typescript-eslint/no-explicit-any */
"use client";
import { Markdown } from "./markdown";
import { Table, show } from "./kit";
import { label } from "./format";

const flat = (v: unknown) =>
  v === null || typeof v !== "object" || (Array.isArray(v) && v.every((x) => x === null || typeof x !== "object"));

/** Shows any structured result from the engine as readable tables and lists. Nothing is recalculated or rounded away here. */
export function Result({ data, depth = 0, skip = [] }: { data: any; depth?: number; skip?: string[] }) {
  if (data === null || data === undefined) return null;
  if (typeof data === "string")
    return data.length > 80 || data.includes("\n") ? <Markdown text={data} /> : <p className="text-sm">{data}</p>;
  if (typeof data !== "object") return <p className="text-sm">{show(data)}</p>;
  if (Array.isArray(data)) {
    if (!data.length) return <p className="text-sm text-muted-foreground">None</p>;
    if (data.every((x) => typeof x === "string" || typeof x === "number"))
      return (
        <ul className="list-disc space-y-1 pl-5 text-sm leading-relaxed">
          {data.map((x, i) => (
            <li key={i}>{show(x)}</li>
          ))}
        </ul>
      );
    const cols = [...new Set(data.flatMap((r) => (r && typeof r === "object" ? Object.keys(r) : [])))];
    if (data.every((r) => r && typeof r === "object" && !Array.isArray(r)) && cols.length <= 14)
      return (
        <div className="overflow-hidden rounded-lg border border-border">
          <Table rows={data} rowKey={(_, i) => String(i)} columns={cols.map((c) => ({ key: c, label: label(c) }))} />
        </div>
      );
    return (
      <div className="space-y-4">
        {data.map((x, i) => (
          <Result key={i} data={x} depth={depth + 1} />
        ))}
      </div>
    );
  }
  const e = Object.entries(data).filter(
    ([k, v]) => !skip.includes(k) && v !== null && v !== undefined && v !== "" && !(Array.isArray(v) && !v.length),
  );
  const simple = e.filter(([, v]) => flat(v) && String(v).length <= 160),
    rest = e.filter(([, v]) => !(flat(v) && String(v).length <= 160));
  return (
    <div className="space-y-5">
      {!!simple.length && (
        <dl className="grid gap-x-8 sm:grid-cols-2">
          {simple.map(([k, v]) => (
            <div key={k} className="flex justify-between gap-4 border-b border-border py-2 text-sm">
              <dt className="text-muted-foreground">{label(k)}</dt>
              <dd className="text-right break-words tabular-nums">{show(v)}</dd>
            </div>
          ))}
        </dl>
      )}
      {rest.map(([k, v]) => (
        <div key={k}>
          <h4 className="mb-2 text-sm font-semibold">{label(k)}</h4>
          {depth > 4 ? (
            <pre className="overflow-x-auto text-xs">{JSON.stringify(v, null, 2)}</pre>
          ) : (
            <Result data={v} depth={depth + 1} />
          )}
        </div>
      ))}
    </div>
  );
}
