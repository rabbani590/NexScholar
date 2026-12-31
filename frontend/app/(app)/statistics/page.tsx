/* eslint-disable @next/next/no-img-element */
"use client";
import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { ChartScatter, Download, FileUp, Trash2 } from "lucide-react";
import { type AnswerOf, api, type BodyOf, items, qs, useAction, useApi } from "@/components/app/client";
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
  Notice,
  PageHeader,
  Pager,
  Select,
  Skeleton,
  Table,
  Tabs,
  Textarea,
  show,
} from "@/components/app/kit";
import { Qualitative } from "@/components/app/qualitative";
import { Result } from "@/components/app/result";
import { useProjects } from "@/components/app/session";
import { dateTime, label } from "@/components/app/format";

type Param = AnswerOf<"/statistics/tests">["items"][number]["params"][number];
type Value = string | number | boolean | string[] | undefined;
type Col = { column: string; kind: string; missing: number; unique: number; mean?: number; sd?: number };
/** What the engine reads in a dataset. */
type Profile = {
  columns: Col[];
  provenance?: { rows: number };
  complete_rows: number;
  duplicate_rows: number;
  privacy_flags?: object[];
};

function ParamInput({
  p,
  cols,
  value,
  onChange,
}: {
  p: Param;
  cols: Col[];
  value: Value;
  onChange: (v: Value) => void;
}) {
  const fit = p.numeric ? cols.filter((c) => ["numeric", "binary"].includes(c.kind)) : cols;
  if (p.kind === "boolean")
    return (
      <div className="sm:col-span-2">
        <Check
          label={
            <>
              {p.label}
              {p.help && <span className="block text-xs text-muted-foreground">{p.help}</span>}
            </>
          }
          checked={!!(value ?? p.default)}
          onChange={(e) => onChange(e.target.checked)}
        />
      </div>
    );
  if (p.kind === "columns") {
    const v = Array.isArray(value) ? value : [];
    return (
      <fieldset className="sm:col-span-2">
        <legend className="mb-1.5 text-sm font-medium">
          {p.label}
          {p.required ? "" : " (optional)"}
        </legend>
        {p.help && <p className="mb-2 text-xs text-muted-foreground">{p.help}</p>}
        <div className="flex max-h-44 flex-wrap gap-x-5 gap-y-2 overflow-y-auto rounded-md border border-border p-3">
          {fit.length ? (
            fit.map((c) => (
              <label key={c.column} className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  className="size-4 accent-primary"
                  checked={v.includes(c.column)}
                  onChange={(e) => onChange(e.target.checked ? [...v, c.column] : v.filter((x) => x !== c.column))}
                />
                {c.column}
              </label>
            ))
          ) : (
            <span className="text-sm text-muted-foreground">No suitable columns in this dataset.</span>
          )}
        </div>
      </fieldset>
    );
  }
  const name = p.required ? p.label : `${p.label} (optional)`,
    req = p.required;
  return (
    <Field label={name} hint={p.help ?? undefined} className={p.kind === "text" ? "sm:col-span-2" : undefined}>
      {p.kind === "column" ? (
        <Select
          required={req}
          placeholder={req ? "Choose a column" : "None"}
          options={fit.map((c) => c.column)}
          value={String(value ?? "")}
          onChange={(e) => onChange(e.target.value)}
        />
      ) : p.kind === "select" ? (
        <Select
          required={req}
          placeholder={p.default == null ? "Choose" : undefined}
          options={p.options ?? []}
          value={String(value ?? p.default ?? "")}
          onChange={(e) => onChange(e.target.value)}
        />
      ) : p.kind === "text" ? (
        <Textarea required={req} rows={4} value={String(value ?? "")} onChange={(e) => onChange(e.target.value)} />
      ) : (
        <Input
          required={req}
          type={p.kind === "integer" || p.kind === "number" ? "number" : "text"}
          step={p.kind === "integer" ? 1 : "any"}
          max={p.max ?? undefined}
          placeholder={p.kind === "integers" || p.kind === "numbers" ? "Separate with commas" : undefined}
          value={String(value ?? p.default ?? "")}
          onChange={(e) => onChange(e.target.value)}
        />
      )}
    </Field>
  );
}

