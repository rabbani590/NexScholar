"use client";
import { use, useState } from "react";
import { ListChecks } from "lucide-react";
import { api, type BodyOf, items, type Shape, useAction, useApi } from "@/components/app/client";
import {
  Badge,
  Button,
  Card,
  Check,
  Empty,
  ErrorNote,
  Input,
  Load,
  Modal,
  Notice,
  PageHeader,
  Pager,
  Select,
  Table,
  Tabs,
} from "@/components/app/kit";
import { AiOptions, Allowance, JobStatus, isRunning, useAiChoice } from "@/components/app/research";
import { label, num } from "@/components/app/format";

type ReviewIn = BodyOf<`/projects/${string}/thesis/review`, "post">;
/** What the review leaves with its job. */
type Finished = { thrown_away?: number; shortened?: string[] };

const TONE: Record<string, "bad" | "warn" | "neutral"> = { high: "bad", medium: "warn", low: "neutral" };

function Finding({
  base,
  f,
  name,
  reload,
}: {
  base: `/projects/${string}/thesis`;
  f: Shape<"app__modules__copilot__router__FindingOut">;
  name: string;
  reload: () => void;
}) {
  const [note, setNote] = useState(f.note);
  const set = useAction(async (status: string) => {
    await api.patch(`${base}/findings/${f.id}`, { status: status as "open" | "resolved" | "dismissed", note });
    reload();
  });
  return (
    <Card>
      <p className="mb-2 flex flex-wrap gap-2">
        <Badge tone={TONE[f.severity]}>{label(f.severity)}</Badge>
        <Badge>{name}</Badge>
        <Badge tone="info">{f.origin === "ai" ? "Found by AI" : "Computed"}</Badge>
        {f.absence && <Badge tone="warn">Something was not found</Badge>}
      </p>
      <h2 className="font-semibold leading-snug">{f.statement}</h2>
      {f.why && <p className="mt-1 text-sm text-muted-foreground">{f.why}</p>}
      {!!f.quotes.length && (
        <ul className="mt-3 space-y-2">
          {f.quotes.map((q, i) => (
            <li key={i} className="border-l-2 border-border pl-3 text-sm">
              <blockquote className="font-document">“{q.quote}”</blockquote>
              <p className="text-muted-foreground">{q.chapter}</p>
            </li>
          ))}
        </ul>
      )}
      {f.suggestion && (
        <p className="mt-3 text-sm">
          <strong>What you could do:</strong> {f.suggestion}
        </p>
      )}
      <ErrorNote error={set.error} />
      <div className="mt-4 flex flex-wrap gap-2">
        <Input
          aria-label="Note"
          className="h-9 max-w-72"
          placeholder="Note (optional)"
          value={note}
          onChange={(e) => setNote(e.target.value)}
        />
        {f.status === "open" ? (
          <>
            <Button size="sm" variant="outline" pending={set.pending} onClick={() => set.run("resolved")}>
              Resolved
            </Button>
            <Button size="sm" variant="ghost" disabled={set.pending} onClick={() => set.run("dismissed")}>
              Not a problem
            </Button>
          </>
        ) : (
          <Button size="sm" variant="outline" pending={set.pending} onClick={() => set.run("open")}>
            Open again
          </Button>
        )}
      </div>
    </Card>
  );
}

