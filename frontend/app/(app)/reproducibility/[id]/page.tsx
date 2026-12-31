"use client";
import type { Shape } from "@/lib/routes";
import { use, useRef, useState } from "react";
import { Upload } from "lucide-react";
import { api, useAction, useApi } from "@/components/app/client";
import { Button, Card, ErrorNote, Load, Notice, PageHeader, Stat, Tabs } from "@/components/app/kit";
import { ExportMenu } from "@/components/app/research";
import { num } from "@/components/app/format";
import { Code } from "./parts/code";
import { Data } from "./parts/data";
import { Environments } from "./parts/environments";
import { Results } from "./parts/results";

const FORMATS = [
  { value: "docx", label: "Word" },
  { value: "pdf", label: "PDF" },
  { value: "md", label: "Markdown" },
  { value: "json", label: "Data (JSON)" },
];
export default function Lab({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params),
    base = `/projects/${id}/repro` as const,
    q = useApi(base),
    [tab, setTab] = useState("results"),
    pick = useRef<HTMLInputElement>(null);
  const take = useAction(async (f: File) => {
      const fd = new FormData();
      fd.append("file", f);
      const r = await api.post(`${base}/import`, fd);
      q.reload();
      return r;
    }),
    [got, setGot] = useState<Shape<"TakenIn"> | null>(null);
  return (
    <Load page={{ href: "/reproducibility", label: "Reproducibility Lab" }} q={q} rows={6}>
      {(d) => {
        const edits = d.access === "owner" || d.access === "editor",
          s = d.status,
          p = { base, d, edits, reload: q.reload, project: id };
        return (
          <>
            <PageHeader
              back={{ href: "/reproducibility", label: "Reproducibility Lab" }}
              title={d.project_title}
              description={s.note}
              actions={
                <>
                  {edits && (
                    <>
                      <Button
                        variant="outline"
                        icon={Upload}
                        pending={take.pending}
                        onClick={() => pick.current?.click()}
                      >
                        Import plugin record
                      </Button>
                      <input
                        ref={pick}
                        hidden
                        type="file"
                        accept=".json"
                        onChange={async (e) => {
                          const f = e.target.files?.[0];
                          e.target.value = "";
                          if (f) setGot((await take.run(f)) ?? null);
                        }}
                      />
                    </>
                  )}
                  <ExportMenu path={`${base}/report`} name="reproducibility" formats={FORMATS} />
                </>
              }
            />
            <div className="mb-6 space-y-3">
              <ErrorNote error={take.error} />
              {got && (
                <Notice tone="good">
                  {got.added} entries were added. {got.already_here} were here already.
                </Notice>
              )}
              <div className="grid grid-cols-2 gap-3 sm:gap-4 sm:grid-cols-3">
                <Stat label="Results" value={num(s.results)} hint="Analyses and finished runs" />
                <Stat label="Repeated" value={num(s.repeated)} />
                <Stat label="Repeated with a match" value={num(s.matched)} />
              </div>
              {!!s.to_do.length && (
                <Card title="To do">
                  <ul className="list-disc space-y-1 pl-5 text-sm">
                    {s.to_do.slice(0, 8).map((t, i) => (
                      <li key={i}>
                        {t.label && <span className="font-medium">{t.label}. </span>}
                        {t.text}
                      </li>
                    ))}
                  </ul>
                  {s.to_do.length > 8 && (
                    <p className="mt-2 text-sm text-muted-foreground">And {s.to_do.length - 8} more in the report.</p>
                  )}
                </Card>
              )}
            </div>
            <Tabs
              value={tab}
              onChange={setTab}
              tabs={[
                { id: "results", label: "Results and runs" },
                { id: "data", label: "Data" },
                { id: "environments", label: "Environments" },
                { id: "code", label: "Code" },
              ]}
            />
            {tab === "results" ? (
              <Results {...p} />
            ) : tab === "data" ? (
              <Data {...p} />
            ) : tab === "environments" ? (
              <Environments {...p} />
            ) : (
              <Code {...p} />
            )}
          </>
        );
      }}
    </Load>
  );
}