/** Only values the person set are sent, so the server's own defaults stay in force. */
function pack(params: Param[], v: Record<string, Value>) {
  const out: Record<string, Value | number[]> = {};
  for (const p of params) {
    const x = v[p.name];
    if (x === undefined || x === "" || (Array.isArray(x) && !x.length)) continue;
    out[p.name] =
      p.kind === "integer" || p.kind === "number"
        ? Number(x)
        : p.kind === "integers" || p.kind === "numbers"
          ? String(x)
              .split(/[\s,]+/)
              .filter(Boolean)
              .map(Number)
          : x;
  }
  return out;
}

const STATE: Record<string, { text: string; tone: "good" | "warn" | "neutral" }> = {
  no_problem_found: { text: "No problem found", tone: "good" },
  questionable: { text: "Questionable", tone: "warn" },
  not_testable: { text: "Could not be tested", tone: "neutral" },
};

function RunView({ r }: { r: AnswerOf<`/statistics/runs/${string}`> }) {
  const o = r.output,
    rep = o.reproducibility ?? {};
  const [lang, setLang] = useState("python");
  const report = useAction(async (format: string) => {
    const d = await api.post("/reports", { title: r.title, run_ids: [r.id], project_id: r.project_id });
    await api.download(`/reports/${d.id}/download?format=${format}`, `${r.title}.${format}`);
  });
  const code = Object.entries(rep.code).flatMap(([k, v]) => (k !== "note" && v ? [[k, v] as const] : []));
  return (
    <div className="space-y-6">
      <Card
        title={r.title}
        description={`${r.dataset_name ?? "Entered data"} · ${dateTime(r.created_at)} · significance level ${r.alpha}`}
        actions={
          <>
            <Button
              size="sm"
              variant="outline"
              icon={Download}
              pending={report.pending}
              onClick={() => report.run("docx")}
            >
              Word
            </Button>
            <Button
              size="sm"
              variant="outline"
              icon={Download}
              pending={report.pending}
              onClick={() => report.run("pdf")}
            >
              PDF
            </Button>
          </>
        }
      >
        <ErrorNote error={report.error} />
        <h3 className="mb-2 font-semibold">What the result says</h3>
        <ul className="list-disc space-y-1.5 pl-5 text-sm leading-relaxed">
          {o.interpretation.map((x: string) => (
            <li key={x}>{x}</li>
          ))}
        </ul>
      </Card>
      {o.tables.map((t, i) => (
        <Card key={i} title={t.caption}>
          <div className="overflow-hidden rounded-lg border border-border">
            <Table
              caption={t.caption}
              rows={t.rows.map((x) => Object.fromEntries(x.map((v, j) => [String(j), v])))}
              rowKey={(_, j) => String(j)}
              columns={t.columns.map((c: string, j: number) => ({
                key: String(j),
                label: c,
                render: (x: Record<string, unknown>) => show(x[String(j)]),
              }))}
            />
          </div>
          {t.rows_total > t.rows.length && (
            <p className="mt-2 text-sm text-muted-foreground">
              Showing {t.rows.length} of {t.rows_total} rows.
            </p>
          )}
        </Card>
      ))}
      {!!r.figures.length && (
        <div className={`grid gap-6 ${r.figures.length > 1 ? "xl:grid-cols-2" : ""}`}>
          {r.figures.map((f, i) => (
            <Card
              key={f.png}
              title={`Figure ${i + 1}`}
              actions={
                <a className="text-sm text-link underline underline-offset-2 hover:decoration-2" href={f.pdf} download>
                  Download PDF
                </a>
              }
            >
              <figure>
                <img src={f.png} alt={f.caption} className="mx-auto max-h-[30rem] rounded-md bg-paper p-2" />
                <figcaption className="mt-3 text-sm text-muted-foreground">{f.caption}</figcaption>
              </figure>
            </Card>
          ))}
        </div>
      )}
      {(o.chart_problems ?? []).map((x, i) => (
        <Notice key={i} tone="warn">
          {x}
        </Notice>
      ))}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Assumptions">
          {o.assumptions.length ? (
            <ul className="-my-3 divide-y divide-border">
              {o.assumptions.map((a, i) => {
                const s = STATE[a.state] ?? { text: label(a.state), tone: "neutral" as const };
                return (
                  <li key={i} className="py-3 text-sm">
                    <p className="flex flex-wrap items-center gap-2">
                      <span className="font-medium">{a.check}</span>
                      {a.applies_to && <span className="text-muted-foreground">{a.applies_to}</span>}
                      <Badge tone={s.tone}>{s.text}</Badge>
                    </p>
                    {a.values && (
                      <p className="mt-1 text-muted-foreground tabular-nums">
                        {Object.entries(a.values)
                          .filter(([k, v]) => k !== "note" && v !== null)
                          .map(([k, v]) => `${k} = ${typeof v === "number" ? Number(v.toPrecision(3)) : v}`)
                          .join(", ")}
                      </p>
                    )}
                    {!!a.values.note && <p className="mt-1 text-muted-foreground">{String(a.values.note)}</p>}
                  </li>
                );
              })}
            </ul>
          ) : (
            <p className="text-sm text-muted-foreground">
              {o.assumptions_note ?? "No assumption checks were run for this analysis."}
            </p>
          )}
        </Card>
        <Card title="Limitations">
          <ul className="list-disc space-y-1.5 pl-5 text-sm leading-relaxed">
            {o.limitations.map((x: string) => (
              <li key={x}>{x}</li>
            ))}
          </ul>
        </Card>
      </div>
      <Card title="Repeat this analysis" description="The same data and settings give the same result.">
        {!!code.length && (
          <>
            <div className="mb-3 flex gap-1">
              {code.map(([k]) => (
                <Button
                  key={k}
                  size="sm"
                  variant={k === lang ? "primary" : "ghost"}
                  aria-pressed={k === lang}
                  onClick={() => setLang(k)}
                >
                  {({ r: "R", python: "Python", spss: "SPSS" } as Record<string, string>)[k] ?? label(k)}
                </Button>
              ))}
            </div>
            <pre className="overflow-x-auto rounded-lg bg-muted p-4 text-xs leading-relaxed">
              {code.find(([k]) => k === lang)?.[1] ?? code[0][1]}
            </pre>
            {rep.code.note && <p className="mt-2 text-xs text-muted-foreground">{rep.code.note}</p>}
          </>
        )}
        <div className="mt-4">
          <Result data={rep} skip={["code"]} />
        </div>
      </Card>
    </div>
  );
}

