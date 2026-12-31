"use client";
import { useState } from "react";
import { BellPlus, BookmarkPlus, Check as CheckIcon, Download, Library, Search, Trash2 } from "lucide-react";
import {
  type AnswerOf,
  api,
  ApiError,
  type BodyOf,
  items,
  qs,
  saveBlob,
  type Shape,
  useAction,
  useApi,
} from "@/components/app/client";
import {
  Badge,
  Button,
  Card,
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
  Pager,
  Select,
  Skeleton,
  Tabs,
  Textarea,
  LinkButton,
} from "@/components/app/kit";
import { useProjects } from "@/components/app/session";
import { dateTime, label, num, personName } from "@/components/app/format";

const SOURCES = [
  { value: "", label: "First that answers" },
  { value: "all", label: "All indexes" },
  { value: "openalex", label: "OpenAlex" },
  { value: "crossref", label: "Crossref" },
  { value: "pubmed", label: "PubMed" },
  { value: "semantic_scholar", label: "Semantic Scholar" },
];
const FORMATS = [
  { value: "bibtex", label: "BibTeX" },
  { value: "ris", label: "RIS" },
  { value: "csl", label: "CSL JSON" },
  { value: "apa", label: "APA" },
  { value: "ieee", label: "IEEE" },
  { value: "harvard", label: "Harvard" },
  { value: "mla", label: "MLA" },
  { value: "chicago", label: "Chicago" },
  { value: "vancouver", label: "Vancouver" },
];
const EXT: Record<string, string> = { bibtex: "bib", ris: "ris", csl: "json" };
const DOI: Record<string, { text: string; tone: "good" | "warn" | "bad" | "neutral" }> = {
  verified: { text: "Verified", tone: "good" },
  resolved: { text: "DOI exists", tone: "good" },
  mismatch: { text: "Details do not match", tone: "bad" },
  not_found: { text: "Not found", tone: "bad" },
  retracted: { text: "Retracted", tone: "bad" },
  unverified: { text: "Could not be checked", tone: "warn" },
};
type Found = Shape<"PaperRecord">;
type Saved = AnswerOf<"/literature/papers">["items"][number];
/** The server reads these again from the record that it sent, and refuses what does not fit. */
type PaperIn = Shape<"PaperIn">;
type References = Pick<BodyOf<"/literature/export", "post">, "paper_ids" | "references">;
const key = (p: Found) => String(p.doi ?? p.id ?? p.url ?? p.title);

function Paper({
  p,
  picked,
  toggle,
  action,
}: {
  p: Found | Saved;
  picked: boolean;
  toggle: () => void;
  action?: React.ReactNode;
}) {
  const [more, setMore] = useState(false);
  const a = (p.authors ?? []).map(personName);
  const record: Found = "record" in p ? { ...p.record, title: p.title } : p;
  const url = record.url,
    cited = record.cited_by;
  const href = p.doi ? `https://doi.org/${p.doi}` : url && /^https?:/.test(url) ? url : null;
  const st = "doi_status" in p && p.doi_status ? DOI[p.doi_status] : null;
  return (
    <li className="flex gap-4 py-5">
      <input
        type="checkbox"
        checked={picked}
        onChange={toggle}
        aria-label={`Select ${p.title}`}
        className="mt-1.5 size-4 shrink-0 accent-primary"
      />
      <div className="min-w-0 flex-1">
        <h3 className="font-semibold leading-snug">
          {href ? (
            <a href={href} target="_blank" rel="noopener noreferrer" className="hover:text-link hover:underline">
              {p.title}
            </a>
          ) : (
            p.title
          )}
        </h3>
        <p className="mt-1 text-sm text-muted-foreground">
          {[a.slice(0, 6).join(", ") + (a.length > 6 ? " and others" : ""), p.year, p.container]
            .filter(Boolean)
            .join(" · ")}
        </p>
        {p.abstract && (
          <>
            <p className={`mt-2 text-sm leading-relaxed ${more ? "" : "line-clamp-3"}`}>{p.abstract}</p>
            <button
              type="button"
              className="mt-1 text-sm text-link underline underline-offset-2 hover:decoration-2"
              onClick={() => setMore(!more)}
            >
              {more ? "Show less" : "Show more"}
            </button>
          </>
        )}
        <div className="mt-2 flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
          <Badge>{record.source_name ?? label(p.source)}</Badge>
          {record.retracted && <Badge tone="bad">Retracted</Badge>}
          {st && <Badge tone={st.tone}>{st.text}</Badge>}
          {typeof cited === "number" && <span>{num(cited)} citations</span>}
          {p.doi && <span className="break-all">DOI {p.doi}</span>}
          {p.retrieved_at && <span>Retrieved {dateTime(p.retrieved_at)}</span>}
          {action}
        </div>
      </div>
    </li>
  );
}

