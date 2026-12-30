/* eslint-disable @typescript-eslint/no-explicit-any */
"use client";
import { useState } from "react";
import { BookmarkPlus, Check as CheckIcon, Download, Search, Table2 } from "lucide-react";
import { api, ApiError, items, qs, useAction } from "@/components/app/client";
import { Badge, Button, Card, Empty, ErrorNote, Field, Input, Notice, PageHeader, Select, Skeleton, Tabs } from "@/components/app/kit";
import { Result } from "@/components/app/result";
import { useProjects } from "@/components/app/session";
import { dateTime, label, num, toLines } from "@/components/app/format";

const SOURCES = [{ value: "openalex", label: "OpenAlex" }, { value: "crossref", label: "Crossref" }, { value: "pubmed", label: "PubMed" }, { value: "semantic_scholar", label: "Semantic Scholar" }, { value: "zotero", label: "Zotero" }];
const authors = (p: any) => (Array.isArray(p.authors) ? p.authors.map((a: any) => (typeof a === "string" ? a : a.name ?? [a.given, a.family].filter(Boolean).join(" "))) : toLines(p.authors).split("; ")).filter(Boolean) as string[];
const key = (p: any) => String(p.doi ?? p.id ?? p.url ?? p.title);

function Paper({ p, picked, toggle, project }: { p: any; picked: boolean; toggle: () => void; project: string }) {
  const [more, setMore] = useState(false), [saved, setSaved] = useState("");
  const save = useAction(async () => { await api.post(`/projects/${project}/references`, { ref_type: "article", title: p.title, authors: authors(p), year: p.year ?? null, venue: p.venue ?? p.journal ?? "", doi: p.doi ?? null, url: p.url ?? null, abstract: p.abstract ?? "", source: p.source ?? "literature search", retrieved_at: p.retrieved_at ?? null }); setSaved(project); });
  const a = authors(p); const href = p.doi ? `https://doi.org/${p.doi}` : /^https?:/.test(p.url ?? "") ? p.url : null;
  return <li className="flex gap-4 py-5"><input type="checkbox" checked={picked} onChange={toggle} aria-label={`Select ${p.title}`} className="mt-1.5 size-4 shrink-0 accent-primary" /><div className="min-w-0 flex-1">
    <h3 className="font-semibold leading-snug">{href ? <a href={href} target="_blank" rel="noopener noreferrer" className="hover:text-link hover:underline">{p.title}</a> : p.title}</h3>
    <p className="mt-1 text-sm text-muted-foreground">{[a.slice(0, 6).join(", ") + (a.length > 6 ? " and others" : ""), p.year, p.venue ?? p.journal].filter(Boolean).join(" · ")}</p>
    {p.abstract && <><p className={`mt-2 text-sm leading-relaxed ${more ? "" : "line-clamp-3"}`}>{p.abstract}</p><button type="button" className="mt-1 text-sm text-link hover:underline" onClick={() => setMore(!more)}>{more ? "Show less" : "Show more"}</button></>}
    <div className="mt-2 flex flex-wrap items-center gap-2 text-sm text-muted-foreground">{p.source && <Badge>{label(p.source)}</Badge>}{(p.is_retracted ?? p.retracted) && <Badge tone="bad">Retracted</Badge>}{(p.cited_by_count ?? p.citations) !== undefined && (p.cited_by_count ?? p.citations) !== null && <span>{num(p.cited_by_count ?? p.citations)} citations</span>}{p.doi && <span className="break-all">DOI {p.doi}</span>}
      <Button size="sm" variant="ghost" icon={saved === project && saved ? CheckIcon : BookmarkPlus} disabled={!project || saved === project} pending={save.pending} title={project ? undefined : "Choose a project first"} onClick={() => save.run()}>{saved && saved === project ? "Saved" : "Save to project"}</Button></div>
    <ErrorNote error={save.error} />
  </div></li>;
}