function NewRun({ onDone }: { onDone: (id: string) => void }) {
  const tests = useApi("/statistics/tests"),
    docs = useApi("/documents?limit=100&status=ready"),
    projects = useProjects();
  const [family, setFamily] = useState("descriptive"),
    [test, setTest] = useState("descriptives"),
    [doc, setDoc] = useState(""),
    [v, setV] = useState<Record<string, Value>>({});
  const [alpha, setAlpha] = useState("0.05"),
    [project, setProject] = useState(""),
    [profile, setProfile] = useState<Profile | null>(null),
    file = useRef<HTMLInputElement>(null);
  const t = items(tests.data).find((x) => x.id === test);
  const data = items(docs.data).filter((d) => [".csv", ".xlsx"].includes(d.ext));
  const read = useAction(async (id: string) => {
    setProfile(null);
    setV({});
    if (id)
      setProfile(
        (await api.post(`/documents/${id}/analyse`, { kind: "dataset" })).result.profile as unknown as Profile,
      );
  });
  const choose = (id: string) => {
    setDoc(id);
    read.run(id);
  };
  const up = useAction(async (f: File) => {
    const fd = new FormData();
    fd.append("file", f);
    if (project) fd.append("project_id", project);
    let d = await api.post("/documents", fd);
    for (let i = 0; i < 30 && d.status === "processing"; i++) {
      await new Promise((r) => setTimeout(r, 1000));
      d = await api.get(`/documents/${d.id}`);
    }
    docs.reload();
    if (d.status === "ready") choose(d.id);
    else throw new Error(d.error?.message ?? "The file is still being read. Choose it from the list in a moment.");
  });
  const run = useAction(async () => {
    if (!t) return;
    const r = await api.post("/statistics/run", {
      test,
      params: pack(t.params, v),
      document_id: doc,
      alpha: Number(alpha),
      project_id: project || null,
    });
    onDone(r.id);
  });
  const cols: Col[] = useMemo(() => profile?.columns ?? [], [profile]);
  const pick = (id: string) => {
    setTest(id);
    setV({});
    run.setError(null);
  };
  return (
    <Load q={tests} rows={5}>
      {(d) => (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            run.run();
          }}
          className="grid items-start gap-6 lg:grid-cols-[1fr_20rem]"
        >
          <div className="space-y-6">
            <Card title="1. Data">
              <div className="space-y-4">
                <div className="flex flex-wrap items-end gap-3">
                  <Field label="Dataset" className="min-w-56 flex-1">
                    <Select
                      required
                      placeholder={data.length ? "Choose a CSV or Excel file" : "No datasets uploaded yet"}
                      options={data.map((x) => ({ value: x.id, label: x.filename }))}
                      value={doc}
                      onChange={(e) => choose(e.target.value)}
                    />
                  </Field>
                  <Button
                    type="button"
                    variant="outline"
                    icon={FileUp}
                    pending={up.pending}
                    onClick={() => file.current?.click()}
                  >
                    Upload data
                  </Button>
                  <input
                    ref={file}
                    hidden
                    type="file"
                    accept=".csv,.xlsx"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      e.target.value = "";
                      if (f) up.run(f);
                    }}
                  />
                </div>
                <ErrorNote error={up.error ?? read.error ?? docs.error} />
                {read.pending && <Skeleton rows={2} />}
                {profile && (
                  <>
                    <p className="text-sm text-muted-foreground">
                      {profile.provenance?.rows} rows, {cols.length} columns, {profile.complete_rows} complete rows
                      {profile.duplicate_rows ? `, ${profile.duplicate_rows} duplicate rows` : ""}. Data stays on this
                      server.
                    </p>
                    {!!profile.privacy_flags?.length && (
                      <Notice tone="warn" title="Possible personal data">
                        <Result data={profile.privacy_flags} />
                      </Notice>
                    )}
                    <div className="overflow-hidden rounded-lg border border-border">
                      <Table
                        caption="Columns"
                        rows={profile.columns}
                        rowKey={(c) => c.column}
                        columns={[
                          { key: "column", label: "Column" },
                          { key: "kind", label: "Type", render: (c) => label(c.kind) },
                          { key: "missing", label: "Missing", align: "right" },
                          { key: "unique", label: "Distinct", align: "right" },
                          {
                            key: "mean",
                            label: "Mean",
                            align: "right",
                            render: (c) => (c.mean === undefined ? "" : show(c.mean)),
                          },
                          {
                            key: "sd",
                            label: "SD",
                            align: "right",
                            render: (c) => (c.sd === undefined ? "" : show(c.sd)),
                          },
                        ]}
                      />
                    </div>
                  </>
                )}
              </div>
            </Card>
            <Card title="2. Analysis">
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Kind">
                  <Select
                    options={Object.entries<string>(d.families).map(([value, l]) => ({ value, label: l }))}
                    value={family}
                    onChange={(e) => {
                      setFamily(e.target.value);
                      pick(items(d).find((x) => x.family === e.target.value)?.id ?? test);
                    }}
                  />
                </Field>
                <Field label="Test or model">
                  <Select
                    options={items(d)
                      .filter((x) => x.family === family)
                      .map((x) => ({ value: x.id, label: x.name }))}
                    value={test}
                    onChange={(e) => pick(e.target.value)}
                  />
                </Field>
              </div>
              {t?.use && <p className="mt-3 text-sm text-muted-foreground">{t.use}</p>}
            </Card>
            <Card title="3. Settings">
              {!profile ? (
                <p className="text-sm text-muted-foreground">
                  Choose a dataset first, so its columns can be listed here.
                </p>
              ) : (
                <div className="grid gap-4 sm:grid-cols-2">
                  {t?.params.map((p) => (
                    <ParamInput
                      key={test + p.name}
                      p={p}
                      cols={cols}
                      value={v[p.name]}
                      onChange={(x) => setV((o) => ({ ...o, [p.name]: x }))}
                    />
                  ))}
                </div>
              )}
            </Card>
          </div>
          <Card title="Run" className="lg:sticky lg:top-24">
            <div className="space-y-4">
              <Field label="Significance level">
                <Input
                  type="number"
                  required
                  min={0.0001}
                  max={0.5}
                  step="any"
                  value={alpha}
                  onChange={(e) => setAlpha(e.target.value)}
                />
              </Field>
              <Field label="Project (optional)">
                <Select
                  placeholder="No project"
                  options={projects.options}
                  value={project}
                  onChange={(e) => setProject(e.target.value)}
                />
              </Field>
              <ErrorNote error={run.error} />
              <Button type="submit" className="w-full" icon={ChartScatter} disabled={!profile} pending={run.pending}>
                Run analysis
              </Button>
              <p className="text-xs text-muted-foreground">
                Results are computed by the statistics engine, not written by AI.
              </p>
            </div>
          </Card>
        </form>
      )}
    </Load>
  );
}