function useExport() {
  const [text, setText] = useState<AnswerOf<"/literature/export", "post"> | null>(null);
  const run = useAction(async (format: string, ref: References) => {
    const r = await api.post("/literature/export", {
      ...ref,
      format: format as BodyOf<"/literature/export", "post">["format"],
    });
    if (EXT[format])
      saveBlob(
        new Blob([typeof r.text === "string" ? r.text : JSON.stringify(r.text, null, 2)], { type: "text/plain" }),
        `references.${EXT[format]}`,
      );
    if (!EXT[format] || r.warnings.length) setText(r);
  });
  const modal = (
    <Modal wide open={!!text} onClose={() => setText(null)} title="References">
      {text && (
        <div className="space-y-4">
          {!!text.warnings.length && (
            <Notice tone="warn" title="Details to add from the source">
              <ul className="max-h-40 list-disc space-y-1 overflow-y-auto pl-4">
                {text.warnings.map((w: string, i: number) => (
                  <li key={i}>{w}</li>
                ))}
              </ul>
            </Notice>
          )}
          {!EXT[text.format] && (
            <>
              <pre className="max-h-96 overflow-auto rounded-lg bg-muted p-4 font-sans text-sm leading-relaxed whitespace-pre-wrap">
                {text.text}
              </pre>
              <Button variant="outline" onClick={() => navigator.clipboard.writeText(text.text)}>
                Copy
              </Button>
            </>
          )}
        </div>
      )}
    </Modal>
  );
  return { run, modal };
}
function ExportBar({
  x,
  refs,
  disabled,
}: {
  x: ReturnType<typeof useExport>;
  refs: () => References;
  disabled: boolean;
}) {
  const [fmt, setFmt] = useState("bibtex");
  return (
    <>
      <Select
        aria-label="Export format"
        className="w-32"
        options={FORMATS}
        value={fmt}
        onChange={(e) => setFmt(e.target.value)}
      />
      <Button
        variant="outline"
        icon={Download}
        disabled={disabled}
        pending={x.run.pending}
        onClick={() => x.run.run(fmt, refs())}
      >
        Export
      </Button>
    </>
  );
}

