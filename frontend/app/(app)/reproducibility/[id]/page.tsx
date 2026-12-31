/* eslint-disable @typescript-eslint/no-explicit-any */
"use client";
import { use, useRef, useState } from "react";
import { GitCompare, Plus, RefreshCw, ScanSearch, Trash2, Upload } from "lucide-react";
import { api, items, qs, useAction, useApi } from "@/components/app/client";
import {
  Badge,
  Button,
  Card,
  Check,
  Confirm,
  Empty,
  ErrorNote,
  Field,
  Input,
  Load,
  Modal,
  Notice,
  PageHeader,
  Select,
  Stat,
  Table,
  Tabs,
  Textarea,
  show,
} from "@/components/app/kit";
import { ExportMenu, lines } from "@/components/app/research";
import { date, dateTime, num } from "@/components/app/format";

const VERDICT: Record<string, { text: string; tone: "good" | "bad" | "neutral" }> = {
  matched_exactly: { text: "Same values", tone: "good" },
  matched_within_tolerance: { text: "Agrees within tolerance", tone: "good" },
  did_not_match: { text: "Different", tone: "bad" },
};
const ORIGIN: Record<string, string> = { measured: "Measured here", stated: "As stated", imported: "From the plugin" };
const FORMATS = [
  { value: "docx", label: "Word" },
  { value: "pdf", label: "PDF" },
  { value: "md", label: "Markdown" },
  { value: "json", label: "Data (JSON)" },
];
type P = { base: string; d: any; edits: boolean; reload: () => void; project: string };
const of = (d: any, kind: string) => d.records.filter((r: any) => r.kind === kind) as any[];
const named = (rows: any[]) => rows.map((r) => ({ value: r.label, label: `${r.label}. ${r.title}` }));
const Remove = ({ base, r, reload }: { base: string; r: any; reload: () => void }) => (
  <Confirm
    iconOnly
    icon={Trash2}
    label={`Delete ${r.label}`}
    title={`Delete ${r.label}?`}
    body="The entry leaves the record. The files that it names are not touched."
    onConfirm={async () => {
      await api.del(`${base}/records/${r.id}`);
      reload();
    }}
  />
);