function History({ open }: { open: (id: string) => void }) {
  const [offset, setOffset] = useState(0);
  const q = useApi(`/statistics/runs${qs({ limit: 25, offset })}`);
  return (
    <Card flush title="Earlier analyses">
      <Load
        q={q}
        empty={
          <Empty icon={ChartScatter} title="No analyses yet">
            Each analysis you run is kept here with its settings.
          </Empty>
        }
      >
        {(d) => (
          <>
            <Table
              caption="Analyses"
              rows={items(d)}
              columns={[
                {
                  key: "title",
                  label: "Analysis",
                  render: (r) => (
                    <button
                      type="button"
                      className="text-left font-medium text-link underline underline-offset-2 hover:decoration-2"
                      onClick={() => open(r.id)}
                    >
                      {r.title}
                    </button>
                  ),
                },
                { key: "dataset_name", label: "Dataset" },
                { key: "created_at", label: "Run", render: (r) => dateTime(r.created_at) },
                {
                  key: "x",
                  label: "",
                  render: (r) => (
                    <Confirm
                      iconOnly
                      icon={Trash2}
                      label="Delete analysis"
                      title="Delete this analysis?"
                      body="The result, its figures and its settings are removed."
                      confirmLabel="Delete"
                      onConfirm={async () => {
                        await api.del(`/statistics/runs/${r.id}`);
                        q.reload();
                      }}
                    />
                  ),
                },
              ]}
            />
            <Pager total={d.total} limit={25} offset={offset} onChange={setOffset} />
          </>
        )}
      </Load>
    </Card>
  );
}

