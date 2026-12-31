"use client";
import type { Shape } from "@/lib/routes";
import { use, useState } from "react";
import { useRouter } from "next/navigation";
import { RefreshCw, Trash2 } from "lucide-react";
import { api, useAction, useApi } from "@/components/app/client";
import {
  Badge,
  Button,
  Card,
  Confirm,
  ErrorNote,
  Load,
  Modal,
  Notice,
  PageHeader,
  Stat,
  Status,
  Tabs,
} from "@/components/app/kit";
import { AiOptions, ExportMenu, JobStatus, doiLink, isRunning, useAiChoice } from "@/components/app/research";
import { Markdown } from "@/components/app/markdown";
import { label, money, num } from "@/components/app/format";

const took = (t: Shape<"app__modules__agents__answers__TaskOut">) => {
  if (!t.started_at) return "—";
  const s = Math.max(
    0,
    Math.round((new Date(t.finished_at ?? Date.now()).getTime() - new Date(t.started_at).getTime()) / 1000),
  );
  return s < 90 ? `${s} s` : `${Math.round(s / 60)} min`;
};
const list = (title: string, xs?: string[]) =>
  !!xs?.length && (
    <div>
      <h3 className="text-sm font-semibold">{title}</h3>
      <ul className="mt-1 list-disc space-y-1 pl-5 text-sm">
        {xs.map((x) => (
          <li key={x}>{x}</li>
        ))}
      </ul>
    </div>
  );

