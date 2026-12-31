"use client";
import type { Shape } from "@/lib/routes";
import { use, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Check as Tick, Database, Eye, History, Pencil, Plus, Sparkles, Trash2, X } from "lucide-react";
import { api, ApiError, items, useAction, useApi } from "@/components/app/client";
import {
  Badge,
  Button,
  Card,
  Check,
  Confirm,
  Empty,
  ErrorNote,
  Field,
  IconButton,
  Input,
  Load,
  Modal,
  Notice,
  PageHeader,
  Select,
  Status,
  Textarea,
} from "@/components/app/kit";
import { Consent, ExportMenu, Figures, Passages } from "@/components/app/research";
import { Markdown } from "@/components/app/markdown";
import { dateTime, money, num } from "@/components/app/format";
import { cn } from "@/lib/utils";

const FORMATS = [
  { value: "docx", label: "Word" },
  { value: "pdf", label: "PDF" },
  { value: "md", label: "Markdown" },
];
const FILLS = [
  "abstract",
  "introduction",
  "gap",
  "objectives",
  "questions",
  "hypotheses",
  "literature",
  "methodology",
  "timeline",
];

function Section({
  p,
  s,
  edits,
  owner,
  reload,
  onDirty,
}: {
  p: Shape<"ProposalDetail">;
  s: Shape<"SectionOut">;
  edits: boolean;
  owner: boolean;
  reload: () => void;
  onDirty: (d: boolean) => void;
}) {
  const base = `/proposals/${p.id}/sections/${s.key}` as const,
    [text, setText] = useState<string>(s.content),
    [rev, setRev] = useState<number>(s.revision),
    [preview, setPreview] = useState(!edits);
  const [title, setTitle] = useState<string | null>(null),
    [ask, setAsk] = useState(false),
    [note, setNote] = useState(""),
    [agree, setAgree] = useState(false),
    [figures, setFigures] = useState(false);
  const dirty = text !== s.content,
    [guide, ...more] = s.guidance.split("\n") as string[];
  useEffect(() => {
    onDirty(dirty);
    if (!dirty) return;
    const f = (e: BeforeUnloadEvent) => e.preventDefault();
    addEventListener("beforeunload", f);
    return () => removeEventListener("beforeunload", f);
  }, [dirty, onDirty]);
  const take = (x: Shape<"SectionOut">) => {
    setText(x.content);
    setRev(x.revision);
    reload();
  };
  const store = async () => {
    const x = await api.patch(base, { content: text, base_revision: rev });
    setRev(x.revision);
    return x;
  };
  const save = useAction(async () => {
    await store();
    reload();
  });
  const change = useAction(async (body: object) => {
    await api.patch(base, body);
    setTitle(null);
    reload();
  });
  const fill = useAction(async () => {
    if (dirty) await store();
    take(await api.post(`${base}/fill`));
  });
  const draft = useAction(async () => {
    if (dirty) await store();
    setFigures(false);
    await api.post(`${base}/draft`, { instruction: note, ai_consent: agree });
    setAsk(false);
    reload();
  });
  const decide = useAction(async (yes: boolean) => {
    if (dirty) await store();
    const x = await api.post(`${base}/${yes ? "accept" : "reject"}`, yes ? { confirm_numbers: figures } : undefined);
    take(x);
  });
  const g = s.suggestion,
    computed = s.key === "budget" || s.key === "references",
    stale = [save.error, fill.error, decide.error].find((e: ApiError | null) => e?.code === "stale_revision");
  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <h2 className="mr-auto font-heading text-xl font-semibold">{s.title}</h2>
        {s.ai_assisted && <Badge tone="info">AI assisted</Badge>}
        {s.included ? <Status value={s.status} /> : <Badge>Left out</Badge>}
        {edits && <IconButton label="Rename this section" icon={Pencil} onClick={() => setTitle(s.title)} />}
      </div>
      <div className="mb-4 rounded-lg bg-muted/60 p-4 text-sm">
        <p>{guide}</p>
        {!!more.length && (
          <details className="mt-2">
            <summary className="cursor-pointer font-medium">What your field expects here</summary>
            <Markdown text={more.join("\n")} />
          </details>
        )}
      </div>
      <ErrorNote error={change.error} />
      {stale ? (
        <Notice
          tone="warn"
          title="This section changed somewhere else"
          action={
            <Button size="sm" variant="outline" onClick={() => location.reload()}>
              Load the newer text
            </Button>
          }
        >
          Copy what you want to keep first.
        </Notice>
      ) : (
        <>
          <ErrorNote error={save.error} />
          <ErrorNote error={fill.error} />
        </>
      )}
      {edits && (
        <div className="my-3 flex flex-wrap gap-2">
          <Button size="sm" disabled={!dirty} pending={save.pending} onClick={() => save.run()}>
            Save
          </Button>
          <Button size="sm" variant="outline" icon={preview ? Pencil : Eye} onClick={() => setPreview(!preview)}>
            {preview ? "Edit" : "Preview"}
          </Button>
          {FILLS.includes(s.key) && (
            <Button size="sm" variant="outline" icon={Database} pending={fill.pending} onClick={() => fill.run()}>
              Fill from the project
            </Button>
          )}
          {owner && !computed && (
            <Button
              size="sm"
              variant="outline"
              icon={Sparkles}
              onClick={() => {
                draft.setError(null);
                setAsk(true);
              }}
            >
              Suggest text
            </Button>
          )}
          {s.status !== "empty" && (
            <Button
              size="sm"
              variant="ghost"
              pending={change.pending}
              disabled={dirty}
              onClick={() => change.run({ status: s.status === "ready" ? "draft" : "ready" })}
            >
              {s.status === "ready" ? "Back to draft" : "Mark as ready"}
            </Button>
          )}
          <Button size="sm" variant="ghost" onClick={() => change.run({ included: !s.included })}>
            {s.included ? "Leave out" : "Put back"}
          </Button>
        </div>
      )}
      {preview ? (
        <div className="min-h-40 py-2">
          {text ? <Markdown text={text} /> : <p className="text-sm text-muted-foreground">Nothing written yet.</p>}
        </div>
      ) : (
        <Textarea
          aria-label={`${s.title} text`}
          rows={computed ? 4 : 16}
          className="font-document text-[17px] leading-8"
          value={text}
          placeholder={
            computed
              ? "Text around the calculated part (optional)"
              : "Write here. Markdown headings, lists and tables are kept when you export."
          }
          onChange={(e) => setText(e.target.value)}
        />
      )}
      <p role="status" className="mt-2 text-sm text-muted-foreground">
        {num(text.trim() ? text.trim().split(/\s+/).length : 0)} words
        {edits ? (dirty ? ". Unsaved changes" : ". Saved") : ""}
      </p>
      {g && (
        <section className="mt-5 rounded-lg border border-primary/40 bg-primary/5 p-5">
          <p className="mb-3 flex flex-wrap items-center gap-2">
            <Badge tone="info">AI suggestion</Badge>
            <span className="text-sm text-muted-foreground">Not part of your proposal until you accept it.</span>
          </p>
          <Markdown text={g.text} />
          {!!g.citation_check.missing_from_list.length && (
            <div className="mt-4">
              <Notice tone="warn" title="These works are not in your references">
                {g.citation_check.missing_from_list.map((x) => x.citation).join("; ")}
              </Notice>
            </div>
          )}
          <Figures changes={g.number_check} approved={figures} onChange={setFigures} />
          <div className="mt-3">
            <ErrorNote error={decide.error} />
          </div>
          <div className="mt-4 flex gap-2">
            <Button
              size="sm"
              icon={Tick}
              disabled={!!g.number_check && !figures}
              pending={decide.pending}
              onClick={() => decide.run(true)}
            >
              Replace my text
            </Button>
            <Button size="sm" variant="outline" icon={X} disabled={decide.pending} onClick={() => decide.run(false)}>
              Dismiss
            </Button>
          </div>
        </section>
      )}
      {s.evidence.some((e) => e.passages) && (
        <div className="mt-6 space-y-4 border-t border-border pt-5">
          {s.evidence
            .filter((e) => e.passages)
            .map((e) => (
              <Passages key={e.id} title={`Evidence for: ${e.title}`} rows={e.passages} />
            ))}
        </div>
      )}
      {s.key === "budget" && <Budget p={p} edits={edits} reload={reload} />}
      {s.key === "references" && (
        <div className="mt-5 border-t border-border pt-5">
          {p.references ? (
            <Markdown text={p.references} />
          ) : (
            <p className="text-sm text-muted-foreground">
              The works you cite, such as (Aiken, 2020), are listed here when they are among the project&apos;s
              references.
            </p>
          )}
        </div>
      )}
      <Modal open={title !== null} onClose={() => setTitle(null)} title="Rename this section">
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            change.run({ title });
          }}
        >
          <Input
            aria-label="Title"
            required
            maxLength={200}
            value={title ?? ""}
            onChange={(e) => setTitle(e.target.value)}
          />
          <Button type="submit" pending={change.pending}>
            Save
          </Button>
        </form>
      </Modal>
      <Modal open={ask} onClose={() => setAsk(false)} title={`Suggest text for ${s.title}`}>
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            draft.run();
          }}
        >
          <p className="text-sm text-muted-foreground">
            Claude gets the project&apos;s description, this proposal and your reference list. It may cite only works
            from that list, and it marks what is missing.
          </p>
          <Field label="What should it do?" hint="Optional">
            <Textarea maxLength={4000} value={note} onChange={(e) => setNote(e.target.value)} />
          </Field>
          <Consent value={agree} onChange={setAgree} />
          <ErrorNote error={draft.error} />
          <Button type="submit" disabled={!agree} pending={draft.pending}>
            Get a suggestion
          </Button>
        </form>
      </Modal>
    </Card>
  );
}