const F = {
  effect: (l: string) => ({ name: "effect", label: l, value: "" }),
  power: { name: "power", label: "Power", value: "0.8" },
  alpha: { name: "alpha", label: "Significance level", value: "0.05" },
};
const DESIGNS: { id: string; label: string; fields: { name: string; label: string; value: string }[] }[] = [
  { id: "t_independent", label: "Two independent groups", fields: [F.effect("Effect size (Cohen's d)")] },
  { id: "t_paired", label: "Paired measurements", fields: [F.effect("Effect size (Cohen's d)")] },
  {
    id: "anova",
    label: "Several groups (ANOVA)",
    fields: [F.effect("Effect size (Cohen's f)"), { name: "groups", label: "Number of groups", value: "3" }],
  },
  { id: "correlation", label: "Correlation", fields: [F.effect("Correlation (r)")] },
  {
    id: "regression",
    label: "Multiple regression",
    fields: [
      F.effect("Effect size (f²)"),
      { name: "tested", label: "Predictors tested", value: "" },
      { name: "predictors", label: "Predictors in the model", value: "" },
    ],
  },
  {
    id: "chi_square",
    label: "Chi-square",
    fields: [F.effect("Effect size (w)"), { name: "df", label: "Degrees of freedom", value: "" }],
  },
  {
    id: "two_proportions",
    label: "Two proportions",
    fields: [
      { name: "p1", label: "First proportion", value: "" },
      { name: "p2", label: "Second proportion", value: "" },
    ],
  },
  {
    id: "survey_proportion",
    label: "Survey estimate",
    fields: [{ name: "margin", label: "Margin of error (0.05 is 5 points)", value: "0.05" }],
  },
  {
    id: "survival",
    label: "Survival",
    fields: [
      { name: "hazard_ratio", label: "Hazard ratio", value: "" },
      { name: "event_rate", label: "Share with the event", value: "" },
    ],
  },
  {
    id: "cluster",
    label: "Cluster trial",
    fields: [
      F.effect("Effect size (Cohen's d)"),
      { name: "cluster_size", label: "People in a cluster", value: "" },
      { name: "icc", label: "Intraclass correlation", value: "" },
    ],
  },
];
function Power() {
  const [id, setId] = useState("t_independent"),
    [v, setV] = useState<Record<string, string>>({}),
    [out, setOut] = useState<AnswerOf<"/statistics/power", "post"> | null>(null);
  const d = DESIGNS.find((x) => x.id === id)!;
  const fields = [...d.fields, F.alpha, ...(id === "survey_proportion" ? [] : [F.power])];
  const run = useAction(async () =>
    setOut(
      await api.post("/statistics/power", {
        design: id as BodyOf<"/statistics/power", "post">["design"],
        options: Object.fromEntries(fields.map((f) => [f.name, Number(v[f.name] ?? f.value)])),
      }),
    ),
  );
  return (
    <div className="grid items-start gap-6 lg:grid-cols-2">
      <Card
        title="How many participants do I need?"
        description="Take the effect size from earlier studies or the smallest effect that matters, and cite where it came from."
      >
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            run.run();
          }}
        >
          <Field label="Design">
            <Select
              options={DESIGNS.map((x) => ({ value: x.id, label: x.label }))}
              value={id}
              onChange={(e) => {
                setId(e.target.value);
                setV({});
                setOut(null);
              }}
            />
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            {fields.map((f) => (
              <Field key={f.name} label={f.label}>
                <Input
                  type="number"
                  step="any"
                  required
                  value={v[f.name] ?? f.value}
                  onChange={(e) => setV({ ...v, [f.name]: e.target.value })}
                />
              </Field>
            ))}
          </div>
          <ErrorNote error={run.error} />
          <Button type="submit" pending={run.pending}>
            Calculate
          </Button>
        </form>
      </Card>
      {out && (
        <Card title="Sample size">
          <Result data={out} skip={["design"]} />
        </Card>
      )}
    </div>
  );
}

