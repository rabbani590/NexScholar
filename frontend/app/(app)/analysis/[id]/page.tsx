"use client";
import type { Shape } from "@/lib/routes";
import { use, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { BookOpenText, FileUp, Plus, Trash2 } from "lucide-react";
import { api, items, useAction, useApi } from "@/components/app/client";
import {
  Badge,
  Bars,
  Button,
  Card,
  Check,
  Columns,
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
  Table,
  Tabs,
  Textarea,
} from "@/components/app/kit";
import {
  AiOptions,
  Consent,
  Contradictions,
  ExportMenu,
  JobStatus,
  Passages,
  doiLink,
  isRunning,
  lines,
  useAiChoice,
} from "@/components/app/research";
import { DocumentList } from "@/components/app/documents";
import { Markdown } from "@/components/app/markdown";
import { dateTime, label, num, personName } from "@/components/app/format";

const VALUES = ["topics", "method", "population", "setting", "data", "theory", "application"] as const;
const QUOTES = ["objectives", "findings", "limitations", "future_work"] as const;
type Quote = Shape<"Passage-Output"> & Partial<Shape<"CodedFinding">>;
const origin = (p: Shape<"ProfileOut">) =>
  p.checked_by ? (
    <Badge tone="good">Checked by {p.checked_by}</Badge>
  ) : (
    <Badge tone="warn">{p.origin === "ai" ? "Read by AI, not checked" : "Pattern-based draft, not checked"}</Badge>
  );

function Papers({ c, reload }: { c: Shape<"CollectionDetail">; reload: () => void }) {
  const [adding, setAdding] = useState(false),
    [picked, setPicked] = useState<string[]>([]),
    [saved, setSaved] = useState<string[]>([]),
    [open, setOpen] = useState<Shape<"StudyOut"> | null>(null),
    [note, setNote] = useState(""),
    file = useRef<HTMLInputElement>(null);
  const library = useApi(
    adding ? `/literature/papers?limit=100${c.project_id ? `&project_id=${c.project_id}` : ""}` : null,
  );
  const told = (r: Shape<"Added">) => {
    setNote(`${num(r.added)} added${r.skipped?.length ? `, ${r.skipped.length} already there or not usable` : ""}.`);
    setAdding(false);
    setPicked([]);
    setSaved([]);
    reload();
  };
  const add = useAction(async () =>
    told(await api.post(`/collections/${c.id}/items`, { document_ids: picked, paper_ids: saved })),
  );
  const imp = useAction(async (f: File) => {
    const b = new FormData();
    b.append("file", f);
    told(await api.post(`/collections/${c.id}/import`, b));
  });
  const choice = useAiChoice(),
    [again, setAgain] = useState(false),
    [reading, setReading] = useState(false);
  const read = useAction(async () => {
    await api.post(`/collections/${c.id}/read`, { ...choice.v, again });
    setReading(false);
    reload();
  });
  return (
    <div className="space-y-4">
      {note && <Notice tone="good">{note}</Notice>}
      <ErrorNote error={imp.error} />
      <Card
        flush
        title={`${num(c.papers.length)} papers`}
        actions={
          c.can_edit && (
            <div className="flex flex-wrap gap-2">
              <Button variant="outline" icon={Plus} onClick={() => setAdding(true)}>
                Add papers
              </Button>
              <Button variant="outline" icon={FileUp} pending={imp.pending} onClick={() => file.current?.click()}>
                Import references
              </Button>
              <input
                ref={file}
                type="file"
                hidden
                accept=".ris,.bib,.nbib"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) imp.run(f);
                  e.target.value = "";
                }}
              />
              <Button
                icon={BookOpenText}
                disabled={!c.papers.length || isRunning(c.job)}
                onClick={() => setReading(true)}
              >
                Read papers
              </Button>
            </div>
          )
        }
      >
        {c.papers.length ? (
          <ul className="divide-y divide-border border-t border-border">
            {c.papers.map((p) => (
              <li key={p.id} className="flex items-start gap-3 px-5 py-4">
                <div className="min-w-0 flex-1">
                  <button
                    type="button"
                    className="text-left font-medium hover:text-link hover:underline"
                    onClick={() => setOpen(p)}
                  >
                    {p.title}
                  </button>
                  <p className="mt-0.5 text-sm text-muted-foreground">
                    {[p.authors.slice(0, 3).map(personName).join(", "), p.year, p.container]
                      .filter(Boolean)
                      .join(" · ")}{" "}
                    {doiLink(p.doi)}
                  </p>
                  <p className="mt-1.5 flex flex-wrap gap-2">
                    {p.retracted && <Badge tone="bad">Retracted</Badge>}
                    {p.profile ? (
                      <>
                        {origin(p.profile)}
                        <Badge>{p.profile.basis === "full_text" ? "Full text" : "Abstract only"}</Badge>
                        {p.profile.quotes_rejected > 0 && (
                          <Badge tone="warn">{p.profile.quotes_rejected} unproven quotes removed</Badge>
                        )}
                      </>
                    ) : (
                      <Badge>Not read yet</Badge>
                    )}
                  </p>
                </div>
                {c.can_edit && (
                  <Confirm
                    iconOnly
                    icon={Trash2}
                    label="Remove from collection"
                    title="Remove this paper?"
                    body="It leaves the collection. The paper itself is kept."
                    confirmLabel="Remove"
                    onConfirm={async () => {
                      await api.del(`/collections/${c.id}/items/${p.id}`);
                      reload();
                    }}
                  />
                )}
              </li>
            ))}
          </ul>
        ) : (
          <Empty title="No papers yet">
            Add uploaded papers, papers from your literature list, or a RIS, BibTeX or PubMed file.
          </Empty>
        )}
      </Card>
      <Modal wide open={adding} onClose={() => setAdding(false)} title="Add papers">
        <div className="space-y-5">
          <DocumentList projectId={c.project_id ?? undefined} selected={picked} onSelect={setPicked} />
          <Card title="From your literature list">
            <Load q={library} empty={<p className="text-sm text-muted-foreground">No saved papers here.</p>}>
              {(d) => (
                <ul className="max-h-60 space-y-2 overflow-y-auto">
                  {items(d).map((p) => (
                    <li key={p.id}>
                      <Check
                        label={`${p.title}${p.year ? ` (${p.year})` : ""}`}
                        checked={saved.includes(p.id)}
                        onChange={(e) =>
                          setSaved(e.target.checked ? [...saved, p.id] : saved.filter((x) => x !== p.id))
                        }
                      />
                    </li>
                  ))}
                </ul>
              )}
            </Load>
          </Card>
          <ErrorNote error={add.error} />
          <Button disabled={!picked.length && !saved.length} pending={add.pending} onClick={() => add.run()}>
            Add {picked.length + saved.length || ""} selected
          </Button>
        </div>
      </Modal>
      <Modal open={reading} onClose={() => setReading(false)} title="Read papers">
        <div className="space-y-4">
          <p className="text-sm text-muted-foreground">
            Every paper gets a coding sheet: topics, method, sample, findings, limitations and future work, each with
            the passage it comes from. Without AI this is a rough draft made from patterns.
          </p>
          <AiOptions
            choice={choice}
            label="Let Claude read the papers. Quotes that are not in the paper are thrown away."
          />
          <Check
            label="Read papers again that were read before. This discards corrections."
            checked={again}
            onChange={(e) => setAgain(e.target.checked)}
          />
          <ErrorNote error={read.error} />
          <Button disabled={!choice.ready} pending={read.pending} onClick={() => read.run()}>
            Start reading
          </Button>
        </div>
      </Modal>
      <Modal wide open={!!open} onClose={() => setOpen(null)} title={open?.title ?? ""}>
        {open && (
          <Sheet
            key={open.id}
            c={c}
            p={open}
            done={() => {
              setOpen(null);
              reload();
            }}
          />
        )}
      </Modal>
    </div>
  );
}