export default function Literature() {
  const projects = useProjects(); const [tab, setTab] = useState("search");
  const [f, setF] = useState({ q: "", source: "openalex", year_from: "", year_to: "" }), [project, setProject] = useState("");
  const [res, setRes] = useState<any>(null), [picked, setPicked] = useState<Record<string, any>>({});
  const [dois, setDois] = useState(""), [checked, setChecked] = useState<any[]>([]), [fmt, setFmt] = useState("bibtex"), [matrix, setMatrix] = useState<any>(null);
  const search = useAction(async () => { setPicked({}); setMatrix(null); setRes(await api.get(`/literature/search${qs({ ...f, limit: 25 })}`)); });
  const verify = useAction(async () => { const out: any[] = []; for (const doi of dois.split(/[\s,]+/).filter(Boolean).slice(0, 50)) { try { out.push({ doi, ...(await api.post("/literature/verify-doi", { doi })) }); } catch (e) { out.push({ doi, failed: (e as ApiError).message }); } setChecked([...out]); } });
  const list = Object.values(picked);
  const doExport = useAction(async () => api.postDownload("/literature/export", `references.${{ bibtex: "bib", ris: "ris", csv: "csv" }[fmt]}`, { format: fmt, papers: list }));
  const doMatrix = useAction(async () => setMatrix(await api.post("/literature/matrix", { papers: list, project_id: project || null })));
  const rows = items(res?.results ?? res?.papers ?? res);
  const meta = res ?? {};
  return <>
    <PageHeader title="Literature" description="Search academic indexes, check that DOIs are real, and collect references into a project. Search words are sent to the index you choose." />
    <Tabs tabs={[{ id: "search", label: "Search papers" }, { id: "doi", label: "Verify DOIs" }]} value={tab} onChange={setTab} />
    {tab === "search" ? <>
      <form onSubmit={(e) => { e.preventDefault(); search.run(); }} className="grid gap-3 md:grid-cols-[1fr_12rem_7rem_7rem_auto] md:items-end"><Field label="Search words"><Input required minLength={2} placeholder="predictive maintenance deep learning" value={f.q} onChange={(e) => setF({ ...f, q: e.target.value })} /></Field><Field label="Index"><Select options={SOURCES} value={f.source} onChange={(e) => setF({ ...f, source: e.target.value })} /></Field><Field label="From year"><Input type="number" min={1800} max={2100} value={f.year_from} onChange={(e) => setF({ ...f, year_from: e.target.value })} /></Field><Field label="To year"><Input type="number" min={1800} max={2100} value={f.year_to} onChange={(e) => setF({ ...f, year_to: e.target.value })} /></Field><Button type="submit" icon={Search} pending={search.pending}>Search</Button></form>
      <div className="mt-6"><ErrorNote error={search.error} /></div>
      {search.pending ? <Skeleton rows={5} className="mt-4" /> : res && <Card className="mt-4">
        <div className="flex flex-wrap items-center gap-3 border-b border-border pb-4"><p className="mr-auto text-sm text-muted-foreground">{num(meta.total ?? rows.length)} results{meta.source ? ` from ${label(meta.source)}` : ""}{meta.retrieved_at ? `, retrieved ${dateTime(meta.retrieved_at)}` : ""}{list.length ? ` · ${list.length} selected` : ""}</p><Select aria-label="Save to project" className="w-52" placeholder="Choose a project" options={projects.options} value={project} onChange={(e) => setProject(e.target.value)} /><Button variant="outline" icon={Table2} disabled={!list.length} pending={doMatrix.pending} onClick={() => doMatrix.run()}>Matrix</Button><Select aria-label="Export format" className="w-28" options={[{ value: "bibtex", label: "BibTeX" }, { value: "ris", label: "RIS" }, { value: "csv", label: "CSV" }]} value={fmt} onChange={(e) => setFmt(e.target.value)} /><Button variant="outline" icon={Download} disabled={!list.length} pending={doExport.pending} onClick={() => doExport.run()}>Export</Button></div>
        <div className="mt-3 space-y-2"><ErrorNote error={doExport.error} /><ErrorNote error={doMatrix.error} />{(Array.isArray(meta.warnings) ? meta.warnings : []).map((w: any, i: number) => <Notice key={i} tone="warn">{typeof w === "string" ? w : w.message}</Notice>)}</div>
        {matrix && <div className="my-5"><h3 className="mb-3 font-semibold">Literature matrix</h3><Result data={matrix.rows ?? matrix.matrix ?? matrix} /></div>}
        {rows.length ? <ul className="divide-y divide-border">{rows.map((p, i) => <Paper key={key(p) + i} p={{ source: meta.source, retrieved_at: meta.retrieved_at, ...p }} project={project} picked={!!picked[key(p)]} toggle={() => setPicked((x) => { const n = { ...x }; if (n[key(p)]) delete n[key(p)]; else n[key(p)] = p; return n; })} />)}</ul> : <Empty title="No papers found">Try fewer or broader words, or another index.</Empty>}
      </Card>}
    </> : <Card title="Check DOIs against the registry" description="Up to 50 at a time, separated by spaces, commas or new lines."><form className="space-y-4" onSubmit={(e) => { e.preventDefault(); setChecked([]); verify.run(); }}><textarea aria-label="DOIs" required rows={5} value={dois} onChange={(e) => setDois(e.target.value)} placeholder="10.1000/xyz123" className="w-full rounded-md border border-input bg-background p-3 font-mono text-sm outline-none focus-visible:ring-[3px] focus-visible:ring-ring/40" /><Button type="submit" pending={verify.pending}>Verify</Button></form><ErrorNote error={verify.error} />
      {!!checked.length && <ul className="mt-6 divide-y divide-border">{checked.map((c, i) => { const r = c.record ?? c.metadata ?? c.paper ?? c; const good = c.exists ?? c.verified ?? c.valid ?? c.found ?? (c.status ? c.status === "verified" : undefined); return <li key={i} className="py-4"><p className="flex flex-wrap items-center gap-2"><span className="font-mono text-sm break-all">{c.doi}</span>{c.failed ? <Badge tone="warn">Could not be checked</Badge> : <Badge tone={good === true ? "good" : good === false ? "bad" : "neutral"}>{good === true ? "Registered" : good === false ? "Not found" : label(c.status ?? "Checked")}</Badge>}{(c.retracted ?? r.is_retracted) && <Badge tone="bad">Retracted</Badge>}</p><p className="mt-1 text-sm text-muted-foreground">{c.failed ?? [r.title, authors(r).slice(0, 3).join(", "), r.year, r.venue ?? r.journal].filter(Boolean).join(" · ")}</p></li>; })}</ul>}</Card>}
  </>;
}