function Statistics() {
  const sp = useSearchParams(),
    router = useRouter();
  const id = sp.get("run");
  const [tab, setTab] = useState("new");
  const q = useApi(id ? `/statistics/runs/${id}` : null);
  const open = (x: string) => router.push(`/statistics?run=${x}`);
  useEffect(() => {
    if (id) window.scrollTo({ top: 0 });
  }, [id]);
  if (id)
    return (
      <>
        <PageHeader
          title="Analysis result"
          actions={
            <Button variant="outline" onClick={() => router.push("/statistics")}>
              New analysis
            </Button>
          }
        />
        <Load q={q} rows={6}>
          {(r) => <RunView r={r} />}
        </Load>
      </>
    );
  return (
    <>
      <PageHeader
        title="Statistics"
        description="Run checked statistical tests and models on your own data, with assumptions, limitations and code to repeat them."
      />
      <Tabs
        tabs={[
          { id: "new", label: "New analysis" },
          { id: "history", label: "Earlier analyses" },
          { id: "power", label: "Sample size" },
          { id: "qual", label: "Qualitative coding" },
        ]}
        value={tab}
        onChange={setTab}
      />
      {tab === "new" ? (
        <NewRun onDone={open} />
      ) : tab === "history" ? (
        <History open={open} />
      ) : tab === "power" ? (
        <Power />
      ) : (
        <Qualitative />
      )}
    </>
  );
}
export default function Page() {
  return (
    <Suspense fallback={<Skeleton />}>
      <Statistics />
    </Suspense>
  );
}