function SearchPapers() {
  const projects = useProjects(),
    x = useExport();
  const [f, setF] = useState({ q: "", source: "", from_year: "" }),
    [project, setProject] = useState(""),
    [res, setRes] = useState<AnswerOf<"/literature/search"> | null>(null),
    [picked, setPicked] = useState<Record<string, Found>>({}),
    [saved, setSaved] = useState<Set<string>>(new Set()),
    [note, setNote] = useState("");
  const search = useAction(async () => {
    setPicked({});
    setNote("");
    setRes(await api.get(`/literature/search${qs({ ...f, limit: 25, project_id: project })}`));
  });
  const save = useAction(async (list: Found[]) => {
    const r = await api.post("/literature/papers", { project_id: project || null, papers: list as PaperIn[] });
    if (project)
      for (const p of list)
        await api
          .post(`/projects/${project}/references`, {
            ref_type: (p.type ?? "article") as PaperIn["type"],
            title: p.title,
            authors: p.authors as PaperIn["authors"],
            year: p.year ?? null,
            venue: p.container ?? "",
            doi: p.doi ?? null,
            url: p.url ?? null,
            abstract: p.abstract ?? "",
            source: p.source ?? "literature search",
            retrieved_at: p.retrieved_at ?? null,
          })
          .catch((e) => {
            if (e.status !== 409) throw e;
          });
    setSaved((s) => new Set([...s, ...list.map((p) => project + key(p))]));
    setNote(
      `${r.total} saved${r.skipped_duplicates ? `, ${r.skipped_duplicates} already in your collection` : ""}.${project ? " You can cite them in the thesis of this project." : ""}`,
    );
  });
  const rows = items(res),
    list = Object.values(picked),
    failed = (res?.sources ?? []).filter((s) => s.status === "failed");
  return (
    <>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          search.run();
        }}
        className="grid gap-3 md:grid-cols-[1fr_12rem_8rem_auto] md:items-end"
      >
        <Field label="Search words">
          <Input
            required
            minLength={2}
            maxLength={500}
            placeholder="predictive maintenance deep learning"
            value={f.q}
            onChange={(e) => setF({ ...f, q: e.target.value })}
          />
        </Field>
        <Field label="Index">
          <Select options={SOURCES} value={f.source} onChange={(e) => setF({ ...f, source: e.target.value })} />
        </Field>
        <Field label="From year">
          <Input
            type="number"
            min={1500}
            max={2100}
            value={f.from_year}
            onChange={(e) => setF({ ...f, from_year: e.target.value })}
          />
        </Field>
        <Button type="submit" icon={Search} pending={search.pending}>
          Search
        </Button>
      </form>
      <div className="mt-6">
        <ErrorNote error={search.error} />
      </div>
      {search.pending ? (
        <Skeleton rows={5} className="mt-4" />
      ) : (
        res && (
          <Card className="mt-4">
            <div className="flex flex-wrap items-center gap-3 border-b border-border pb-4">
              <p className="mr-auto text-sm text-muted-foreground">
                {num(rows.length)} papers, retrieved {dateTime(res.retrieved_at)}
                {list.length ? ` · ${list.length} selected` : ""}
              </p>
              <Select
                aria-label="Save to project"
                className="w-52"
                placeholder="My collection only"
                options={projects.options}
                value={project}
                onChange={(e) => setProject(e.target.value)}
              />
              <Button icon={BookmarkPlus} disabled={!list.length} pending={save.pending} onClick={() => save.run(list)}>
                Save selected
              </Button>
              <ExportBar x={x} disabled={!list.length} refs={() => ({ references: list as PaperIn[] })} />
              <LinkButton variant="ghost" icon={BellPlus} href={`/alerts${qs({ topic: f.q, project })}`}>
                Watch this topic
              </LinkButton>
            </div>
            <div className="mt-3 space-y-2">
              <ErrorNote error={x.run.error ?? save.error} />
              {note && <Notice tone="good">{note}</Notice>}
              {!!failed.length && (
                <Notice tone="warn">No answer from {failed.map((s) => label(s.source)).join(", ")}.</Notice>
              )}
              {res.note && <p className="text-sm text-muted-foreground">{res.note}</p>}
            </div>
            {rows.length ? (
              <ul className="divide-y divide-border">
                {rows.map((p, i) => {
                  const done = saved.has(project + key(p));
                  return (
                    <Paper
                      key={key(p) + i}
                      p={p}
                      picked={!!picked[key(p)]}
                      toggle={() =>
                        setPicked((o) => {
                          const n = { ...o };
                          if (n[key(p)]) delete n[key(p)];
                          else n[key(p)] = p;
                          return n;
                        })
                      }
                      action={
                        <Button
                          size="sm"
                          variant="ghost"
                          icon={done ? CheckIcon : BookmarkPlus}
                          disabled={done || save.pending}
                          onClick={() => save.run([p])}
                        >
                          {done ? "Saved" : "Save"}
                        </Button>
                      }
                    />
                  );
                })}
              </ul>
            ) : (
              <Empty title="No papers found">Try fewer or broader words, or another index.</Empty>
            )}
          </Card>
        )
      )}
      {x.modal}
    </>
  );
}

function Collection() {
  const projects = useProjects(),
    x = useExport();
  const [find, setFind] = useState(""),
    [live, setLive] = useState(""),
    [project, setProject] = useState(""),
    [offset, setOffset] = useState(0),
    [picked, setPicked] = useState<string[]>([]);
  const q = useApi(`/literature/papers${qs({ project_id: project, q: live, limit: 25, offset })}`);
  const check = useAction(async (p: Saved) => {
    if (!p.doi) return;
    await api.post("/literature/verify-doi", { doi: p.doi, paper_id: p.id });
    q.reload();
  });
  return (
    <Card>
      <form
        className="mb-4 flex flex-wrap items-center gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          setLive(find);
          setOffset(0);
        }}
      >
        <Input
          aria-label="Search saved papers"
          className="min-w-52 flex-1"
          placeholder="Search saved papers"
          value={find}
          onChange={(e) => setFind(e.target.value)}
        />
        <Select
          aria-label="Project"
          className="w-52"
          placeholder="All saved papers"
          options={projects.options}
          value={project}
          onChange={(e) => {
            setProject(e.target.value);
            setOffset(0);
            setPicked([]);
          }}
        />
        <ExportBar x={x} disabled={!picked.length} refs={() => ({ paper_ids: picked })} />
      </form>
      <ErrorNote error={x.run.error ?? check.error} />
      <Load
        q={q}
        empty={
          <Empty icon={Library} title={live ? "Nothing matches" : "No saved papers yet"}>
            Papers you save from a search are kept here with their source and date.
          </Empty>
        }
      >
        {(d) => (
          <>
            <ul className="divide-y divide-border">
              {items(d).map((p) => (
                <Paper
                  key={p.id}
                  p={p}
                  picked={picked.includes(p.id)}
                  toggle={() => setPicked((o) => (o.includes(p.id) ? o.filter((i) => i !== p.id) : [...o, p.id]))}
                  action={
                    <>
                      {p.doi && (
                        <Button size="sm" variant="ghost" pending={check.pending} onClick={() => check.run(p)}>
                          Check DOI
                        </Button>
                      )}
                      <Confirm
                        iconOnly
                        icon={Trash2}
                        label="Remove paper"
                        title="Remove this paper?"
                        body="It leaves your collection. References in a project are kept."
                        confirmLabel="Remove"
                        onConfirm={async () => {
                          await api.del(`/literature/papers/${p.id}`);
                          setPicked((o) => o.filter((i) => i !== p.id));
                          q.reload();
                        }}
                      />
                    </>
                  }
                />
              ))}
            </ul>
            <Pager total={d.total} limit={25} offset={offset} onChange={setOffset} />
          </>
        )}
      </Load>
      {x.modal}
    </Card>
  );
}