function Sheet({ c, p, done }: { c: Shape<"CollectionDetail">; p: Shape<"StudyOut">; done: () => void }) {
  const d = p.profile;
  const [v, setV] = useState<Record<string, string>>(
      Object.fromEntries(VALUES.map((k) => [k, (d?.[k] ?? []).join("; ")])),
    ),
    [size, setSize] = useState(d?.sample_size ?? ""),
    [q, setQ] = useState<Record<string, Quote[]>>(Object.fromEntries(QUOTES.map((k) => [k, d?.[k] ?? []])));
  const save = useAction(async () => {
    await api.patch(`/collections/${c.id}/items/${p.id}/profile`, {
      ...Object.fromEntries(VALUES.map((k) => [k, lines(v[k])])),
      sample_size: size === "" ? null : Number(size),
      ...q,
    });
    done();
  });
  if (!d) return <Notice>This paper was not read yet.</Notice>;
  return (
    <form
      className="space-y-5"
      onSubmit={(e) => {
        e.preventDefault();
        save.run();
      }}
    >
      <p className="flex flex-wrap gap-2">{origin(d)}</p>
      <div className="grid gap-4 sm:grid-cols-2">
        {VALUES.map((k) => (
          <Field key={k} label={label(k)} hint="Separate with semicolons.">
            <Input readOnly={!c.can_edit} value={v[k]} onChange={(e) => setV({ ...v, [k]: e.target.value })} />
          </Field>
        ))}
        <Field label="Sample size">
          <Input type="number" min={0} readOnly={!c.can_edit} value={size} onChange={(e) => setSize(e.target.value)} />
        </Field>
      </div>
      {QUOTES.map((k) => (
        <div key={k}>
          <h3 className="mb-2 text-sm font-semibold">{label(k)}</h3>
          {q[k].length ? (
            <ul className="space-y-2">
              {q[k].map((x, i) => (
                <li key={i} className="flex items-start gap-2 border-l-2 border-border pl-3 text-sm">
                  <div className="flex-1">
                    <blockquote className="font-document">“{x.text}”</blockquote>
                    <p className="text-muted-foreground">
                      {x.page ? `p. ${x.page}` : "No page number"}
                      {x.about ? ` · ${x.about}: ${x.direction ?? "direction not stated"}` : ""}
                    </p>
                  </div>
                  {c.can_edit && (
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => setQ({ ...q, [k]: q[k].filter((_, n) => n !== i) })}
                    >
                      Remove
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-muted-foreground">Not found.</p>
          )}
        </div>
      ))}
      <ErrorNote error={save.error} />
      {c.can_edit && (
        <>
          <p className="text-sm text-muted-foreground">
            Compare this sheet with the paper. Saving records that you checked it.
          </p>
          <Button type="submit" pending={save.pending}>
            I checked this paper
          </Button>
        </>
      )}
    </form>
  );
}

function Compare({ id }: { id: string }) {
  const q = useApi(`/collections/${id}/overview`),
    m = useApi(`/collections/${id}/matrix`),
    [by, setBy] = useState("method");
  const rows = items(m.data);
  return (
    <div className="space-y-6">
      <Load q={q} rows={5}>
        {(d) => (
          <>
            {d.read < d.papers && (
              <Notice>
                {num(d.read)} of {num(d.papers)} papers were read, and {num(d.checked)} were checked by a reader. Only
                papers that were read are compared.
              </Notice>
            )}
            {!!d.retracted.length && (
              <Notice tone="warn" title="Retracted papers">
                {num(d.retracted.length)} papers in this collection are retracted.
              </Notice>
            )}
            <div className="grid gap-6 lg:grid-cols-2">
              <Card
                title="What the papers share"
                actions={
                  <Select
                    aria-label="Compare by"
                    className="w-40"
                    value={by}
                    onChange={(e) => setBy(e.target.value)}
                    options={VALUES.map((x) => ({ value: x, label: label(x) }))}
                  />
                }
              >
                <Bars
                  data={(d.frequencies[by] ?? []).slice(0, 10).map((x) => ({ label: x.value, value: x.count }))}
                  empty="Nothing recorded for this yet."
                />
              </Card>
              <Card title="Years">
                <Columns
                  label="Papers in each year"
                  data={d.years.map((y) => ({ label: String(y.year), value: y.count }))}
                />
              </Card>
            </div>
            <Card
              title="Findings that point in different directions"
              description="A different direction is a contradiction only when population, measure and design are comparable."
            >
              <Contradictions rows={d.contradictions} />
            </Card>
            <Card title="Limitations that repeat">
              {d.repeated_limitations.length ? (
                <ul className="space-y-6">
                  {d.repeated_limitations.map((x, i) => (
                    <li key={i} className="space-y-3">
                      <p className="font-medium">{x.statement}</p>
                      <Passages rows={x.passages} />
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-muted-foreground">None found.</p>
              )}
            </Card>
          </>
        )}
      </Load>
      <Card
        flush
        title="Comparison matrix"
        actions={
          <ExportMenu
            path={`/collections/${id}/matrix`}
            name="literature-matrix"
            disabled={!rows.length}
            formats={[
              { value: "xlsx", label: "Excel" },
              { value: "docx", label: "Word" },
              { value: "csv", label: "CSV" },
            ]}
          />
        }
      >
        <Load q={m} empty={<Empty title="No papers yet" />}>
          {() => (
            <Table
              caption="Comparison matrix"
              rowKey={(_, i) => String(i)}
              rows={rows}
              columns={Object.keys(rows[0]).map((k) => ({
                key: k,
                label: k,
                className: /Title|finding|Limitation/.test(k) ? "min-w-64" : "min-w-28",
              }))}
            />
          )}
        </Load>
      </Card>
    </div>
  );
}

function Ask({ c }: { c: Shape<"CollectionDetail"> }) {
  const q = useApi(`/collections/${c.id}/answers?limit=20`),
    [text, setText] = useState(""),
    [ok, setOk] = useState(false);
  const ask = useAction(async () => {
    await api.post(`/collections/${c.id}/ask`, { question: text, ai_consent: ok });
    setText("");
    q.reload();
  });
  return (
    <div className="space-y-6">
      {c.can_edit && (
        <Card
          title="Ask about all papers"
          description="Claude answers from the coding sheets. Every paper and page it names is checked."
        >
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              ask.run();
            }}
          >
            <Textarea
              aria-label="Question"
              required
              minLength={5}
              maxLength={2000}
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="Which papers used longitudinal data, and what did they find?"
            />
            <Consent value={ok} onChange={setOk} />
            <ErrorNote error={ask.error} />
            <Button type="submit" disabled={!ok} pending={ask.pending}>
              Ask
            </Button>
          </form>
        </Card>
      )}
      <Load q={q} empty={<Empty title="No questions yet" />}>
        {(d) => (
          <div className="space-y-4">
            {items(d).map((a) => (
              <Card
                key={a.id}
                title={a.question}
                description={`${num(a.papers_read)} papers · ${dateTime(a.created_at)} · written by AI`}
              >
                <div className="space-y-4">
                  {!!a.warnings.length && (
                    <Notice tone="warn" title="Check this answer">
                      <ul className="list-disc pl-4">
                        {a.warnings.map((w: string) => (
                          <li key={w}>{w}</li>
                        ))}
                      </ul>
                    </Notice>
                  )}
                  <Markdown text={a.answer} />
                  {!!a.sources.length && (
                    <div>
                      <h3 className="mb-1 text-sm font-semibold">Sources</h3>
                      <ul className="space-y-1 text-sm">
                        {a.sources.map((s) => (
                          <li key={s.label}>
                            [{s.label}] {s.title}
                            {s.year ? ` (${s.year})` : ""}
                            {s.pages.length ? `, p. ${s.pages.join(", ")}` : ""} {doiLink(s.doi)}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              </Card>
            ))}
          </div>
        )}
      </Load>
    </div>
  );
}

export default function Collection({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params),
    q = useApi(`/collections/${id}`),
    [tab, setTab] = useState("papers"),
    router = useRouter();
  return (
    <Load page={{ href: "/analysis", label: "Multi-Paper Analysis" }} q={q} rows={6}>
      {(c) => (
        <>
          <PageHeader
            back={{ href: "/analysis", label: "Multi-Paper Analysis" }}
            title={c.name}
            description={c.question}
            actions={
              c.can_edit && (
                <Confirm
                  icon={Trash2}
                  size="md"
                  label="Delete"
                  title="Delete this collection?"
                  body="Its answers, graphs and gap analyses are removed as well. The papers are kept."
                  onConfirm={async () => {
                    await api.del(`/collections/${id}`);
                    router.push("/analysis");
                  }}
                />
              )
            }
          />
          <div className="mb-6">
            <JobStatus job={c.job} reload={q.reload} working="Reading papers" />
          </div>
          <Tabs
            value={tab}
            onChange={setTab}
            tabs={[
              { id: "papers", label: "Papers" },
              { id: "compare", label: "Compare" },
              { id: "ask", label: "Ask" },
            ]}
          />
          {tab === "papers" ? (
            <Papers c={c} reload={q.reload} />
          ) : tab === "compare" ? (
            <Compare id={id} />
          ) : (
            <Ask c={c} />
          )}
        </>
      )}
    </Load>
  );
}