export default function Review({ params }: { params: Promise<{ projectId: string }> }) {
  const { projectId } = use(params),
    base = `/projects/${projectId}/thesis` as const,
    q = useApi(`${base}/review`),
    [tab, setTab] = useState("findings"),
    [check, setCheck] = useState(""),
    [status, setStatus] = useState("open"),
    [offset, setOffset] = useState(0),
    [ask, setAsk] = useState(false),
    [chosen, setChosen] = useState<string[]>(["argument", "alignment", "consistency"]),
    choice = useAiChoice(true);
  const list = useApi(`${base}/findings?limit=25&offset=${offset}&status=${status}${check ? `&check=${check}` : ""}`),
    reload = () => {
      q.reload();
      list.reload();
    };
  const run = useAction(async () => {
    await api.post(`${base}/review`, {
      checks: chosen as ReviewIn["checks"],
      ai_consent: choice.v.ai_consent,
      max_cost_usd: choice.v.max_cost_usd,
    });
    setAsk(false);
    q.reload();
  });
  const place = (x: Shape<"ChapterQuote"> | null | undefined) =>
    x ? (
      <span title={x.quote}>
        <span className="font-medium">{x.chapter}</span>
        <span className="line-clamp-3 text-muted-foreground">“{x.quote}”</span>
      </span>
    ) : (
      <Badge tone="warn">Not found</Badge>
    );
  return (
    <>
      <PageHeader
        back={{ href: `/thesis/${projectId}`, label: "Thesis Studio" }}
        title="Thesis review"
        description="Checks over all chapters. They only report. Every quotation is confirmed in your text, and nothing in your thesis changes."
        actions={
          <Button icon={ListChecks} disabled={isRunning(q.data?.job)} onClick={() => setAsk(true)}>
            Run checks
          </Button>
        }
      />
      <Load q={q} rows={5}>
        {(d) => {
          const name = (id: string) => d.checks.find((c) => c.id === id)?.name ?? "Computed check",
            job = d.job,
            found = (job?.status === "done" && (job.result as Finished | null)) || null;
          return (
            <>
              <div className="mb-6 space-y-3">
                <JobStatus job={job} reload={reload} working="Checking the thesis" />
                {found && (!!found.thrown_away || !!found.shortened?.length) && (
                  <Notice>
                    {!!found.thrown_away &&
                      `${found.thrown_away} findings were thrown away because their quotations are not in your text. `}
                    {!!found.shortened?.length &&
                      `These chapters were too long to read whole: ${found.shortened.join(", ")}.`}
                  </Notice>
                )}
              </div>
              <Tabs
                value={tab}
                onChange={setTab}
                tabs={[
                  { id: "findings", label: "Findings" },
                  { id: "alignment", label: "Objectives and questions" },
                ]}
              />
              {tab === "alignment" ? (
                <Card flush>
                  {d.alignment.length ? (
                    <Table
                      caption="Where each objective and question is taken up"
                      rows={d.alignment}
                      columns={[
                        {
                          key: "text",
                          label: "Objective or question",
                          className: "min-w-56",
                          render: (a) => (
                            <>
                              <Badge>{label(a.kind)}</Badge>
                              <span className="mt-1 block">{a.text}</span>
                            </>
                          ),
                        },
                        ...(["method", "result", "conclusion"] as const).map((k) => ({
                          key: k,
                          label: label(k),
                          className: "min-w-48",
                          render: (a: Shape<"AlignmentOut">) => place(a.places[k]),
                        })),
                        { key: "comment", label: "Comment", className: "min-w-48" },
                      ]}
                    />
                  ) : (
                    <Empty title="Not checked yet">
                      Run the objective alignment check. It needs objectives or questions in your project.
                    </Empty>
                  )}
                </Card>
              ) : (
                <>
                  <div className="mb-4 flex flex-wrap gap-3">
                    <Select
                      aria-label="Check"
                      className="w-64"
                      placeholder="All checks"
                      value={check}
                      onChange={(e) => {
                        setCheck(e.target.value);
                        setOffset(0);
                      }}
                      options={[
                        { value: "computed", label: `Computed checks (${d.open.computed ?? 0})` },
                        ...d.checks.map((c) => ({ value: c.id, label: `${c.name} (${d.open[c.id] ?? 0})` })),
                      ]}
                    />
                    <Select
                      aria-label="Status"
                      className="w-44"
                      value={status}
                      onChange={(e) => {
                        setStatus(e.target.value);
                        setOffset(0);
                      }}
                      options={[
                        { value: "open", label: "Open" },
                        { value: "resolved", label: "Resolved" },
                        { value: "dismissed", label: "Not a problem" },
                      ]}
                    />
                  </div>
                  <Load
                    q={list}
                    empty={
                      <Card>
                        <Empty title={job ? "Nothing here" : "No checks have run yet"}>
                          No findings does not mean that there is no problem.
                        </Empty>
                      </Card>
                    }
                  >
                    {(l) => (
                      <>
                        <div className="space-y-4">
                          {items(l).map((f) => (
                            <Finding key={f.id + f.status} base={base} f={f} name={name(f.check)} reload={reload} />
                          ))}
                        </div>
                        <Pager total={l.total} limit={25} offset={offset} onChange={setOffset} />
                      </>
                    )}
                  </Load>
                </>
              )}
              <Modal open={ask} onClose={() => setAsk(false)} title="Run checks">
                <div className="space-y-4">
                  <fieldset className="space-y-3">
                    <legend className="sr-only">Checks</legend>
                    {d.checks.map((c) => (
                      <Check
                        key={c.id}
                        label={
                          <>
                            <span className="font-medium">{c.name}</span>
                            <span className="block text-muted-foreground">{c.about}</span>
                          </>
                        }
                        checked={chosen.includes(c.id)}
                        onChange={(e) =>
                          setChosen(e.target.checked ? [...chosen, c.id] : chosen.filter((x) => x !== c.id))
                        }
                      />
                    ))}
                  </fieldset>
                  <AiOptions
                    always
                    choice={choice}
                    label="Numbering, acronyms, sample sizes and citations are always checked by a program."
                  />
                  <Allowance feature="thesis_copilot" />
                  <ErrorNote error={run.error} />
                  <Button disabled={!choice.ready || !chosen.length} pending={run.pending} onClick={() => run.run()}>
                    Run {num(chosen.length)} checks
                  </Button>
                </div>
              </Modal>
            </>
          );
        }}
      </Load>
    </>
  );
}
