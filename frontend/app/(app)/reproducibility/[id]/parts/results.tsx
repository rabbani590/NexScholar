"use client";
import type { Shape } from "@/lib/routes";
import { useState } from "react";
import { GitCompare, Plus, RefreshCw } from "lucide-react";
import { api, useAction, useApi } from "@/components/app/client";
import {
  Badge,
  Button,
  Card,
  Check,
  Empty,
  ErrorNote,
  Field,
  Input,
  Load,
  Modal,
  Notice,
  Select,
  Table,
  Textarea,
  show,
} from "@/components/app/kit";
import { lines } from "@/components/app/research";
import { date, dateTime, label, num } from "@/components/app/format";
import { ORIGIN, VERDICT, type Base, type P, of, named, Remove } from "./shared";

function Repeat({ base, run, reload }: { base: Base; run: Shape<"RepeatableRun">; reload: () => void }) {
  const [open, setOpen] = useState(false),
    [tol, setTol] = useState("0"),
    [res, setRes] = useState<Shape<"RecordOut"> | null>(null);
  const go = useAction(async () => {
    setRes(await api.post(`${base}/statistics/${run.id}/repeat`, { tolerance: Number(tol) || 0 }));
    reload();
  });
  return (
    <>
      <Button
        size="sm"
        variant="outline"
        icon={RefreshCw}
        onClick={() => {
          setRes(null);
          setOpen(true);
        }}
      >
        Repeat
      </Button>
      <Modal wide open={open} onClose={() => setOpen(false)} title={`Repeat: ${run.title}`}>
        {res ? (
          <Outcome r={res} />
        ) : (
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              go.run();
            }}
          >
            <p className="text-sm text-muted-foreground">
              NexScholar runs this analysis again on the same file and compares every value with the stored result.
            </p>
            <Field
              label="Tolerance"
              hint="0 asks for the same values. With 0.001, numbers may differ by one in a thousand."
              className="max-w-xs"
            >
              <Input type="number" min={0} max={1} step="any" value={tol} onChange={(e) => setTol(e.target.value)} />
            </Field>
            <ErrorNote error={go.error} />
            <Button type="submit" pending={go.pending}>
              Run it again
            </Button>
          </form>
        )}
      </Modal>
    </>
  );
}
const verdictOf = (x: string | null | undefined) =>
  VERDICT[x ?? ""] ?? { text: label(x ?? "unknown"), tone: "neutral" as const };
function Outcome({ r }: { r: Shape<"RecordOut"> }) {
  const x = r.data,
    v = verdictOf(x.verdict);
  return (
    <div className="space-y-4 text-sm">
      <p className="flex flex-wrap items-center gap-2">
        <Badge tone={v.tone}>{v.text}</Badge>
        <span className="text-muted-foreground">
          {ORIGIN[r.origin]}
          {x.compared ? `, ${num(x.compared)} values compared` : ""}
          {x.tolerance ? `, tolerance ${x.tolerance}` : ""}
        </span>
      </p>
      {!!x.differences?.length && (
        <Table
          caption="Values that differ"
          rows={x.differences}
          rowKey={(d) => d.value}
          columns={[
            { key: "value", label: "Value" },
            { key: "before", label: "Before" },
            { key: "after", label: "After" },
          ]}
        />
      )}
      {!!x.files_different?.length && <p>Files with other content: {x.files_different.join(", ")}</p>}
      {typeof x.environment === "object" && x.environment && !x.environment.same && (
        <Notice tone="warn" title="The software changed since the first run">
          {Object.entries(x.environment.packages_changed ?? {})
            .map(([k, y]) => `${k} ${y[0]} to ${y[1]}`)
            .join(", ")}
        </Notice>
      )}
      {x.setting_differs && Object.keys(x.setting_differs).length > 0 && (
        <Notice tone="warn" title="The two runs had different settings">
          <ul className="list-disc pl-5">
            {Object.entries(x.setting_differs).map(([k, y]) => (
              <li key={k}>
                {k}: {show(y[0])} and {show(y[1])}
              </li>
            ))}
          </ul>
        </Notice>
      )}
    </div>
  );
}

