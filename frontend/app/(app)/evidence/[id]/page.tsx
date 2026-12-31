"use client";
import { use, useState } from "react";
import { ListPlus, Plus, RefreshCw, ScanSearch, Trash2 } from "lucide-react";
import { type AnswerOf, api, type BodyOf, items, qs, type Shape, useAction, useApi } from "@/components/app/client";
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
  Pager,
  Select,
  Tabs,
  Textarea,
  show,
} from "@/components/app/kit";
import { STANDING, StandingBadge } from "@/components/app/evidence";
import { Consent, ExportMenu, doiLink } from "@/components/app/research";
import { date, dateTime, label, num } from "@/components/app/format";

type Base = `/projects/${string}/evidence`;
type LinkIn = BodyOf<`${Base}/claims/${string}/links`, "post">;
type EditIn = BodyOf<`${Base}/claims/${string}`, "patch">;
type ClaimIn = BodyOf<`${Base}/claims`, "post">;
type JudgeIn = BodyOf<`${Base}/claims/${string}/judge`, "post">;
type Looked = AnswerOf<`${Base}/claims/${string}/look`, "post">;
type ClaimData = Shape<"ClaimOut">;

const KIND = [
  { value: "evidence", label: "Fact from a source" },
  { value: "interpretation", label: "My interpretation" },
  { value: "hypothesis", label: "Hypothesis" },
  { value: "assumption", label: "Assumption" },
];
const RELATION = [
  { value: "supports", label: "Supports the claim" },
  { value: "contradicts", label: "Contradicts the claim" },
  { value: "context", label: "Background" },
];
const WHERE: Record<string, { text: string; tone: "good" | "warn" | "bad" | "neutral" }> = {
  on_page: { text: "Words found on this page", tone: "good" },
  found_no_page: { text: "Words found", tone: "good" },
  other_page: { text: "Words are on another page", tone: "warn" },
  not_found: { text: "Words not in the source", tone: "bad" },
  not_checked: { text: "Not looked up", tone: "neutral" },
  no_quote: { text: "No quotation", tone: "neutral" },
};
const FROM = [
  { value: "chapter", label: "Thesis chapter" },
  { value: "proposal", label: "Proposal" },
  { value: "gaps", label: "Gap analysis" },
  { value: "finding", label: "Saved finding" },
  { value: "team", label: "AI Research Team report" },
];
const LISTS = {
  chapter: (p: string) => `/projects/${p}/chapters?limit=100` as const,
  proposal: (p: string) => `/proposals?project_id=${p}&limit=100` as const,
  gaps: (p: string) => `/gap-analyses?project_id=${p}&limit=100` as const,
  finding: (p: string) => `/projects/${p}/findings?limit=100` as const,
  team: (p: string) => `/team-runs?project_id=${p}&limit=100` as const,
} as const;
type Source = keyof typeof LISTS;
const FORMATS = [
  { value: "docx", label: "Word" },
  { value: "pdf", label: "PDF" },
  { value: "md", label: "Markdown" },
  { value: "json", label: "Data (JSON)" },
];
const BAD = ["retracted", "mismatch", "not_found"];

