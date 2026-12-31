"use client";
import type { Shape } from "@/lib/routes";
import Link from "next/link";
import { use } from "react";
import { CircleCheck, CircleDashed, CircleDot, Save } from "lucide-react";
import { api, useAction, useApi } from "@/components/app/client";
import { Button, Card, ErrorNote, Load, Meter, Notice, PageHeader, Table } from "@/components/app/kit";
import { ExportMenu } from "@/components/app/research";
import { date } from "@/components/app/format";

const FORMATS = [
  { value: "docx", label: "Word" },
  { value: "pdf", label: "PDF" },
  { value: "md", label: "Markdown" },
];

function Checks({ rows }: { rows: Shape<"HealthCheck">[] }) {
  return (
    <ul className="mt-3 space-y-3 text-sm">
      {rows.map((c) => {
        const Icon = c.value === null ? CircleDashed : c.value >= 0.995 ? CircleCheck : CircleDot;
        return (
          <li key={c.text} className="flex gap-2.5">
            <Icon
              aria-hidden
              className={`mt-0.5 size-4 shrink-0 ${c.value === null ? "text-muted-foreground" : c.value >= 0.995 ? "text-success-text" : "text-warning-text"}`}
            />
            <div className="min-w-0">
              <p className="font-medium">
                {c.text}: {c.value === null ? "not counted" : `${Math.round(c.value * 100)}%`}
              </p>
              <p className="break-words text-muted-foreground">{c.found}</p>
            </div>
          </li>
        );
      })}
    </ul>
  );
}

export default function Health({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params),
    base = `/projects/${id}/health` as const,
    q = useApi(base);
  const keep = useAction(async () => {
    await api.post(`${base}/snapshots`);
    q.reload();
  });
  return (
    <Load page={{ href: "/health", label: "Research Health" }} q={q} rows={6}>
      {(d) => (
        <>
          <PageHeader
            back={{ href: "/health", label: "Research Health" }}
            title={d.project_title}
            description="Eight separate scores. They are not added up, because the areas weigh differently in every field."
            actions={
              <>
                {["owner", "editor"].includes(d.access) && (
                  <Button variant="outline" icon={Save} pending={keep.pending} onClick={() => keep.run()}>
                    Keep today&apos;s scores
                  </Button>
                )}
                <ExportMenu path={`${base}/report`} name="research-health" formats={FORMATS} />
              </>
            }
          />
          <ErrorNote error={keep.error} />
          <Notice title="Advice, not a verdict">{d.note}</Notice>
          <div className="mt-6 grid items-start gap-4 lg:grid-cols-2">
            {d.areas.map((a) => (
              <Card key={a.key}>
                <div className="flex items-baseline justify-between gap-4">
                  <h2 className="font-semibold">{a.title}</h2>
                  {a.score === null ? (
                    <span className="text-sm text-muted-foreground">No score yet</span>
                  ) : (
                    <span className="tabular-nums">
                      <strong className="font-heading text-2xl">{a.score}</strong>
                      <span className="text-sm text-muted-foreground"> of 100</span>
                    </span>
                  )}
                </div>
                {a.score !== null && (
                  <div className="mt-3">
                    <Meter score value={a.score} max={100} label={a.title} />
                  </div>
                )}
                {a.recommendations.length ? (
                  <>
                    <h3 className="mt-4 text-sm font-medium">What you could do</h3>
                    <ul className="mt-1.5 space-y-1.5 text-sm">
                      {a.recommendations.map((r) => (
                        <li key={r.text}>
                          {r.link ? (
                            <Link className="text-link underline underline-offset-2 hover:decoration-2" href={r.link}>
                              {r.text}
                            </Link>
                          ) : (
                            r.text
                          )}
                        </li>
                      ))}
                    </ul>
                  </>
                ) : (
                  <p className="mt-4 text-sm text-muted-foreground">
                    {a.score === null ? a.checks[0].found : "Nothing to suggest here."}
                  </p>
                )}
                <details className="mt-4 border-t border-border pt-3">
                  <summary className="cursor-pointer text-sm font-medium">How this was counted</summary>
                  <Checks rows={a.checks} />
                </details>
              </Card>
            ))}
          </div>
          {!!d.history.length && (
            <div className="mt-6">
              <Card title="Scores you kept">
                <Table
                  caption="Scores you kept"
                  rows={d.history}
                  rowKey={(h) => h.taken_on}
                  columns={[
                    { key: "taken_on", label: "Date", className: "whitespace-nowrap", render: (h) => date(h.taken_on) },
                    ...d.areas.map((a) => ({
                      key: a.key,
                      label: a.title,
                      align: "right" as const,
                      render: (h: Shape<"HealthDay">) => h.scores[a.key] ?? "None",
                    })),
                  ]}
                />
              </Card>
            </div>
          )}
        </>
      )}
    </Load>
  );
}