const RUN = {
  name: "",
  status: "succeeded",
  seed: "",
  no_randomness: false,
  params: "",
  metrics: "",
  dataset: "",
  environment: "",
  url: "",
  version: "",
  log: "",
  ran_at: "",
  note: "",
};
const pairs = (s: string) =>
  Object.fromEntries(
    lines(s).map((l) => {
      const at = l.search(/[=:]/);
      return at < 0 ? [l, ""] : [l.slice(0, at).trim(), l.slice(at + 1).trim()];
    }),
  );
function AddRun({ base, d, reload, close }: P & { close: () => void }) {
  const [f, setF] = useState(RUN),
    set = (k: keyof typeof RUN) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const save = useAction(async () => {
    const metrics = Object.fromEntries(
      Object.entries(pairs(f.metrics)).map(([k, v]) => {
        if (v === "" || Number.isNaN(Number(v))) throw new Error(`"${k}" needs a number, such as accuracy = 0.91.`);
        return [k, Number(v)];
      }),
    );
    const params = Object.fromEntries(
      Object.entries(pairs(f.params)).map(([k, v]) => [k, v !== "" && !Number.isNaN(Number(v)) ? Number(v) : v]),
    );
    await api.post(`${base}/experiments`, {
      name: f.name,
      status: f.status as "succeeded" | "failed",
      seed: f.seed === "" ? null : Number(f.seed),
      no_randomness: f.no_randomness,
      params,
      metrics,
      datasets: f.dataset ? [f.dataset] : [],
      environment: f.environment || null,
      code: { url: f.url || null, version: f.version || null },
      log: f.log,
      ran_at: f.ran_at ? new Date(f.ran_at).toISOString() : null,
      note: f.note,
    });
    close();
    reload();
  });
  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        save.run();
      }}
    >
      <p className="text-sm text-muted-foreground">
        For a run on your own computer or a cluster. NexScholar keeps what you state and does not run your code.
      </p>
      <div className="grid gap-4 sm:grid-cols-[1fr_10rem]">
        <Field label="Name">
          <Input required maxLength={300} value={f.name} onChange={set("name")} />
        </Field>
        <Field label="Result">
          <Select
            options={[
              { value: "succeeded", label: "Finished" },
              { value: "failed", label: "Failed" },
            ]}
            value={f.status}
            onChange={set("status")}
          />
        </Field>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Data">
          <Select
            placeholder="Not recorded"
            options={named(of(d, "dataset"))}
            value={f.dataset}
            onChange={set("dataset")}
          />
        </Field>
        <Field label="Environment">
          <Select
            placeholder="Not recorded"
            options={named(of(d, "environment"))}
            value={f.environment}
            onChange={set("environment")}
          />
        </Field>
        <Field label="Address of the code">
          <Input type="url" placeholder="https://" value={f.url} onChange={set("url")} />
        </Field>
        <Field label="Version of the code" hint="Commit, tag or release">
          <Input maxLength={100} value={f.version} onChange={set("version")} />
        </Field>
        <Field label="Random seed">
          <Input type="number" step={1} value={f.seed} onChange={set("seed")} />
        </Field>
        <Field label="Run on">
          <Input type="datetime-local" value={f.ran_at} onChange={set("ran_at")} />
        </Field>
      </div>
      <Check
        label="This method uses no random numbers"
        checked={f.no_randomness}
        onChange={(e) => setF({ ...f, no_randomness: e.target.checked })}
      />
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Settings" hint="One on each line: learning_rate = 0.01">
          <Textarea rows={4} value={f.params} onChange={set("params")} />
        </Field>
        <Field label="Results" hint="One on each line: accuracy = 0.91">
          <Textarea rows={4} value={f.metrics} onChange={set("metrics")} />
        </Field>
      </div>
      <Field label="Log" hint="Take out passwords and personal data first.">
        <Textarea rows={3} maxLength={50000} value={f.log} onChange={set("log")} />
      </Field>
      <Field label="Note">
        <Input maxLength={2000} value={f.note} onChange={set("note")} />
      </Field>
      <ErrorNote error={save.error} />
      <Button type="submit" pending={save.pending}>
        Record this run
      </Button>
    </form>
  );
}