function Task({ t }: { t: Shape<"app__modules__agents__answers__TaskOut"> }) {
  const [open, setOpen] = useState(false),
    h = t.handoff;
  return (
    <li className="px-5 py-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium">
          T{t.number}. {t.agent_name}
        </span>
        <Status value={t.status === "running" ? "in_progress" : t.status} />
        {!!t.warnings.length && <Badge tone="warn">{t.warnings.length} to check</Badge>}
        <span className="ml-auto text-sm tabular-nums text-muted-foreground">
          {took(t)} · {money(t.cost_usd)}
        </span>
      </div>
      <p className="mt-1 text-sm text-muted-foreground">{t.task}</p>
      {!!t.needs.length && (
        <p className="mt-1 text-xs text-muted-foreground">
          Builds on {t.needs.map((n: number) => `T${n}`).join(", ")}.
        </p>
      )}
      {t.error && (
        <div className="mt-2">
          <Notice tone="bad">{t.error.message}</Notice>
        </div>
      )}
      {t.status === "done" && (
        <Button size="sm" variant="ghost" className="mt-2" onClick={() => setOpen(true)}>
          Open the result
        </Button>
      )}
      <Modal wide open={open} onClose={() => setOpen(false)} title={`T${t.number}. ${t.agent_name}`}>
        <div className="space-y-5">
          <p className="text-sm text-muted-foreground">Written by AI. Check it before you use it.</p>
          {!!t.warnings.length && (
            <Notice tone="warn" title="Check these">
              <ul className="list-disc pl-4">
                {t.warnings.map((w: string) => (
                  <li key={w}>{w}</li>
                ))}
              </ul>
            </Notice>
          )}
          <Markdown text={t.output} />
          {h && (
            <div className="space-y-4 border-t border-border pt-4">
              <h3 className="font-heading font-bold">What it handed over</h3>
              <p className="text-sm">{h.summary}</p>
              {!!h.claims.length && (
                <ul className="space-y-2 text-sm">
                  {h.claims.map((c, i) => (
                    <li key={i} className="border-l-2 border-border pl-3">
                      {c.quote}{" "}
                      <Badge tone={c.basis === "source" ? "good" : "warn"}>
                        {c.basis === "source"
                          ? `Source: ${c.source}`
                          : c.basis === "reasoning"
                            ? "The agent's reasoning"
                            : "Unverified"}
                      </Badge>
                    </li>
                  ))}
                </ul>
              )}
              {list("Open", h.open)}
              {list("For you to decide", h.decisions)}
            </div>
          )}
          {!!t.citations.length && (
            <div>
              <h3 className="text-sm font-semibold">References</h3>
              <ul className="mt-1 space-y-1 text-sm">
                {t.citations.map((c) => (
                  <li key={c.doi}>
                    {doiLink(c.doi)} <Status value={c.status} /> {c.title}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {!!t.tools.length && (
            <details className="text-sm">
              <summary className="cursor-pointer font-medium">Tools it used</summary>
              <ul className="mt-2 space-y-1">
                {t.tools.map((x, i) => (
                  <li key={i}>
                    {x.title}
                    {x.summary ? `: ${x.summary}` : ""} ({x.status})
                  </li>
                ))}
              </ul>
            </details>
          )}
        </div>
      </Modal>
    </li>
  );
}

export default function Run({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params),
    q = useApi(`/team-runs/${id}`),
    router = useRouter(),
    choice = useAiChoice(true),
    [again, setAgain] = useState(false),
    [tab, setTab] = useState("");
  const go = useAction(async () => {
    await api.post(`/team-runs/${id}/continue`, choice.v);
    setAgain(false);
    q.reload();
  });
  return (
    <Load page={{ href: "/team", label: "AI Research Team" }} q={q} rows={6}>
      {(r) => {
        const count = (s: string) => r.tasks.filter((t) => t.status === s).length,
          busy = isRunning(r.job),
          view = tab || (r.report ? "report" : "tasks"),
          unfinished = !busy && (!r.report || r.tasks.some((t) => t.status !== "done"));
        return (
          <>
            <PageHeader
              back={{ href: "/team", label: "AI Research Team" }}
              title="Team run"
              description={r.objective}
              actions={
                <>
                  <ExportMenu
                    path={`/team-runs/${id}/export`}
                    name="team-report"
                    disabled={!r.report}
                    formats={[
                      { value: "docx", label: "Word" },
                      { value: "pdf", label: "PDF" },
                      { value: "md", label: "Markdown" },
                    ]}
                  />
                  {unfinished && (
                    <Button icon={RefreshCw} onClick={() => setAgain(true)}>
                      Finish the rest
                    </Button>
                  )}
                  <Confirm
                    icon={Trash2}
                    size="md"
                    label="Delete"
                    title="Delete this run?"
                    body="Its report and all results are removed."
                    onConfirm={async () => {
                      await api.del(`/team-runs/${id}`);
                      router.push("/team");
                    }}
                  />
                </>
              }
            />
            <div className="mb-6">
              <JobStatus job={r.job} reload={q.reload} working="The team is working" />
            </div>
            <div className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-5">
              <Stat label="Working now" value={num(count("running"))} />
              <Stat label="Done" value={num(count("done"))} />
              <Stat label="Waiting" value={num(count("waiting"))} />
              <Stat label="Failed or skipped" value={num(count("failed") + count("skipped"))} />
              <Stat label="AI cost" value={money(r.job?.cost_usd ?? r.cost_usd)} hint="Of the latest run" />
            </div>
            <Tabs
              value={view}
              onChange={setTab}
              tabs={[
                { id: "report", label: "Report" },
                { id: "tasks", label: `Tasks (${r.tasks.length})` },
                { id: "conflicts", label: `Conflicts (${r.conflicts.length})` },
              ]}
            />
            {view === "report" ? (
              <Card>
                {r.report ? (
                  <div className="space-y-5">
                    <Notice>
                      Written by AI agents. It approves nothing. Labels such as [T2] name the task that a statement
                      comes from.
                    </Notice>
                    {!!r.report_warnings.length && (
                      <Notice tone="warn" title="Check these">
                        <ul className="list-disc pl-4">
                          {r.report_warnings.map((w: string) => (
                            <li key={w}>{w}</li>
                          ))}
                        </ul>
                      </Notice>
                    )}
                    <Markdown top={2} text={r.report} />
                    {list("Not answered", r.gaps)}
                  </div>
                ) : (
                  <p className="text-sm text-muted-foreground">The report is written when the tasks are finished.</p>
                )}
              </Card>
            ) : view === "tasks" ? (
              <Card flush>
                {r.understanding && <p className="px-5 pb-4 text-sm">{r.understanding}</p>}
                <ul className="divide-y divide-border border-t border-border">
                  {r.tasks.map((t) => (
                    <Task key={t.id} t={t} />
                  ))}
                </ul>
              </Card>
            ) : (
              <Card>
                {r.conflicts.length ? (
                  <ul className="space-y-6">
                    {r.conflicts.map((c, i) => (
                      <li key={i}>
                        <p className="font-medium">{c.conflict}</p>
                        <div className="mt-2 grid gap-4 text-sm sm:grid-cols-2">
                          {[
                            [c.first_task, c.first_quote],
                            [c.second_task, c.second_quote],
                          ].map(([n, x]) => (
                            <blockquote key={n} className="border-l-2 border-border pl-3">
                              “{x}” <span className="text-muted-foreground">T{n}</span>
                            </blockquote>
                          ))}
                        </div>
                        <p className="mt-2 text-sm">
                          <strong>{label("to_settle")}:</strong> {c.to_settle}
                        </p>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-sm text-muted-foreground">No conflict between results was found.</p>
                )}
              </Card>
            )}
            <Modal open={again} onClose={() => setAgain(false)} title="Finish the rest">
              <div className="space-y-4">
                <p className="text-sm text-muted-foreground">
                  Tasks that did not finish are tried again and the report is written anew. Finished tasks are kept and
                  not paid for twice.
                </p>
                <AiOptions always choice={choice} label="The objective and the material you chose are sent again." />
                <ErrorNote error={go.error} />
                <Button disabled={!choice.ready} pending={go.pending} onClick={() => go.run()}>
                  Continue
                </Button>
              </div>
            </Modal>
          </>
        );
      }}
    </Load>
  );
}
