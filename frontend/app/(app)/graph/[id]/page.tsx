/* eslint-disable @typescript-eslint/no-explicit-any */
"use client";
import { use, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { RefreshCw, Trash2 } from "lucide-react";
import { api, useAction, useApi } from "@/components/app/client";
import {
  Badge,
  Button,
  Card,
  Confirm,
  Empty,
  ErrorNote,
  Input,
  Load,
  Notice,
  PageHeader,
  Select,
  Skeleton,
} from "@/components/app/kit";
import { ExportMenu, JobStatus, Standing, isRunning } from "@/components/app/research";
import { GraphCanvas, dot } from "@/components/app/graph-canvas";
import { label, num } from "@/components/app/format";
import { cn } from "@/lib/utils";

/** A paper that came from a file is named by the file's id, which says nothing to a reader. */
const UUID = /^[0-9a-f]{8}-[0-9a-f-]{27}$/;
const same = (a: string[], x: string) => (a.includes(x) ? a.filter((y) => y !== x) : [...a, x]);

function Node({ graph, id, onOpen }: { graph: string; id: string; onOpen: (id: string) => void }) {
  const q = useApi(`/graphs/${graph}/nodes/${id}`);
  return (
    <Load q={q} rows={4}>
      {(n) => (
        <div className="space-y-4">
          <div>
            <p className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
              <span className={cn("size-2.5 rounded-full", dot(n.type))} />
              {label(n.type)}
              {n.year ? ` · ${n.year}` : ""}
              {n.retracted && <Badge tone="bad">Retracted</Badge>}
            </p>
            <p className="mt-1 font-medium break-words">{n.label}</p>
            <p className="mt-1 flex flex-wrap gap-3 text-sm">
              {n.data.doi && (
                <a
                  className="text-link underline underline-offset-2 hover:decoration-2"
                  href={`https://doi.org/${n.data.doi}`}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  DOI {n.data.doi}
                </a>
              )}
              {n.data.document_id && (
                <Link
                  className="text-link underline underline-offset-2 hover:decoration-2"
                  href={`/documents/${n.data.document_id}`}
                >
                  Open the file
                </Link>
              )}
            </p>
          </div>
          <h3 className="text-sm font-semibold">{num(n.links.length)} relationships</h3>
          <ul className="space-y-3">
            {n.links.map((e: any) => (
              <li key={e.id} className="border-l-2 border-border pl-3 text-sm">
                <p className="flex flex-wrap items-center gap-2">
                  <span className="text-muted-foreground">
                    {e.direction === "in" ? "From" : ""} {label(e.type).toLowerCase()}
                  </span>
                  <Standing value={e.standing} />
                </p>
                <button
                  type="button"
                  className="mt-0.5 text-left font-medium hover:text-link hover:underline"
                  onClick={() => onOpen(e.node.id)}
                >
                  {e.node.label}
                </button>
                {e.quote && e.quote !== e.node.label && e.quote !== n.label && (
                  <blockquote className="mt-1 font-document">“{e.quote}”</blockquote>
                )}
                <p className="mt-0.5 text-xs text-muted-foreground">
                  {[e.basis, e.source && !UUID.test(e.source) && `Source: ${e.source}`, e.page && `p. ${e.page}`]
                    .filter(Boolean)
                    .join(" ")}
                </p>
              </li>
            ))}
          </ul>
        </div>
      )}
    </Load>
  );
}

export default function Graph({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params),
    router = useRouter();
  const [types, setTypes] = useState<string[]>([]),
    [relation, setRelation] = useState(""),
    [standing, setStanding] = useState(""),
    [find, setFind] = useState(""),
    [live, setLive] = useState(""),
    [node, setNode] = useState<string | null>(null),
    [list, setList] = useState(false);
  const p = new URLSearchParams();
  types.forEach((t) => p.append("types", t));
  if (relation) p.append("relations", relation);
  if (standing) p.set("standing", standing);
  if (live) p.set("q", live);
  const base = useApi(`/graphs/${id}?limit=10`),
    q = useApi(`/graphs/${id}?${p}`),
    shown = q.data;
  const reload = () => {
    base.reload();
    q.reload();
  };
  const again = useAction(async () => {
    await api.post(`/graphs/${id}/rebuild`, { citations: true });
    reload();
  });
  return (
    <Load page={{ href: "/graph", label: "Research Knowledge Graph" }} q={base} rows={6}>
      {(g) => (
        <>
          <PageHeader
            back={{ href: "/graph", label: "Research Knowledge Graph" }}
            title={g.name}
            description={g.topic !== g.name ? g.topic : undefined}
            actions={
              <>
                <Link
                  className="self-center text-sm text-link underline underline-offset-2 hover:decoration-2"
                  href={`/analysis/${g.collection_id}`}
                >
                  Open its collection
                </Link>
                <Button
                  variant="outline"
                  icon={RefreshCw}
                  pending={again.pending}
                  disabled={isRunning(g.job)}
                  onClick={() => again.run()}
                >
                  Build again
                </Button>
                <Confirm
                  icon={Trash2}
                  size="md"
                  label="Delete"
                  title="Delete this graph?"
                  body="The papers and the collection are kept."
                  onConfirm={async () => {
                    await api.del(`/graphs/${id}`);
                    router.push("/graph");
                  }}
                />
              </>
            }
          />
          <div className="mb-4 space-y-3">
            <JobStatus job={g.job} reload={reload} working="Building the graph" />
            <ErrorNote error={again.error} />
            {!!g.notes?.length && (
              <details className="rounded-lg border border-border bg-card px-4 py-3 text-sm">
                <summary className="cursor-pointer font-medium">Notes about this graph</summary>
                <ul className="mt-2 list-disc space-y-1 pl-5 text-muted-foreground">
                  {g.notes.map((n: string) => (
                    <li key={n}>{n}</li>
                  ))}
                </ul>
              </details>
            )}
          </div>
          {!g.built_at ? (
            !isRunning(g.job) && (
              <Card>
                <Empty title="This graph was not built" />
              </Card>
            )
          ) : (
            <>
              <div className="mb-3 flex flex-wrap items-start gap-3">
                <form
                  className="flex min-w-60 flex-1 gap-2"
                  onSubmit={(e) => {
                    e.preventDefault();
                    setLive(find.trim());
                    setNode(null);
                  }}
                >
                  <Input
                    aria-label="Find in the graph"
                    placeholder="Find a topic, paper or author"
                    value={find}
                    onChange={(e) => {
                      setFind(e.target.value);
                      if (!e.target.value) setLive("");
                    }}
                  />
                  <Button type="submit" variant="outline">
                    Find
                  </Button>
                </form>
                <Select
                  aria-label="Relationship"
                  className="w-52"
                  placeholder="All relationships"
                  options={Object.keys(g.relation_types)
                    .sort()
                    .map((t) => ({ value: t, label: `${label(t)} (${g.relation_types[t]})` }))}
                  value={relation}
                  onChange={(e) => setRelation(e.target.value)}
                />
                <Select
                  aria-label="Evidence"
                  className="w-60"
                  placeholder="Evidenced and inferred"
                  options={[
                    { value: "evidenced", label: `Evidenced (${g.standings.evidenced ?? 0})` },
                    { value: "inferred", label: `Inferred (${g.standings.inferred ?? 0})` },
                  ]}
                  value={standing}
                  onChange={(e) => setStanding(e.target.value)}
                />
                <ExportMenu
                  path={`/graphs/${id}/export`}
                  name="knowledge-graph"
                  formats={[
                    { value: "html", label: "Web page" },
                    { value: "graphml", label: "GraphML" },
                    { value: "csv", label: "CSV" },
                    { value: "json", label: "JSON" },
                  ]}
                />
              </div>
              <div role="group" aria-label="Show only these kinds" className="mb-4 flex flex-wrap gap-2">
                {Object.entries(g.node_types)
                  .sort()
                  .map(([t, n]) => (
                    <button
                      key={t}
                      type="button"
                      aria-pressed={types.includes(t)}
                      onClick={() => {
                        setTypes(same(types, t));
                        setNode(null);
                      }}
                      className={cn(
                        "inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring",
                        types.includes(t)
                          ? "border-primary bg-accent font-medium text-accent-foreground"
                          : "border-border bg-card",
                      )}
                    >
                      <span
                        className={cn("size-2.5", t === "paper" ? "rounded-full" : "rounded-[3px]", dot(t))}
                        aria-hidden
                      />
                      {label(t)} {num(n as number)}
                    </button>
                  ))}
                <Button size="sm" variant="ghost" onClick={() => setList(!list)}>
                  {list ? "Show the map" : "Show as a list"}
                </Button>
              </div>
              <ErrorNote error={q.error} />
              <div className="grid items-start gap-4 xl:grid-cols-[1fr_22rem]">
                {!shown ? (
                  <Skeleton rows={6} />
                ) : !shown.nodes.length ? (
                  <Card>
                    <Empty title="Nothing matches">Change the filters or the search.</Empty>
                  </Card>
                ) : list ? (
                  <Card flush>
                    <ul className="max-h-[62dvh] divide-y divide-border overflow-y-auto">
                      {shown.nodes.map((n: any) => (
                        <li key={n.id}>
                          <button
                            type="button"
                            className="flex w-full items-center gap-3 px-5 py-2.5 text-left text-sm hover:bg-muted/40"
                            onClick={() => setNode(n.id)}
                          >
                            <span className="w-24 shrink-0 text-muted-foreground">{label(n.type)}</span>
                            <span className="min-w-0 flex-1">{n.label}</span>
                            <span className="tabular-nums">{n.degree}</span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  </Card>
                ) : (
                  <GraphCanvas nodes={shown.nodes} links={shown.relations} selected={node} onSelect={setNode} />
                )}
                <Card title="Details" className="xl:max-h-[62dvh] xl:overflow-y-auto">
                  {node ? (
                    <Node graph={id} id={node} onOpen={setNode} />
                  ) : (
                    <p className="text-sm text-muted-foreground">
                      Choose a node to see its relationships and the passages behind them.
                    </p>
                  )}
                </Card>
              </div>
              {shown && shown.matching > shown.nodes.length && (
                <div className="mt-3">
                  <Notice>
                    The {num(shown.nodes.length)} best connected of {num(shown.matching)} nodes are shown. Use the
                    filters or the search to see the others.
                  </Notice>
                </div>
              )}
            </>
          )}
        </>
      )}
    </Load>
  );
}