export function Compare({
  rows,
  run,
  tolerance,
  extra,
}: {
  rows: Shape<"RecordOut">[];
  run: (a: string, b: string, t: number) => Promise<React.ReactNode>;
  tolerance?: boolean;
  extra?: React.ReactNode;
}) {
  const [a, setA] = useState(rows[0]?.label ?? ""),
    [b, setB] = useState(rows[1]?.label ?? ""),
    [t, setT] = useState("0"),
    [out, setOut] = useState<React.ReactNode>(null);
  const go = useAction(async () => setOut(await run(a, b, Number(t) || 0)));
  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        go.run();
      }}
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="First">
          <Select options={named(rows)} value={a} onChange={(e) => setA(e.target.value)} />
        </Field>
        <Field label="Second">
          <Select options={named(rows)} value={b} onChange={(e) => setB(e.target.value)} />
        </Field>
      </div>
      {tolerance && (
        <Field label="Tolerance" className="max-w-40">
          <Input type="number" min={0} max={1} step="any" value={t} onChange={(e) => setT(e.target.value)} />
        </Field>
      )}
      {extra}
      <ErrorNote error={go.error} />
      <Button type="submit" pending={go.pending}>
        Compare
      </Button>
      {out}
    </form>
  );
}

export function Results({ base, d, edits, reload, project }: P) {
  const [open, setOpen] = useState<"" | "add" | "compare">(""),
    [see, setSee] = useState<Shape<"RecordOut"> | null>(null),
    runs = of(d, "experiment"),
    repeats = of(d, "repeat"),
    last = (id: string) =>
      [...repeats]
        .reverse()
        .find((r) => r.data.statistics_run === id || r.data.run === id || r.data.runs?.includes(id));
  const mark = (id: string) => {
    const r = last(id);
    return r ? (
      <button
        type="button"
        className="rounded outline-none focus-visible:ring-[3px] focus-visible:ring-ring/60"
        onClick={() => setSee(r)}
        title="Open this repeat"
      >
        <Badge tone={verdictOf(r.data.verdict).tone}>{verdictOf(r.data.verdict).text}</Badge>
      </button>
    ) : (
      <span className="text-muted-foreground">Never</span>
    );
  };
  return (
    <div className="space-y-6">
      <Card flush title="Statistics run in NexScholar" description="These can be run again here on the same data.">
        {d.statistics.length ? (
          <Table
            caption="Statistics"
            rows={d.statistics}
            columns={[
              {
                key: "title",
                label: "Analysis",
                render: (r) => (
                  <>
                    <span className="font-medium">{r.title}</span>
                    <span className="block text-muted-foreground">
                      {r.dataset_name ?? "Typed values"}, {date(r.created_at)}
                    </span>
                  </>
                ),
              },
              { key: "r", label: "Last repeat", render: (r) => mark(r.id) },
              {
                key: "x",
                label: "",
                align: "right",
                render: (r) =>
                  r.repeatable ? (
                    edits && <Repeat base={base} run={r} reload={reload} />
                  ) : (
                    <span className="text-muted-foreground">Typed values are not kept</span>
                  ),
              },
            ]}
          />
        ) : (
          <Empty title="No analyses in this project">Run one in Statistics and choose this project.</Empty>
        )}
      </Card>
      <Card
        flush
        title="Runs outside NexScholar"
        description="Kept as you state them. A match comes from comparing two runs."
        actions={
          edits && (
            <div className="flex flex-wrap gap-2">
              {runs.length > 1 && (
                <Button size="sm" variant="outline" icon={GitCompare} onClick={() => setOpen("compare")}>
                  Compare two
                </Button>
              )}
              <Button size="sm" icon={Plus} onClick={() => setOpen("add")}>
                Record a run
              </Button>
            </div>
          )
        }
      >
        {runs.length ? (
          <Table
            caption="Runs"
            rows={runs}
            columns={[
              { key: "label", label: "ID" },
              {
                key: "title",
                label: "Run",
                render: (r) => (
                  <button
                    type="button"
                    className="text-left font-medium text-link underline underline-offset-2 hover:decoration-2"
                    onClick={() => setSee(r)}
                  >
                    {r.title}
                  </button>
                ),
              },
              { key: "seed", label: "Seed", render: (r) => show(r.data.seed) },
              {
                key: "m",
                label: "Results",
                render: (r) => show(r.data.metrics && Object.keys(r.data.metrics).length ? r.data.metrics : null),
              },
              {
                key: "r",
                label: "Last repeat",
                render: (r) => (r.data.status === "failed" ? <Badge tone="bad">Failed</Badge> : mark(r.label)),
              },
              {
                key: "x",
                label: "",
                align: "right",
                render: (r) => edits && <Remove base={base} r={r} reload={reload} />,
              },
            ]}
          />
        ) : (
          <Empty title="No runs recorded" />
        )}
      </Card>
      <Modal wide open={open === "add"} onClose={() => setOpen("")} title="Record a run">
        <AddRun base={base} d={d} edits={edits} reload={reload} project={project} close={() => setOpen("")} />
      </Modal>
      <Modal wide open={open === "compare"} onClose={() => setOpen("")} title="Compare two runs">
        <Compare
          tolerance
          rows={runs}
          run={async (first, second, tolerance) => {
            const r = await api.post(`${base}/experiments/compare`, { first, second, tolerance });
            reload();
            return <Outcome r={r} />;
          }}
        />
      </Modal>
      <Modal wide open={!!see} onClose={() => setSee(null)} title={see?.title ?? ""}>
        {see?.kind === "repeat" ? <Outcome r={see} /> : see && <RunView base={base} r={see} />}
      </Modal>
    </div>
  );
}
function RunView({ base, r }: { base: Base; r: Shape<"RecordOut"> }) {
  const q = useApi(`${base}/experiments/${r.label}/trace`),
    x = r.data;
  return (
    <div className="space-y-5 text-sm">
      <p className="text-muted-foreground">
        {ORIGIN[r.origin]} by {r.author_name}, {dateTime(x.ran_at ?? r.created_at)}
      </p>
      <div>
        <h3 className="font-semibold">Where this result comes from</h3>
        <Load q={q} rows={3}>
          {(t) => (
            <ol className="mt-2 space-y-2">
              {t.steps.map((s, i) => (
                <li key={i} className="flex flex-wrap gap-2 rounded-lg border border-border px-3 py-2">
                  <span className="w-32 text-muted-foreground capitalize">{s.role}</span>
                  {s.missing ? (
                    <Badge tone="warn">{s.missing}</Badge>
                  ) : (
                    <span className="min-w-0 flex-1 break-words">
                      {s.label && `${s.label}. `}
                      {s.title}
                      {s.version ? `, version ${s.version.slice(0, 12)}` : ""}
                    </span>
                  )}
                </li>
              ))}
            </ol>
          )}
        </Load>
      </div>
      {(
        [
          ["Settings", x.params],
          ["Results", x.metrics],
        ] as const
      ).map(
        ([l, v]) =>
          v &&
          Object.keys(v).length > 0 && (
            <div key={l}>
              <h3 className="font-semibold">{l}</h3>
              <dl className="mt-1 grid grid-cols-[auto_1fr] gap-x-4">
                {Object.entries(v).map(([k, y]) => (
                  <div key={k} className="contents">
                    <dt className="text-muted-foreground">{k}</dt>
                    <dd>{show(y)}</dd>
                  </div>
                ))}
              </dl>
            </div>
          ),
      )}
      {!!x.outputs?.length && (
        <div>
          <h3 className="font-semibold">Output files</h3>
          <ul>
            {x.outputs.map((o) => (
              <li key={o.name} className="break-all">
                {o.name} <span className="text-muted-foreground">{o.sha256?.slice(0, 16)}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {x.log && (
        <div>
          <h3 className="font-semibold">Log</h3>
          <pre className="mt-1 max-h-60 overflow-auto rounded-lg bg-muted p-3 text-xs">{x.log}</pre>
        </div>
      )}
      {r.note && <p>{r.note}</p>}
    </div>
  );
}