const ROW = { item: "", category: "", quantity: "1", unit_cost: "0", reason: "" };
function Budget({ p, edits, reload }: { p: Shape<"ProposalDetail">; edits: boolean; reload: () => void }) {
  const [rows, setRows] = useState<Shape<"BudgetLine">[]>(p.budget),
    [currency, setCurrency] = useState<string>(p.currency);
  const save = useAction(async () => {
    await api.patch(`/proposals/${p.id}`, { budget: rows, currency });
    reload();
  });
  const set = (i: number, k: string, v: string) => setRows(rows.map((r, n) => (n === i ? { ...r, [k]: v } : r)));
  const total = rows.reduce((n, r) => n + (Number(r.quantity) || 0) * (Number(r.unit_cost) || 0), 0);
  return (
    <form
      className="mt-5 space-y-4 border-t border-border pt-5"
      onSubmit={(e) => {
        e.preventDefault();
        save.run();
      }}
    >
      <fieldset disabled={!edits} className="space-y-4">
        <legend className="sr-only">Budget list</legend>
        {rows.map((r, i) => (
          <div
            key={i}
            className="grid gap-2 rounded-lg border border-border p-3 sm:grid-cols-[1fr_9rem_5rem_8rem_auto]"
          >
            <Input
              aria-label={`Item ${i + 1}`}
              required
              placeholder="Item"
              maxLength={200}
              value={r.item}
              onChange={(e) => set(i, "item", e.target.value)}
            />
            <Input
              aria-label={`Category of item ${i + 1}`}
              placeholder="Category"
              maxLength={100}
              value={r.category}
              onChange={(e) => set(i, "category", e.target.value)}
            />
            <Input
              aria-label={`Quantity of item ${i + 1}`}
              type="number"
              min={0}
              step="any"
              required
              value={r.quantity}
              onChange={(e) => set(i, "quantity", e.target.value)}
            />
            <Input
              aria-label={`Cost of one, item ${i + 1}`}
              type="number"
              min={0}
              step="0.01"
              required
              value={r.unit_cost}
              onChange={(e) => set(i, "unit_cost", e.target.value)}
            />
            {edits && (
              <IconButton
                label={`Remove item ${i + 1}`}
                icon={Trash2}
                onClick={() => setRows(rows.filter((_, n) => n !== i))}
              />
            )}
            <Input
              className="sm:col-span-4"
              aria-label={`Reason for item ${i + 1}`}
              placeholder="Why it is needed"
              maxLength={500}
              value={r.reason}
              onChange={(e) => set(i, "reason", e.target.value)}
            />
          </div>
        ))}
        {edits && (
          <Button size="sm" variant="outline" icon={Plus} onClick={() => setRows([...rows, ROW])}>
            Add a cost
          </Button>
        )}
      </fieldset>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <p className="font-semibold">Total: {/^[A-Z]{3}$/.test(currency) ? money(total, currency) : num(total)}</p>
        {edits && (
          <div className="flex items-end gap-2">
            <Field label="Currency" className="w-24">
              <Input
                required
                pattern="[A-Z]{3}"
                maxLength={3}
                value={currency}
                onChange={(e) => setCurrency(e.target.value.toUpperCase())}
              />
            </Field>
            <Button type="submit" pending={save.pending}>
              Save budget
            </Button>
          </div>
        )}
      </div>
      <ErrorNote error={save.error} />
    </form>
  );
}