const LINK = {
  relation: "supports",
  from: "reference",
  reference_id: "",
  document_id: "",
  citation: "",
  url: "",
  page: "",
  quote: "",
};
function AddLink({ base, project, claim, done }: { base: Base; project: string; claim: string; done: () => void }) {
  const [f, setF] = useState(LINK),
    refs = useApi(`/projects/${project}/references?limit=100`),
    docs = useApi(`/documents?project_id=${project}&limit=100`),
    set = (k: keyof typeof LINK) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const save = useAction(async () => {
    await api.post(`${base}/claims/${claim}/links`, {
      relation: f.relation as LinkIn["relation"],
      page: f.page,
      quote: f.quote,
      ...(f.from === "other"
        ? { citation: f.citation, url: f.url || null }
        : { reference_id: f.reference_id || null, document_id: f.document_id || null }),
    });
    done();
  });
  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        save.run();
      }}
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="What does it do?">
          <Select options={RELATION} value={f.relation} onChange={set("relation")} />
        </Field>
        <Field label="Source">
          <Select
            options={[
              { value: "reference", label: "A reference or file of this project" },
              { value: "other", label: "Another source" },
            ]}
            value={f.from}
            onChange={set("from")}
          />
        </Field>
      </div>
      {f.from === "other" ? (
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Source, as you would cite it">
            <Input required maxLength={600} value={f.citation} onChange={set("citation")} />
          </Field>
          <Field label="Address">
            <Input type="url" placeholder="https://" value={f.url} onChange={set("url")} />
          </Field>
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Reference">
            <Select
              required={!f.document_id}
              placeholder="None"
              options={items(refs.data).map((r) => ({
                value: r.id,
                label: `${r.title.slice(0, 90)}${r.year ? ` (${r.year})` : ""}`,
              }))}
              value={f.reference_id}
              onChange={set("reference_id")}
            />
          </Field>
          <Field label="Its file" hint="Lets NexScholar look the words up.">
            <Select
              required={!f.reference_id}
              placeholder="None"
              options={items(docs.data).map((d) => ({ value: d.id, label: d.title || d.filename }))}
              value={f.document_id}
              onChange={set("document_id")}
            />
          </Field>
        </div>
      )}
      <Field label="The words of the source" hint="Copy them exactly, whole sentences where you can.">
        <Textarea rows={4} maxLength={4000} value={f.quote} onChange={set("quote")} />
      </Field>
      <Field label="Page" className="max-w-32">
        <Input maxLength={30} value={f.page} onChange={set("page")} />
      </Field>
      <ErrorNote error={save.error} />
      <Button type="submit" pending={save.pending}>
        Add
      </Button>
    </form>
  );
}

