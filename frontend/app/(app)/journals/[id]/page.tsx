"use client";
import type { Shape } from "@/lib/routes";
import { use, useState } from "react";
import { useRouter } from "next/navigation";
import { ExternalLink, Plus, RefreshCw, Trash2 } from "lucide-react";
import { api, items, useAction, useApi } from "@/components/app/client";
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
  Tabs,
  Textarea,
} from "@/components/app/kit";
import { AiOptions, ExportMenu, JobStatus, doiLink, isRunning, useAiChoice } from "@/components/app/research";
import { date, label } from "@/components/app/format";

const VERDICT: Record<string, { tone: "good" | "warn" | "bad" | "neutral"; text: string }> = {
  no_concerns_found: { tone: "good", text: "No concerns found" },
  insufficient_evidence: { tone: "neutral", text: "Not checked enough" },
  caution: { tone: "warn", text: "Caution" },
  serious_concerns: { tone: "bad", text: "Serious concerns" },
};
const STATUS = [
  { value: "found", label: "Found" },
  { value: "shortlisted", label: "Shortlisted" },
  { value: "submitted", label: "Submitted" },
  { value: "rejected", label: "Not for me" },
];
const FORMATS = [
  { value: "docx", label: "Word" },
  { value: "pdf", label: "PDF" },
  { value: "md", label: "Markdown" },
];