function Versions({ p, edits, done }: { p: Shape<"ProposalDetail">; edits: boolean; done: () => void }) {
  const q = useApi(`/proposals/${p.id}/versions?limit=50`),
    [note, setNote] = useState(""),
    keep = useAction(async () => {
      await api.post(`/proposals/${p.id}/versions`, { note });
      setNote("");
      q.reload();
    });
  return (
    <div className="space-y-4">
      {edits && (
        <form
          className="flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            keep.run();
          }}
        >
          <Input
            aria-label="Note for this version"
            placeholder="For example: sent to my supervisor"
            maxLength={300}
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
          <Button type="submit" pending={keep.pending}>
            Keep a version
          </Button>
        </form>
      )}
      <ErrorNote error={keep.error} />
      <Load
        q={q}
        empty={
          <Empty title="No versions yet">A version is also kept before AI text or project text replaces yours.</Empty>
        }
      >
        {(d) => (
          <ul className="divide-y divide-border">
            {items(d).map((v) => (
              <li key={v.id} className="flex items-center justify-between gap-3 py-3 text-sm">
                <span>
                  <span className="font-medium">Version {v.number}</span>
                  <span className="block text-muted-foreground">
                    {v.note ? `${v.note}. ` : ""}
                    {v.author_name}, {dateTime(v.saved_at)}
                  </span>
                </span>
                {edits && (
                  <Confirm
                    variant="outline"
                    label="Restore"
                    title={`Restore version ${v.number}?`}
                    body="The text of today is kept as a version first."
                    onConfirm={async () => {
                      await api.post(`/proposals/${p.id}/versions/${v.number}/restore`);
                      done();
                    }}
                  />
                )}
              </li>
            ))}
          </ul>
        )}
      </Load>
    </div>
  );
}

