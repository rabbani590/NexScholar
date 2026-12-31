/* eslint-disable @typescript-eslint/no-explicit-any */
"use client";
import { useRef } from "react";
import { ScanSearch } from "lucide-react";
import { api, useAction } from "@/components/app/client";
import { Badge, Button, Card, Empty, ErrorNote } from "@/components/app/kit";
import { dateTime } from "@/components/app/format";
import { type P, of, Remove } from "./shared";

export function Code({ base, d, edits, reload }: P) {
  const rows = of(d, "scan"),
    pick = useRef<HTMLInputElement>(null);
  const scan = useAction(async (list: File[]) => {
    const fd = new FormData();
    list.forEach((f) => fd.append("files", f));
    await api.post(`${base}/scan`, fd);
    reload();
  });
  return (
    <Card
      flush
      title="Code"
      description="Your scripts and notebooks are read for unset seeds, cells out of order and paths of one computer. They are never run, and the files are not kept."
      actions={
        edits && (
          <>
            <Button size="sm" icon={ScanSearch} pending={scan.pending} onClick={() => pick.current?.click()}>
              Check files
            </Button>
            <input
              ref={pick}
              hidden
              multiple
              type="file"
              accept=".py,.r,.R,.rmd,.Rmd,.qmd,.ipynb"
              onChange={(e) => {
                const l = [...(e.target.files ?? [])];
                e.target.value = "";
                if (l.length) scan.run(l);
              }}
            />
          </>
        )
      }
    >
      <div className="px-5">
        <ErrorNote error={scan.error} />
      </div>
      {rows.length ? (
        <ul className="divide-y divide-border">
          {rows.map((r) => (
            <li key={r.id} className="px-5 py-4 text-sm">
              <div className="flex items-start justify-between gap-3">
                <p>
                  <span className="font-medium">
                    {r.label}. {r.title}
                  </span>
                  <span className="block text-muted-foreground">{dateTime(r.created_at)}</span>
                </p>
                {edits && <Remove base={base} r={r} reload={reload} />}
              </div>
              <ul className="mt-2 space-y-1">
                {r.data.files.map((f: any) => (
                  <li key={f.file} className="flex flex-wrap items-center gap-2">
                    {f.file}
                    <Badge tone={r.data.need_attention.includes(f.file) ? "warn" : "neutral"}>{f.state}</Badge>
                    {!!f.random_lines.length && r.data.need_attention.includes(f.file) && (
                      <span className="text-muted-foreground">Lines {f.random_lines.join(", ")}</span>
                    )}
                  </li>
                ))}
                {r.data.notebooks.flatMap((n: any) =>
                  n.issues.map((i: string) => (
                    <li key={n.notebook + i} className="text-warning-text">
                      {n.notebook}: {i}
                    </li>
                  )),
                )}
              </ul>
            </li>
          ))}
        </ul>
      ) : (
        <Empty title="No code checked yet" />
      )}
    </Card>
  );
}