function Dois() {
  const [dois, setDois] = useState(""),
    [out, setOut] = useState<Shape<"DoiCheck">[]>([]);
  const run = useAction(async () => {
    const all: Shape<"DoiCheck">[] = [];
    for (const doi of [...new Set(dois.split(/[\s,]+/).filter(Boolean))].slice(0, 50)) {
      try {
        all.push(await api.post("/literature/verify-doi", { doi }));
      } catch (e) {
        all.push({ doi, status: "unverified", reason: (e as ApiError).message });
        if (["subscription_required", "rate_limited"].includes((e as ApiError).code)) {
          setOut([...all]);
          throw e;
        }
      }
      setOut([...all]);
    }
  });
  return (
    <Card
      title="Check DOIs against the registry"
      description="Up to 50 at a time, separated by spaces, commas or new lines."
    >
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          setOut([]);
          run.run();
        }}
      >
        <Textarea
          aria-label="DOIs"
          required
          rows={5}
          value={dois}
          onChange={(e) => setDois(e.target.value)}
          placeholder="10.1000/xyz123"
          className="font-mono"
        />
        <Button type="submit" pending={run.pending}>
          Check
        </Button>
      </form>
      <div className="mt-4">
        <ErrorNote error={run.error} />
      </div>
      {!!out.length && (
        <ul className="mt-6 divide-y divide-border">
          {out.map((c, i) => {
            const s = DOI[c.status] ?? { text: label(c.status), tone: "neutral" as const },
              r = c.record;
            return (
              <li key={i} className="py-4">
                <p className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-sm break-all">{c.doi}</span>
                  <Badge tone={s.tone}>{s.text}</Badge>
                </p>
                {r?.title && (
                  <p className="mt-1 text-sm">
                    {[r.title, (r.authors ?? []).slice(0, 3).map(personName).join(", "), r.year, r.container]
                      .filter(Boolean)
                      .join(" · ")}
                  </p>
                )}
                <p className="mt-1 text-sm text-muted-foreground">
                  {c.reason}
                  {c.hint ? ` ${c.hint}` : ""}
                </p>
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}

function Trends() {
  const [q, setQ] = useState(""),
    [out, setOut] = useState<AnswerOf<"/literature/trends"> | null>(null);
  const run = useAction(async () => setOut(await api.get(`/literature/trends${qs({ q })}`)));
  return (
    <Card title="Papers in each year" description="How many works match your words, counted by OpenAlex.">
      <form
        className="flex gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          run.run();
        }}
      >
        <Input
          aria-label="Topic"
          required
          minLength={2}
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="remaining useful life bearings"
        />
        <Button type="submit" pending={run.pending}>
          Count
        </Button>
      </form>
      <div className="mt-4 space-y-4">
        <ErrorNote error={run.error} />
        {out && (
          <>
            <Columns
              label="Papers in each year"
              data={out.per_year.map((y) => ({ label: String(y.year), value: y.count }))}
            />
            <p className="text-sm text-muted-foreground">
              {out.current_year_incomplete ? "The last year is not complete. " : ""}
              {out.note} Retrieved {dateTime(out.retrieved_at)}.
            </p>
          </>
        )}
      </div>
    </Card>
  );
}

export default function Literature() {
  const [tab, setTab] = useState("search");
  return (
    <>
      <PageHeader
        title="Literature"
        description="Search academic indexes, keep the papers you need, and check that DOIs are real. Search words are sent to the index you choose."
      />
      <Tabs
        tabs={[
          { id: "search", label: "Search papers" },
          { id: "saved", label: "Saved papers" },
          { id: "doi", label: "Check DOIs" },
          { id: "trends", label: "Trends" },
        ]}
        value={tab}
        onChange={setTab}
      />
      {tab === "search" ? <SearchPapers /> : tab === "saved" ? <Collection /> : tab === "doi" ? <Dois /> : <Trends />}
    </>
  );
}