export default function Proposal({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params),
    q = useApi(`/proposals/${id}`),
    router = useRouter(),
    [key, setKey] = useState("abstract"),
    [dirty, setDirty] = useState(false),
    [versions, setVersions] = useState(false),
    [nonce, setNonce] = useState(0),
    [all, setAll] = useState(false);
  const go = (k: string) => {
    if (k !== key && (!dirty || confirm("Your unsaved changes in this section will be lost. Go on?"))) {
      setDirty(false);
      setKey(k);
    }
  };
  return (
    <Load page={{ href: "/proposals", label: "Proposal Builder" }} q={q} rows={8}>
      {(p) => {
        const owner = p.access === "owner",
          edits = owner || p.access === "editor",
          s = p.sections.find((x) => x.key === key) ?? p.sections[0],
          shown = p.sections.filter((x) => all || x.included || x.key === key),
          here = p.check.problems.filter((x) => x.section === key),
          count = (k: string) => p.check.problems.filter((x) => x.section === k && x.level !== "low").length;
        return (
          <>
            <PageHeader
              back={
                owner
                  ? { href: "/proposals", label: "Proposal Builder" }
                  : { href: `/collaboration/${p.project_id}`, label: "Team project" }
              }
              title={p.title}
              description={`${p.field}, ${p.approach}`}
              actions={
                <>
                  <Button variant="outline" icon={History} onClick={() => setVersions(true)}>
                    Versions
                  </Button>
                  <ExportMenu path={`/proposals/${id}/export`} name="proposal" formats={FORMATS} />
                  {owner && (
                    <Confirm
                      icon={Trash2}
                      size="md"
                      label="Delete"
                      title="Delete this proposal?"
                      body="Its versions are deleted as well."
                      onConfirm={async () => {
                        await api.del(`/proposals/${id}`);
                        router.push("/proposals");
                      }}
                    />
                  )}
                </>
              }
            />
            <div className="grid gap-6 lg:grid-cols-[17rem_minmax(0,1fr)]">
              <div className="space-y-4">
                <Card title="Sections">
                  <nav aria-label="Sections">
                    <Select
                      aria-label="Section"
                      className="lg:hidden"
                      options={shown.map((x) => ({
                        value: x.key,
                        label: `${x.title}${count(x.key) ? ` (${count(x.key)} open)` : ""}`,
                      }))}
                      value={key}
                      onChange={(e) => go(e.target.value)}
                    />
                    <ul className="-mx-2 hidden lg:block">
                      {shown.map((x) => (
                        <li key={x.key}>
                          <button
                            type="button"
                            aria-current={x.key === key ? "true" : undefined}
                            onClick={() => go(x.key)}
                            className={cn(
                              "flex w-full items-center justify-between gap-2 rounded-md px-2 py-2 text-left text-sm outline-none focus-visible:ring-[3px] focus-visible:ring-ring/60",
                              x.key === key ? "bg-primary/10 font-medium" : "hover:bg-muted",
                              !x.included && "text-muted-foreground",
                            )}
                          >
                            <span>{x.title}</span>
                            {!x.included ? (
                              <span className="text-xs whitespace-nowrap">Left out</span>
                            ) : x.status === "ready" ? (
                              <Tick className="size-4 text-success-text" aria-label="Ready" />
                            ) : count(x.key) ? (
                              <span className="text-xs whitespace-nowrap text-warning-text">{count(x.key)} open</span>
                            ) : null}
                          </button>
                        </li>
                      ))}
                    </ul>
                  </nav>
                  <div className="mt-3">
                    <Check
                      label="Show sections that are left out"
                      checked={all}
                      onChange={(e) => setAll(e.target.checked)}
                    />
                  </div>
                </Card>
              </div>
              <div className="min-w-0 space-y-4">
                {p.check.ready && (
                  <Notice tone="good">
                    No open marks, missing sources or empty key sections were found. Read it once more yourself.
                  </Notice>
                )}
                {!!here.length && (
                  <Notice tone={here.some((x) => x.level === "high") ? "warn" : "info"} title="To do here">
                    <ul className="list-disc pl-5">
                      {here.map((x) => (
                        <li key={x.text}>{x.text}</li>
                      ))}
                    </ul>
                  </Notice>
                )}
                <Section
                  key={`${key}-${nonce}`}
                  p={p}
                  s={s}
                  edits={edits}
                  owner={owner}
                  reload={q.reload}
                  onDirty={setDirty}
                />
              </div>
            </div>
            <Modal open={versions} onClose={() => setVersions(false)} title="Versions">
              <Versions
                p={p}
                edits={edits}
                done={() => {
                  setVersions(false);
                  setDirty(false);
                  setNonce((n) => n + 1);
                  q.reload();
                }}
              />
            </Modal>
          </>
        );
      }}
    </Load>
  );
}