function Look({ base, project, claim, done }: { base: Base; project: string; claim: string; done: () => void }) {
  const docs = useApi(`/documents?project_id=${project}&limit=100`),
    [picked, setPicked] = useState<string[]>([]),
    [agree, setAgree] = useState(false),
    [res, setRes] = useState<Looked | null>(null),
    [added, setAdded] = useState<number[]>([]);
  const run = useAction(async () => {
    setAdded([]);
    setRes(await api.post(`${base}/claims/${claim}/look`, { document_ids: picked, ai_consent: agree }));
  });
  const add = useAction(async (x: Looked["passages"][number], i: number) => {
    await api.post(`${base}/claims/${claim}/links`, {
      relation: x.relation as LinkIn["relation"],
      document_id: x.document_id,
      page: x.page,
      quote: x.quote,
    });
    setAdded((a) => [...a, i]);
    done();
  });
  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground">
        Claude looks in your files for passages that support the claim and for passages that contradict it. A passage
        that is not in the file is thrown away. You decide what is added.
      </p>
      <Load q={docs} rows={2} empty={<Notice>Upload the papers to this project first.</Notice>}>
        {(d) => (
          <div className="max-h-48 space-y-2 overflow-y-auto rounded-lg border border-border p-3">
            {items(d)
              .filter((x) => x.status === "ready")
              .map((x) => (
                <Check
                  key={x.id}
                  label={x.title || x.filename}
                  disabled={!picked.includes(x.id) && picked.length > 4}
                  checked={picked.includes(x.id)}
                  onChange={(e) => setPicked(e.target.checked ? [...picked, x.id] : picked.filter((k) => k !== x.id))}
                />
              ))}
          </div>
        )}
      </Load>
      <Consent value={agree} onChange={setAgree} />
      <ErrorNote error={run.error} />
      <Button disabled={!agree || !picked.length} pending={run.pending} onClick={() => run.run()}>
        Look for passages
      </Button>
      {res && (
        <>
          <p className="text-sm text-muted-foreground">
            {res.passages.length} found.
            {res.dropped ? ` ${res.dropped} were thrown away, because their words are not in the file.` : ""}
            {res.read_in_part.length ? ` Only the first part was read of: ${res.read_in_part.join(", ")}.` : ""}
          </p>
          <ErrorNote error={add.error} />
          <ul className="space-y-3">
            {res.passages.map((x, i) => (
              <li key={i} className="rounded-lg border border-border p-3 text-sm">
                <Badge tone={x.relation === "supports" ? "good" : "bad"}>
                  {x.relation === "supports" ? "Supports" : "Contradicts"}
                </Badge>
                <blockquote className="mt-2 font-document">“{x.quote}”</blockquote>
                <p className="mt-1 text-muted-foreground">
                  {x.title}
                  {x.page ? `, p. ${x.page}` : ""}. {x.why}
                </p>
                <Button
                  className="mt-2"
                  size="sm"
                  variant="outline"
                  disabled={added.includes(i)}
                  pending={add.pending}
                  onClick={() => add.run(x, i)}
                >
                  {added.includes(i) ? "Added" : "Add"}
                </Button>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

function Edit({ base, c, done }: { base: Base; c: ClaimData; done: () => void }) {
  const o = c.opposing_search ?? { where: "", date: "", result: "" },
    [f, setF] = useState({
      text: c.text,
      kind: c.kind,
      confidence: c.confidence ?? "",
      why: c.why,
      based_on: c.based_on.join(", "),
      reason: "",
      ...o,
    }),
    set = (k: string) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const save = useAction(async () => {
    await api.patch(`${base}/claims/${c.label}`, {
      text: f.text,
      kind: f.kind as EditIn["kind"],
      confidence: (f.confidence || null) as EditIn["confidence"],
      why: f.why,
      based_on: f.based_on
        .split(/[\s,;]+/)
        .filter(Boolean)
        .map((x: string) => x.toUpperCase()),
      reason: f.reason,
      ...(f.where && f.date && f.result ? { opposing_search: { where: f.where, date: f.date, result: f.result } } : {}),
    });
    done();
  });
  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        save.run();
      }}
    >
      <Field label="Claim">
        <Textarea required minLength={5} maxLength={5000} value={f.text} onChange={set("text")} />
      </Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="What it is">
          <Select options={KIND} value={f.kind} onChange={set("kind")} />
        </Field>
        <Field label="Your confidence">
          <Select
            placeholder="Not stated"
            options={["high", "moderate", "low"].map((x) => ({ value: x, label: label(x) }))}
            value={f.confidence}
            onChange={set("confidence")}
          />
        </Field>
      </div>
      <Field label="Your reasoning">
        <Textarea rows={3} maxLength={4000} value={f.why} onChange={set("why")} />
      </Field>
      <Field label="Rests on these claims" hint="For example: C1, C4">
        <Input value={f.based_on} onChange={set("based_on")} />
      </Field>
      <fieldset className="space-y-3 rounded-lg border border-border p-4">
        <legend className="px-1 text-sm font-medium">Where you looked for contrary evidence</legend>
        <div className="grid gap-3 sm:grid-cols-[1fr_11rem]">
          <Input
            aria-label="Where you looked"
            placeholder="Database and search words"
            value={f.where}
            onChange={set("where")}
          />
          <Input aria-label="Date of the search" type="date" value={f.date} onChange={set("date")} />
        </div>
        <Input aria-label="What you found" placeholder="What you found" value={f.result} onChange={set("result")} />
      </fieldset>
      <Field label="Why do you change it?" hint="Kept in the history. A changed claim has to be confirmed again.">
        <Input required minLength={5} maxLength={1000} value={f.reason} onChange={set("reason")} />
      </Field>
      <ErrorNote error={save.error} />
      <Button type="submit" pending={save.pending}>
        Save
      </Button>
    </form>
  );
}

function Judge({ base, c, done }: { base: Base; c: ClaimData; done: () => void }) {
  const against = c.evidence.some((x) => x.relation === "contradicts"),
    [f, setF] = useState({ outcome: "supports", reason: "" });
  const save = useAction(async () => {
    await api.post(`${base}/claims/${c.label}/judge`, { ...f, outcome: f.outcome as JudgeIn["outcome"] });
    done();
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
        Do this after you have read the passage in its context. Your name and the date are kept with your verdict.
      </p>
      <Field label="What did you find?">
        <Select
          options={[
            { value: "supports", label: "The source supports the claim" },
            { value: "partly", label: "It supports only a part of it" },
            { value: "does_not_support", label: "It does not support the claim" },
            ...(against ? [{ value: "contradiction_answered", label: "The contradicting evidence is answered" }] : []),
          ]}
          value={f.outcome}
          onChange={(e) => setF({ ...f, outcome: e.target.value })}
        />
      </Field>
      <Field label="Reason">
        <Textarea
          required
          minLength={10}
          maxLength={2000}
          value={f.reason}
          onChange={(e) => setF({ ...f, reason: e.target.value })}
        />
      </Field>
      <ErrorNote error={save.error} />
      <Button type="submit" pending={save.pending}>
        Record my verdict
      </Button>
    </form>
  );
}

function Claim({
  base,
  project,
  c,
  edits,
  judges,
  reload,
}: {
  base: Base;
  project: string;
  c: ClaimData;
  edits: boolean;
  judges: boolean;
  reload: () => void;
}) {
  const [open, setOpen] = useState<"" | "link" | "look" | "edit" | "judge" | "history">(""),
    close = () => {
      setOpen("");
      reload();
    };
  const chain = useApi(open === "history" ? `${base}/claims/${c.label}` : null);
  return (
    <Card>
      <div className="space-y-4">
        <div>
          <p className="mb-2 flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
            {c.label}
            <StandingBadge value={c.standing} />
            {c.origin === "model" && <Badge tone="warn">Written by AI</Badge>}
            {c.confidence && <Badge>Confidence: {c.confidence}</Badge>}
            {c.confirmed_by && <span>Confirmed by {c.confirmed_by}</span>}
          </p>
          <h2 className="leading-snug font-semibold">{c.text}</h2>
          {c.reason && <p className="mt-1 text-sm text-muted-foreground">{c.reason}</p>}
        </div>
        {c.notes.map((n) => (
          <Notice key={n.kind} tone="warn">
            {n.why} {n.text}
          </Notice>
        ))}
        {c.confirmation_out_of_date && (
          <Notice tone="warn">The claim or its evidence changed after it was confirmed.</Notice>
        )}
        {!!c.weak_basis.length && (
          <Notice tone="warn">It rests on claims that are not confirmed: {c.weak_basis.join(", ")}.</Notice>
        )}
        {!!c.evidence.length && (
          <ul className="space-y-3">
            {c.evidence.map((x) => (
              <li key={x.id} className="rounded-lg border border-border p-3 text-sm">
                <div className="flex items-start justify-between gap-3">
                  <p className="flex flex-wrap items-center gap-2">
                    <Badge tone={x.relation === "supports" ? "good" : x.relation === "contradicts" ? "bad" : "neutral"}>
                      {label(x.relation)}
                    </Badge>
                    <Badge tone={WHERE[x.location].tone}>
                      {WHERE[x.location].text}
                      {x.location === "other_page" ? `: ${x.found_on.join(", ")}` : ""}
                    </Badge>
                    {x.source_status && BAD.includes(x.source_status) && (
                      <Badge tone="bad">Source: {x.source_status.replace("_", " ")}</Badge>
                    )}
                    {x.source_status === "verified" && <Badge tone="good">Source checked</Badge>}
                  </p>
                  {edits && (
                    <Confirm
                      iconOnly
                      icon={Trash2}
                      label="Remove this evidence"
                      title="Remove this evidence?"
                      body="The history of the claim keeps a note of it."
                      onConfirm={async () => {
                        await api.del(`${base}/claims/${c.label}/links/${x.id}`);
                        reload();
                      }}
                    />
                  )}
                </div>
                {x.quote && <blockquote className="mt-2 font-document leading-relaxed">“{x.quote}”</blockquote>}
                <p className="mt-1 text-muted-foreground">
                  {x.citation}
                  {x.page ? `, p. ${x.page}` : ""}{" "}
                  {x.doi ? (
                    doiLink(x.doi)
                  ) : x.url ? (
                    <a
                      className="break-all text-link underline underline-offset-2 hover:decoration-2"
                      href={x.url}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      {x.url}
                    </a>
                  ) : null}
                </p>
              </li>
            ))}
          </ul>
        )}
        {!!c.places.length && (
          <p className="text-sm text-muted-foreground">Used in: {c.places.map((p) => p.title).join("; ")}</p>
        )}
        <div className="flex flex-wrap gap-2">
          {edits && (
            <>
              <Button size="sm" variant="outline" onClick={() => setOpen("link")}>
                Add evidence
              </Button>
              <Button size="sm" variant="outline" onClick={() => setOpen("look")}>
                Look in my files
              </Button>
            </>
          )}
          {judges && (
            <Button size="sm" variant="outline" onClick={() => setOpen("judge")}>
              Record a verdict
            </Button>
          )}
          {edits && (
            <Button size="sm" variant="ghost" onClick={() => setOpen("edit")}>
              Edit
            </Button>
          )}
          <Button size="sm" variant="ghost" onClick={() => setOpen("history")}>
            History
          </Button>
          {edits && (
            <Confirm
              variant="ghost"
              label="Delete"
              title={`Delete ${c.label}?`}
              body="Its evidence, verdicts and history are deleted as well."
              onConfirm={async () => {
                await api.del(`${base}/claims/${c.label}`);
                reload();
              }}
            />
          )}
        </div>
      </div>
      <Modal wide open={open === "link"} onClose={() => setOpen("")} title="Add evidence">
        <AddLink base={base} project={project} claim={c.label} done={close} />
      </Modal>
      <Modal wide open={open === "look"} onClose={() => setOpen("")} title="Look in my files">
        <Look base={base} project={project} claim={c.label} done={reload} />
      </Modal>
      <Modal wide open={open === "edit"} onClose={() => setOpen("")} title={`Edit ${c.label}`}>
        <Edit base={base} c={c} done={close} />
      </Modal>
      <Modal open={open === "judge"} onClose={() => setOpen("")} title="Record your verdict">
        <Judge base={base} c={c} done={close} />
      </Modal>
      <Modal wide open={open === "history"} onClose={() => setOpen("")} title={`History of ${c.label}`}>
        <Load q={chain} rows={3}>
          {(d) => (
            <div className="space-y-5 text-sm">
              {(
                [
                  ["Rests on", d.rests_on],
                  ["Other claims rest on it", d.used_by],
                ] as const
              ).map(
                ([t, l]) =>
                  !!l.length && (
                    <div key={t}>
                      <h3 className="font-semibold">{t}</h3>
                      <ul className="mt-1 space-y-1">
                        {l.map((x) => (
                          <li key={x.label} className="flex flex-wrap items-center gap-2">
                            {x.label}. {x.text}
                            <StandingBadge value={x.standing} />
                          </li>
                        ))}
                      </ul>
                    </div>
                  ),
              )}
              {d.opposing_search && (
                <p>
                  Contrary evidence was looked for in {d.opposing_search.where} on {date(d.opposing_search.date)}:{" "}
                  {d.opposing_search.result}
                </p>
              )}
              <ul className="divide-y divide-border border-y border-border">
                {[
                  ...d.history.map((h) => ({
                    at: h.at,
                    by: h.by,
                    what: h.why,
                    sub: Object.entries(h.changes)
                      .map(([k, v]) => `${label(k)}: ${show(v[0])} to ${show(v[1])}`)
                      .join(". "),
                  })),
                  ...d.confirmations.map((h) => ({ at: h.at, by: h.by, what: label(h.outcome), sub: h.reason })),
                ]
                  .sort((a, b) => b.at.localeCompare(a.at))
                  .map((h, i) => (
                    <li key={i} className="py-3">
                      <p className="font-medium">{h.what}</p>
                      <p className="text-muted-foreground">{h.sub}</p>
                      <p className="text-xs text-muted-foreground">
                        {h.by}, {dateTime(h.at)}
                      </p>
                    </li>
                  ))}
                <li className="py-3 text-muted-foreground">
                  Added by {d.author_name}, {dateTime(d.created_at)}
                </li>
              </ul>
            </div>
          )}
        </Load>
      </Modal>
    </Card>
  );
}

const titleOf = (x: { title?: string | null; question?: string; objective?: string }) =>
  x.title || x.question || x.objective || "Untitled";
function Collect({ base, project, done }: { base: Base; project: string; done: () => void }) {
  const [kind, setKind] = useState<Source>("chapter"),
    [id, setId] = useState(""),
    list = useApi(LISTS[kind](project)),
    q = useApi(id ? `${base}/candidates${qs({ kind, id })}` : null),
    [picked, setPicked] = useState<string[]>([]),
    [res, setRes] = useState<AnswerOf<`${Base}/collect`, "post"> | null>(null);
  const go = useAction(async () => {
    setRes(await api.post(`${base}/collect`, { kind, id, keys: picked }));
    setPicked([]);
    q.reload();
    done();
  });
  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground">
        Shows statements that name a source, and statements with figures that name none. No AI is used. You choose what
        goes into the record.
      </p>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="From">
          <Select
            options={FROM}
            value={kind}
            onChange={(e) => {
              setKind(e.target.value as Source);
              setId("");
              setPicked([]);
              setRes(null);
            }}
          />
        </Field>
        <Field label="Which one">
          <Select
            placeholder={
              list.data ? (items(list.data).length ? "Choose" : "There is none in this project") : "Loading…"
            }
            options={items(list.data).map((x) => ({
              value: x.id,
              label: titleOf(x).slice(0, 90),
            }))}
            value={id}
            onChange={(e) => {
              setId(e.target.value);
              setPicked([]);
              setRes(null);
            }}
          />
        </Field>
      </div>
      <ErrorNote error={list.error} />
      {res && (
        <Notice tone="good">
          {res.added} claims were added.
          {res.already_here ? ` ${res.already_here} were here already and got a further place.` : ""}
        </Notice>
      )}
      {id && (
        <Load
          q={q}
          empty={<p className="text-sm text-muted-foreground">No statement with a source or a figure was found.</p>}
        >
          {(d) => {
            const free = items(d).filter((x) => !x.here_as);
            return (
              <>
                <Check
                  label={`Choose all ${free.length}`}
                  disabled={!free.length}
                  checked={!!free.length && picked.length === free.length}
                  onChange={(e) => setPicked(e.target.checked ? free.map((x) => x.key) : [])}
                />
                <ul className="max-h-80 divide-y divide-border overflow-y-auto rounded-lg border border-border px-3">
                  {items(d).map((x) => (
                    <li key={x.key} className="py-2.5">
                      <Check
                        disabled={!!x.here_as}
                        checked={!!x.here_as || picked.includes(x.key)}
                        onChange={(e) =>
                          setPicked(e.target.checked ? [...picked, x.key] : picked.filter((k) => k !== x.key))
                        }
                        label={
                          <>
                            {x.text}
                            <span className="mt-1 flex flex-wrap gap-1.5">
                              {x.here_as ? (
                                <Badge>In the record as {x.here_as}</Badge>
                              ) : (
                                <Badge tone={x.sources ? "good" : "warn"}>
                                  {x.sources ? `${x.sources} ${x.sources === 1 ? "source" : "sources"}` : "No source"}
                                </Badge>
                              )}
                              {x.missing.map((m: string) => (
                                <Badge key={m} tone="bad">
                                  Not in your references: {m}
                                </Badge>
                              ))}
                              {x.origin === "model" && <Badge tone="warn">Written by AI</Badge>}
                            </span>
                          </>
                        }
                      />
                    </li>
                  ))}
                </ul>
                <ErrorNote error={go.error} />
                <Button disabled={!picked.length} pending={go.pending} onClick={() => go.run()}>
                  Add {picked.length || ""} to the record
                </Button>
              </>
            );
          }}
        </Load>
      )}
    </div>
  );
}

export default function Record({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params),
    base = `/projects/${id}/evidence` as const,
    [tab, setTab] = useState("all"),
    [find, setFind] = useState(""),
    [offset, setOffset] = useState(0),
    [open, setOpen] = useState<"" | "add" | "collect">(""),
    [f, setF] = useState({ text: "", kind: "evidence" }),
    [res, setRes] = useState<AnswerOf<`${Base}/check`, "post"> | null>(null);
  const q = useApi(`${base}${qs({ standing: tab === "all" ? "" : tab, q: find, limit: 25, offset })}`),
    [d, setD] = useState<AnswerOf<Base> | null>(null);
  if (q.data && q.data !== d) setD(q.data);
  const add = useAction(async () => {
    await api.post(`${base}/claims`, { ...f, kind: f.kind as ClaimIn["kind"] });
    setOpen("");
    setF({ text: "", kind: "evidence" });
    q.reload();
  });
  const check = useAction(async (online: boolean) => {
    setRes(await api.post(`${base}/check${online ? "?online=true" : ""}`));
    q.reload();
  });
  return (
    <Load page={{ href: "/evidence", label: "Evidence Intelligence" }} q={d ? { ...q, data: d } : q} rows={6}>
      {(x) => {
        const edits = ["owner", "editor"].includes(x.access),
          s = x.summary;
        return (
          <>
            <PageHeader
              back={{ href: "/evidence", label: "Evidence Intelligence" }}
              title={x.project_title}
              description={s.note}
              actions={
                <>
                  {edits && (
                    <>
                      <Button icon={Plus} onClick={() => setOpen("add")}>
                        Add a claim
                      </Button>
                      <Button variant="outline" icon={ListPlus} onClick={() => setOpen("collect")}>
                        Collect claims
                      </Button>
                    </>
                  )}
                  {s.claims > 0 && <ExportMenu path={`${base}/report`} name="evidence" formats={FORMATS} />}
                </>
              }
            />
            {edits && s.claims > 0 && (
              <div className="mb-6 space-y-3">
                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    icon={RefreshCw}
                    pending={check.pending}
                    onClick={() => check.run(false)}
                  >
                    Look up all quotations
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    icon={ScanSearch}
                    disabled={check.pending}
                    onClick={() => check.run(true)}
                  >
                    Check sources for retractions
                  </Button>
                  <span className="text-sm text-muted-foreground">
                    The second one sends the DOIs of your sources to Crossref.
                  </span>
                </div>
                <ErrorNote error={check.error} />
                {res && (
                  <Notice tone={res.sources_not_reached || res.to_look_at.length ? "warn" : "good"} title="Checked">
                    {res.sources_checked ? `${res.sources_checked} sources were compared with the registry. ` : ""}
                    {res.sources_not_reached
                      ? `${res.sources_not_reached} could not be reached and keep their earlier state. `
                      : ""}
                    {res.to_look_at.length ? (
                      <ul className="mt-1 list-disc pl-5">
                        {res.to_look_at.map((n, i) => (
                          <li key={i}>
                            {n.label}: {n.why} “{n.text}”
                          </li>
                        ))}
                      </ul>
                    ) : (
                      "No left-out words were noticed."
                    )}
                  </Notice>
                )}
                {(s.no_source > 0 || s.contrary_not_looked_for > 0) && (
                  <Notice>
                    {s.no_source > 0 && `Factual claims without a source: ${num(s.no_source)}. `}
                    {s.contrary_not_looked_for > 0 &&
                      `Claims without a recorded search for contrary evidence: ${num(s.contrary_not_looked_for)}.`}
                  </Notice>
                )}
              </div>
            )}
            <Tabs
              value={tab}
              onChange={(t) => {
                setTab(t);
                setOffset(0);
              }}
              tabs={[
                { id: "all", label: `All (${s.claims})` },
                ...Object.entries(STANDING).map(([k, v]) => ({ id: k, label: `${v.text} (${s.by_standing[k]})` })),
              ]}
            />
            {s.claims > 0 && (
              <Input
                aria-label="Search the claims"
                className="mb-4 max-w-sm"
                placeholder="Search the claims"
                value={find}
                onChange={(e) => {
                  setFind(e.target.value);
                  setOffset(0);
                }}
              />
            )}
            <div className="space-y-4">
              {x.items.length ? (
                x.items.map((c) => (
                  <Claim
                    key={c.id}
                    base={base}
                    project={id}
                    c={c}
                    edits={edits}
                    judges={x.access !== "viewer"}
                    reload={q.reload}
                  />
                ))
              ) : (
                <Card>
                  <Empty title={s.claims ? "None here" : "The record is empty"}>
                    {!s.claims && "Collect the claims of a chapter, a gap analysis or a report, or add one yourself."}
                  </Empty>
                </Card>
              )}
              <Pager total={x.total} limit={25} offset={offset} onChange={setOffset} />
            </div>
            <Modal open={open === "add"} onClose={() => setOpen("")} title="Add a claim">
              <form
                className="space-y-4"
                onSubmit={(e) => {
                  e.preventDefault();
                  add.run();
                }}
              >
                <Field label="Claim" hint="One statement, as it stands in your text.">
                  <Textarea
                    required
                    minLength={5}
                    maxLength={5000}
                    value={f.text}
                    onChange={(e) => setF({ ...f, text: e.target.value })}
                  />
                </Field>
                <Field label="What it is">
                  <Select options={KIND} value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })} />
                </Field>
                <ErrorNote error={add.error} />
                <Button type="submit" pending={add.pending}>
                  Add
                </Button>
              </form>
            </Modal>
            <Modal wide open={open === "collect"} onClose={() => setOpen("")} title="Collect claims">
              <Collect base={base} project={id} done={q.reload} />
            </Modal>
          </>
        );
      }}
    </Load>
  );
}