function Repeat({ base, run, reload }: { base: string; run: any; reload: () => void }) {
  const [open, setOpen] = useState(false),
    [tol, setTol] = useState("0"),
    [res, setRes] = useState<any>(null);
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
function Outcome({ r }: { r: any }) {
  const x = r.data,
    v = VERDICT[x.verdict];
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
      {x.environment && !x.environment.same && (
        <Notice tone="warn" title="The software changed since the first run">
          {Object.entries(x.environment.packages_changed ?? {})
            .map(([k, y]: any) => `${k} ${y[0]} to ${y[1]}`)
            .join(", ")}
        </Notice>
      )}
      {x.setting_differs && Object.keys(x.setting_differs).length > 0 && (
        <Notice tone="warn" title="The two runs had different settings">
          <ul className="list-disc pl-5">
            {Object.entries(x.setting_differs).map(([k, y]: any) => (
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
      status: f.status,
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

function Compare({
  rows,
  run,
  tolerance,
  extra,
}: {
  rows: any[];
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

function Results({ base, d, edits, reload, project }: P) {
  const [open, setOpen] = useState<"" | "add" | "compare">(""),
    [see, setSee] = useState<any>(null),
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
        <Badge tone={VERDICT[r.data.verdict].tone}>{VERDICT[r.data.verdict].text}</Badge>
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
function RunView({ base, r }: { base: string; r: any }) {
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
              {t.steps.map((s: any, i: number) => (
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
      {[
        ["Settings", x.params],
        ["Results", x.metrics],
      ].map(
        ([l, v]: any) =>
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
            {x.outputs.map((o: any) => (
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

function Data({ base, d, edits, reload, project }: P) {
  const rows = of(d, "dataset"),
    docs = useApi(edits ? `/documents?project_id=${project}&limit=100` : null),
    files = items(docs.data).filter((x) => [".csv", ".xlsx"].includes(x.ext)),
    [open, setOpen] = useState<"" | "add" | "compare">(""),
    [f, setF] = useState({ document_id: "", name: "", parent: "", note: "" }),
    [key, setKey] = useState(""),
    [values, setValues] = useState(false);
  const add = useAction(async () => {
    await api.post(`${base}/datasets`, { ...f, parent: f.parent || null });
    setOpen("");
    setF({ document_id: "", name: "", parent: "", note: "" });
    reload();
  });
  return (
    <Card
      flush
      title="Data versions"
      description="Each version has a fingerprint, so a changed file is always noticed."
      actions={
        <div className="flex flex-wrap gap-2">
          {rows.length > 1 && (
            <Button size="sm" variant="outline" icon={GitCompare} onClick={() => setOpen("compare")}>
              Compare two
            </Button>
          )}
          {edits && (
            <Button size="sm" icon={Plus} onClick={() => setOpen("add")}>
              Register a file
            </Button>
          )}
        </div>
      }
    >
      {rows.length ? (
        <Table
          caption="Data versions"
          rows={rows}
          columns={[
            { key: "label", label: "ID" },
            {
              key: "title",
              label: "Name",
              render: (r) => (
                <>
                  <span className="font-medium">{r.title}</span>
                  {r.note && <span className="block text-muted-foreground">{r.note}</span>}
                </>
              ),
            },
            {
              key: "s",
              label: "Size",
              render: (r) => `${num(r.data.rows)} rows, ${num(r.data.columns?.length)} columns`,
            },
            { key: "p", label: "Made from", render: (r) => show(r.data.parent) },
            {
              key: "h",
              label: "Fingerprint",
              render: (r) => <code className="text-xs">{r.data.sha256?.slice(0, 16)}</code>,
            },
            { key: "o", label: "Known by", render: (r) => ORIGIN[r.origin] },
            {
              key: "x",
              label: "",
              align: "right",
              render: (r) => edits && <Remove base={base} r={r} reload={reload} />,
            },
          ]}
        />
      ) : (
        <Empty title="No data registered">
          Register the raw file first, then each cleaned version with the one that it was made from.
        </Empty>
      )}
      <Modal open={open === "add"} onClose={() => setOpen("")} title="Register a data file">
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            add.run();
          }}
        >
          <Field label="File" hint="CSV and Excel files that were uploaded to this project under Documents.">
            <Select
              required
              placeholder="Choose a file"
              options={files.map((x) => ({ value: x.id, label: x.filename }))}
              value={f.document_id}
              onChange={(e) => setF({ ...f, document_id: e.target.value })}
            />
          </Field>
          <Field label="Name" hint="Left empty, the file name is used.">
            <Input maxLength={300} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
          </Field>
          {!!rows.length && (
            <Field label="Made from">
              <Select
                placeholder="It is raw data"
                options={named(rows)}
                value={f.parent}
                onChange={(e) => setF({ ...f, parent: e.target.value })}
              />
            </Field>
          )}
          <Field label="What was changed, and why">
            <Textarea rows={3} maxLength={2000} value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} />
          </Field>
          <ErrorNote error={add.error} />
          <Button type="submit" pending={add.pending}>
            Register
          </Button>
        </form>
      </Modal>
      <Modal wide open={open === "compare"} onClose={() => setOpen("")} title="Compare two versions">
        <Compare
          rows={rows}
          extra={
            <>
              <Field label="Column that identifies a row" hint="Needed to see changed cells.">
                <Input value={key} onChange={(e) => setKey(e.target.value)} />
              </Field>
              <Check
                label="Show the values. Rows can describe people, so do this only when you need it."
                checked={values}
                onChange={(e) => setValues(e.target.checked)}
              />
            </>
          }
          run={async (first, second) => {
            const r = await api.post(`${base}/datasets/compare`, {
              first,
              second,
              key: key || null,
              show_values: values,
            });
            return (
              <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-1 text-sm">
                {(
                  [
                    ["Rows", `${r.rows[0]} and ${r.rows[1]}`],
                    ["Rows added", r.rows_added],
                    ["Rows removed", r.rows_removed],
                    ["Rows changed", r.rows_changed],
                    ["Columns added", r.columns_added],
                    ["Columns removed", r.columns_removed],
                    ["Changed cells", r.cells_changed_by_column],
                    [
                      "Changed values",
                      r.cells
                        ?.map((c: any) => `row ${c.row}, ${c.column}: ${show(c.from)} to ${show(c.to)}`)
                        .join("; "),
                    ],
                  ] as [string, any][]
                )
                  .filter(
                    ([, v]) =>
                      v !== undefined &&
                      !(Array.isArray(v) && !v.length) &&
                      !(v && typeof v === "object" && !Object.keys(v).length),
                  )
                  .map(([k, v]) => (
                    <div key={k} className="contents">
                      <dt className="text-muted-foreground">{k}</dt>
                      <dd>{show(v)}</dd>
                    </div>
                  ))}
              </dl>
            );
          }}
        />
      </Modal>
    </Card>
  );
}

function Environments({ base, d, edits, reload }: P) {
  const rows = of(d, "environment"),
    [open, setOpen] = useState<"" | "add" | "compare">(""),
    [f, setF] = useState({ name: "", text: "", python: "", platform: "" });
  const add = useAction(async () => {
    await api.post(`${base}/environments`, { ...f, python: f.python || null, platform: f.platform || null });
    setOpen("");
    setF({ name: "", text: "", python: "", platform: "" });
    reload();
  });
  return (
    <Card
      flush
      title="Environments"
      description="The software and versions that a result was made with."
      actions={
        <div className="flex flex-wrap gap-2">
          {rows.length > 1 && (
            <Button size="sm" variant="outline" icon={GitCompare} onClick={() => setOpen("compare")}>
              Compare two
            </Button>
          )}
          {edits && (
            <Button size="sm" icon={Plus} onClick={() => setOpen("add")}>
              Add an environment
            </Button>
          )}
        </div>
      }
    >
      {rows.length ? (
        <Table
          caption="Environments"
          rows={rows}
          columns={[
            { key: "label", label: "ID" },
            { key: "title", label: "Name", className: "font-medium" },
            {
              key: "v",
              label: "Language",
              render: (r) =>
                [r.data.python && `Python ${r.data.python}`, r.data.r && `R ${r.data.r}`].filter(Boolean).join(", ") ||
                "Not given",
            },
            {
              key: "p",
              label: "Packages",
              render: (r) => (
                <details>
                  <summary className="cursor-pointer">{num(Object.keys(r.data.packages ?? {}).length)}</summary>
                  <p className="mt-1 max-w-md text-muted-foreground">
                    {Object.entries(r.data.packages ?? {})
                      .map(([k, v]) => `${k} ${v}`)
                      .join(", ")}
                  </p>
                </details>
              ),
            },
            {
              key: "w",
              label: "Without a version",
              render: (r) =>
                r.data.without_version?.length ? (
                  <Badge tone="warn">{r.data.without_version.join(", ")}</Badge>
                ) : (
                  "None"
                ),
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
        <Empty title="No environment recorded">Paste the output of pip freeze, conda list or sessionInfo().</Empty>
      )}
      <Modal wide open={open === "add"} onClose={() => setOpen("")} title="Add an environment">
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            add.run();
          }}
        >
          <Field label="Name">
            <Input
              required
              maxLength={300}
              placeholder="My laptop, March"
              value={f.name}
              onChange={(e) => setF({ ...f, name: e.target.value })}
            />
          </Field>
          <Field
            label="Packages"
            hint="Output of pip freeze, a requirements or conda file, or sessionInfo() of R. Only names and versions are kept."
          >
            <Textarea
              required
              rows={9}
              className="font-mono text-xs"
              value={f.text}
              onChange={(e) => setF({ ...f, text: e.target.value })}
            />
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Python version">
              <Input maxLength={30} value={f.python} onChange={(e) => setF({ ...f, python: e.target.value })} />
            </Field>
            <Field label="Computer or system">
              <Input maxLength={200} value={f.platform} onChange={(e) => setF({ ...f, platform: e.target.value })} />
            </Field>
          </div>
          <ErrorNote error={add.error} />
          <Button type="submit" pending={add.pending}>
            Add
          </Button>
        </form>
      </Modal>
      <Modal wide open={open === "compare"} onClose={() => setOpen("")} title="Compare two environments">
        <Compare
          rows={rows}
          run={async (first, second) => {
            const r = await api.get(`${base}/environments/compare${qs({ first, second })}`);
            return r.same ? (
              <Notice tone="good">Both have the same versions.</Notice>
            ) : (
              <ul className="space-y-1 text-sm">
                {["python", "r", "platform"]
                  .filter((k) => r[k])
                  .map((k) => (
                    <li key={k}>
                      {k}: {show(r[k][0])} and {show(r[k][1])}
                    </li>
                  ))}
                {Object.entries(r.packages_changed).map(([k, v]: any) => (
                  <li key={k}>
                    <strong className="font-medium">{k}</strong> {v[0]} and {v[1]}
                  </li>
                ))}
                {!!r.packages_only_first.length && <li>Only in the first: {r.packages_only_first.join(", ")}</li>}
                {!!r.packages_only_second.length && <li>Only in the second: {r.packages_only_second.join(", ")}</li>}
              </ul>
            );
          }}
        />
      </Modal>
    </Card>
  );
}

function Code({ base, d, edits, reload }: P) {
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

export default function Lab({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params),
    base = `/projects/${id}/repro`,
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
    [got, setGot] = useState<any>(null);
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
                          if (f) setGot(await take.run(f));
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
                    {s.to_do.slice(0, 8).map((t: any, i: number) => (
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