function value(v: Shape<"Fact">["value"] | null | undefined): React.ReactNode {
  if (typeof v === "string" && /^https?:\/\//.test(v))
    return (
      <a
        className="break-all text-link underline underline-offset-2 hover:decoration-2"
        href={v}
        target="_blank"
        rel="noopener noreferrer"
      >
        {v}
      </a>
    );
  if (Array.isArray(v)) return v.join(", ");
  if (v && typeof v === "object")
    return "usd" in v
      ? `USD ${Number(v.usd).toLocaleString()}`
      : Object.entries(v)
          .filter(([, x]) => x !== null && x !== "")
          .map(([k, x]) => (k === "dois" ? `${Number(x).toLocaleString()} DOIs` : String(x)))
          .join(", ");
  return typeof v === "number" ? (v > 1900 && v < 2200 ? v : v.toLocaleString()) : String(v);
}

function Checks({
  base,
  j,
  reload,
}: {
  base: `/journal-searches/${string}/journals/${string}`;
  j: Shape<"CandidateOut">;
  reload: () => void;
}) {
  const q = useApi("/journal-searches/questions"),
    [open, setOpen] = useState<Shape<"Question"> | null>(null),
    [f, setF] = useState({ answer: "yes", source: "", note: "" });
  const save = useAction(async () => {
    if (!open) return;
    await api.put(`${base}/checks/${open.id}`, {
      answer: f.answer as "yes" | "no" | "unknown",
      source: f.source || null,
      note: f.note,
    });
    setOpen(null);
    reload();
  });
  const start = (x: Shape<"Question">, c: Shape<"JournalCheck"> | undefined) => {
    save.setError(null);
    setF({ answer: c?.answer ?? "yes", source: c?.source ?? "", note: c?.note ?? "" });
    setOpen(x);
  };
  if (open)
    return (
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          save.run();
        }}
      >
        <p className="font-medium">{open.question}</p>
        <p className="text-sm text-muted-foreground">Where to look: {open.where}</p>
        <Field label="Answer">
          <Select
            options={[
              { value: "yes", label: "Yes" },
              { value: "no", label: "No" },
              { value: "unknown", label: "I could not find out" },
            ]}
            value={f.answer}
            onChange={(e) => setF({ ...f, answer: e.target.value })}
          />
        </Field>
        {f.answer !== "unknown" && (
          <Field label="Page where you saw it">
            <Input
              required
              type="url"
              placeholder="https://"
              value={f.source}
              onChange={(e) => setF({ ...f, source: e.target.value })}
            />
          </Field>
        )}
        <Field label="Note">
          <Input maxLength={1000} value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} />
        </Field>
        <ErrorNote error={save.error} />
        <div className="flex gap-2">
          <Button type="submit" pending={save.pending}>
            Save
          </Button>
          <Button variant="outline" onClick={() => setOpen(null)}>
            Back
          </Button>
        </div>
      </form>
    );
  return (
    <Load q={q} rows={8}>
      {(d) => (
        <ul className="divide-y divide-border">
          {items(d).map((x) => {
            const c = j.checks.find((k) => k.id === x.id);
            return (
              <li key={x.id} className="flex items-start justify-between gap-3 py-3 text-sm">
                <span className="min-w-0">
                  <span className="font-medium">{x.question}</span>
                  {c ? (
                    <span className="mt-0.5 block text-muted-foreground">
                      <a
                        className="break-all text-link underline underline-offset-2 hover:decoration-2"
                        href={c.source ?? undefined}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        Source
                      </a>
                      , {date(c.checked_on)}, {c.by ? `by ${c.by}` : "read automatically"}
                      {c.note ? `. ${c.note}` : ""}
                    </span>
                  ) : (
                    <span className="mt-0.5 block text-muted-foreground">Look at: {x.where}</span>
                  )}
                </span>
                <span className="flex shrink-0 items-center gap-2">
                  {c && <Badge tone={c.answer === x.concern ? "bad" : "good"}>{label(c.answer)}</Badge>}
                  <Button size="sm" variant="outline" onClick={() => start(x, c)}>
                    {c ? "Change" : "Answer"}
                  </Button>
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </Load>
  );
}

function Journal({
  search,
  j,
  labels,
  reload,
}: {
  search: string;
  j: Shape<"CandidateOut">;
  labels: Record<string, string>;
  reload: () => void;
}) {
  const base = `/journal-searches/${search}/journals/${j.id}` as const,
    [open, setOpen] = useState<"" | "checks" | "notes">(""),
    [f, setF] = useState({ note: j.note, scope: j.scope_origin === "researcher" ? j.scope : "" });
  const status = useAction(async (s: string) => {
    await api.patch(base, { status: s as "found" | "shortlisted" | "submitted" | "rejected" });
    reload();
  });
  const save = useAction(async () => {
    await api.patch(base, { note: f.note, ...(f.scope.trim() ? { scope: f.scope } : {}) });
    setOpen("");
    reload();
  });
  const a = j.assessment,
    v = a && VERDICT[a.verdict];
  return (
    <Card>
      <div className="space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <h2 className="font-heading text-lg font-bold">{j.name}</h2>
            <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
              {j.issn && <span>ISSN {j.issn}</span>}
              {v && <Badge tone={v.tone}>{v.text}</Badge>}
              {a && <span>{a.checks_completed} checks answered</span>}
              {!!j.cited_here && <span>You cite it {j.cited_here} times</span>}
            </p>
          </div>
          <Select
            aria-label={`Your decision on ${j.name}`}
            className="w-40"
            options={STATUS}
            value={j.status}
            disabled={status.pending}
            onChange={(e) => status.run(e.target.value)}
          />
        </div>
        <ErrorNote error={status.error} />
        {j.warnings.map((w, i) => (
          <Notice key={i} tone="warn">
            {w.text}{" "}
            <a className="underline" href={w.url ?? undefined} target="_blank" rel="noopener noreferrer">
              {w.source}, {date(w.retrieved_at)}
            </a>
          </Notice>
        ))}
        <p className="text-sm">
          {j.shared_terms.length ? (
            <>
              <span className="font-medium">
                Words you share with its {j.scope_origin === "researcher" ? "scope" : "topics"}:{" "}
              </span>
              {j.shared_terms.join(", ")}
            </>
          ) : (
            "Your text shares no words with its topics."
          )}
        </p>
        {j.ai_fit && (
          <div className="rounded-lg border border-border bg-muted/50 p-4 text-sm">
            <Badge tone="info">Claude&apos;s view, check it yourself</Badge>
            <div className="mt-2 grid gap-3 sm:grid-cols-2">
              {(["for", "against"] as const).map((k) => (
                <div key={k}>
                  <h3 className="font-semibold">{label(k)}</h3>
                  {j.ai_fit?.[k].length ? (
                    <ul className="mt-1 list-disc pl-5">
                      {j.ai_fit[k].map((x: string) => (
                        <li key={x}>{x}</li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-muted-foreground">Nothing named</p>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}
        {!!j.similar.length && (
          <div className="text-sm">
            <h3 className="font-semibold">Similar papers it published</h3>
            <ul className="mt-1 space-y-1">
              {j.similar.map((p) => (
                <li key={p.title}>
                  {p.title}
                  {p.year ? ` (${p.year})` : ""} {doiLink(p.doi)}
                </li>
              ))}
            </ul>
          </div>
        )}
        <details className="text-sm">
          <summary className="cursor-pointer font-medium">All {j.facts.length} facts with their sources</summary>
          <dl className="mt-3 divide-y divide-border border-y border-border">
            {j.facts.map((x, i) => (
              <div key={i} className="grid gap-1 py-2 sm:grid-cols-[11rem_1fr_auto] sm:gap-4">
                <dt className="text-muted-foreground">{labels[x.id] ?? label(x.id)}</dt>
                <dd className="min-w-0 break-words">{value(x.value)}</dd>
                <dd className="text-muted-foreground">
                  <a
                    className="inline-flex items-center gap-1 text-link underline underline-offset-2 hover:decoration-2"
                    href={x.url ?? undefined}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    {x.source}
                    <ExternalLink className="size-3" aria-hidden />
                  </a>
                  , {date(x.retrieved_at)}
                </dd>
              </div>
            ))}
          </dl>
        </details>
        {j.note && (
          <p className="text-sm whitespace-pre-wrap">
            <span className="font-medium">Your note: </span>
            {j.note}
          </p>
        )}
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="outline" onClick={() => setOpen("checks")}>
            Check this journal
          </Button>
          <Button size="sm" variant="outline" onClick={() => setOpen("notes")}>
            Note and scope
          </Button>
        </div>
      </div>
      <Modal wide open={open === "checks"} onClose={() => setOpen("")} title={`Can you trust ${j.name}?`}>
        {a?.issn_note && (
          <div className="mb-3">
            <Notice tone="warn">{a.issn_note}</Notice>
          </div>
        )}
        <Checks base={base} j={j} reload={reload} />
      </Modal>
      <Modal open={open === "notes"} onClose={() => setOpen("")} title={j.name}>
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            save.run();
          }}
        >
          <Field label="Your note">
            <Textarea maxLength={5000} value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} />
          </Field>
          <Field
            label="Aims and scope"
            hint="Copy it from the journal's own page. The shared words are then found in it instead of in the topics of its articles."
          >
            <Textarea
              rows={7}
              maxLength={20000}
              value={f.scope}
              onChange={(e) => setF({ ...f, scope: e.target.value })}
            />
          </Field>
          <ErrorNote error={save.error} />
          <Button type="submit" pending={save.pending}>
            Save
          </Button>
        </form>
      </Modal>
    </Card>
  );
}

export default function Search({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params),
    q = useApi(`/journal-searches/${id}`),
    router = useRouter(),
    choice = useAiChoice(),
    [tab, setTab] = useState("all"),
    [open, setOpen] = useState<"" | "again" | "add">(""),
    [which, setWhich] = useState(""),
    [short, setShort] = useState(false);
  const run = useAction(async () => {
    await api.post(`/journal-searches/${id}/run`, choice.v);
    setOpen("");
    q.reload();
  });
  const add = useAction(async () => {
    const issn = /^\d{4}-?\d{3}[\dxX]$/.test(which.trim());
    await api.post(`/journal-searches/${id}/journals`, issn ? { issn: which.trim() } : { name: which.trim() });
    setOpen("");
    setWhich("");
    q.reload();
  });
  return (
    <Load page={{ href: "/journals", label: "Journal Finder" }} q={q} rows={6}>
      {(x) => {
        const of = (s: string) => x.journals.filter((j) => (s === "all" ? j.status !== "rejected" : j.status === s)),
          rows = of(tab),
          lost = [...new Set(x.requests.filter((r) => !["ok", "not found"].includes(r.status)).map((r) => r.service))];
        return (
          <>
            <PageHeader
              back={{ href: "/journals", label: "Journal Finder" }}
              title={x.title}
              description={`Search words sent out: ${x.query}`}
              actions={
                <>
                  <Button variant="outline" icon={Plus} onClick={() => setOpen("add")}>
                    Add a journal
                  </Button>
                  <Button
                    variant="outline"
                    icon={RefreshCw}
                    disabled={isRunning(x.job)}
                    onClick={() => setOpen("again")}
                  >
                    Search again
                  </Button>
                  <Confirm
                    icon={Trash2}
                    size="md"
                    label="Delete"
                    title="Delete this search?"
                    body="Your checks and notes on its journals are deleted as well."
                    onConfirm={async () => {
                      await api.del(`/journal-searches/${id}`);
                      router.push("/journals");
                    }}
                  />
                </>
              }
            />
            <div className="mb-6 space-y-3">
              <JobStatus job={x.job} reload={q.reload} working="Looking for journals" />
              {!!lost.length && (
                <Notice tone="warn">
                  These services did not answer for some journals, so facts can be missing: {lost.join(", ")}.
                </Notice>
              )}
              {!!x.journals.length && <Notice>{x.note}</Notice>}
            </div>
            {!!x.journals.length && (
              <div className="mb-4 flex flex-wrap items-end gap-3">
                <ExportMenu
                  path={`/journal-searches/${id}/report${short ? "?shortlist=true" : ""}`}
                  name="journals"
                  formats={FORMATS}
                />
                <div className="pb-2.5">
                  <Check label="Shortlist only" checked={short} onChange={(e) => setShort(e.target.checked)} />
                </div>
              </div>
            )}
            {!!x.journals.length && (
              <Tabs
                value={tab}
                onChange={setTab}
                tabs={[
                  ["all", "All"],
                  ["shortlisted", "Shortlist"],
                  ["submitted", "Submitted"],
                  ["rejected", "Not for me"],
                ].map(([k, l]) => ({ id: k, label: `${l} (${of(k).length})` }))}
              />
            )}
            <div className="space-y-4">
              {rows.length
                ? rows.map((j) => <Journal key={j.id} search={id} j={j} labels={x.labels} reload={q.reload} />)
                : !isRunning(x.job) && (
                    <Card>
                      <Empty title={x.journals.length ? "None here" : "No journals found"}>
                        {!x.journals.length && "Try other search words, or add a journal by its ISSN."}
                      </Empty>
                    </Card>
                  )}
            </div>
            <Modal open={open === "again"} onClose={() => setOpen("")} title="Search again">
              <div className="space-y-4">
                <p className="text-sm text-muted-foreground">
                  All facts are read again. Journals that you decided on, checked or added are kept.
                </p>
                <AiOptions choice={choice} label="Let Claude say what speaks for and against each journal." />
                <ErrorNote error={run.error} />
                <Button disabled={!choice.ready} pending={run.pending} onClick={() => run.run()}>
                  Search
                </Button>
              </div>
            </Modal>
            <Modal open={open === "add"} onClose={() => setOpen("")} title="Add a journal">
              <form
                className="space-y-4"
                onSubmit={(e) => {
                  e.preventDefault();
                  add.run();
                }}
              >
                <Field label="ISSN or exact name">
                  <Input
                    required
                    minLength={2}
                    maxLength={500}
                    placeholder="1234-5678"
                    value={which}
                    onChange={(e) => setWhich(e.target.value)}
                  />
                </Field>
                <ErrorNote error={add.error} />
                <Button type="submit" pending={add.pending}>
                  Add
                </Button>
              </form>
            </Modal>
          </>
        );
      }}
    </Load>
  );
}
