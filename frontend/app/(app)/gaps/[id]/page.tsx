"use client";
import { use, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { RefreshCw, Trash2 } from "lucide-react";
import { api, type BodyOf, items, type Shape, useAction, useApi } from "@/components/app/client";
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
  Status,
  Tabs,
  Textarea,
} from "@/components/app/kit";
import {
  AiOptions,
  Contradictions,
  ExportMenu,
  Grade,
  JobStatus,
  Passages,
  Standing,
  isRunning,
  useAiChoice,
} from "@/components/app/research";
import { date, label, num, personName } from "@/components/app/format";

const SOURCES = [
  { value: "openalex", label: "OpenAlex" },
  { value: "crossref", label: "Crossref" },
  { value: "semantic_scholar", label: "Semantic Scholar" },
  { value: "pubmed", label: "PubMed" },
];

function SearchGap({
  base,
  gap,
  done,
}: {
  base: `/gap-analyses/${string}/gaps/${string}`;
  gap: Shape<"GapOut">;
  done: () => void;
}) {
  const [query, setQuery] = useState(gap.search_query.slice(0, 500)),
    [source, setSource] = useState("openalex"),
    [res, setRes] = useState<Shape<"GapSearch"> | null>(null),
    [hit, setHit] = useState<string[]>([]);
  const run = useAction(async () => {
    setHit([]);
    setRes(
      await api.post(`${base}/search`, {
        query,
        source: source as Shape<"app__modules__gaps__router__SearchIn">["source"],
      }),
    );
  });
  const failed = (res?.sources ?? []).some((s) => s.status !== "ok");
  const keep = useAction(async () => {
    if (!res) return;
    await api.post(`${base}/searches`, { database: res.database, query, hits: res.total, relevant: hit });
    done();
  });
  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground">
        Look for work that already fills this gap, tick what does, and record the search. The confidence is then graded
        again.
      </p>
      <form
        className="flex flex-wrap gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          run.run();
        }}
      >
        <Input
          aria-label="Search words"
          className="min-w-60 flex-1"
          required
          minLength={3}
          maxLength={500}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <Select
          aria-label="Index"
          className="w-44"
          options={SOURCES}
          value={source}
          onChange={(e) => setSource(e.target.value)}
        />
        <Button type="submit" pending={run.pending}>
          Search
        </Button>
      </form>
      <ErrorNote error={run.error} />
      {res &&
        (failed ? (
          <Notice tone="warn">The index did not answer, so this search cannot be recorded. Try another one.</Notice>
        ) : (
          <>
            <ul className="max-h-80 space-y-3 overflow-y-auto">
              {items(res).map((p, i) => {
                const t =
                  `${p.authors?.[0] ? personName(p.authors[0]) : "Unknown"} (${p.year ?? "n.d."}). ${p.title}`.slice(
                    0,
                    480,
                  );
                return (
                  <li key={i}>
                    <Check
                      label={
                        <>
                          {t}
                          {p.doi && <span className="block text-muted-foreground">{p.doi}</span>}
                        </>
                      }
                      checked={hit.includes(t)}
                      onChange={(e) => setHit(e.target.checked ? [...hit, t] : hit.filter((x) => x !== t))}
                    />
                  </li>
                );
              })}
            </ul>
            {!res.total && <p className="text-sm">No results.</p>}
            <ErrorNote error={keep.error} />
            <Button pending={keep.pending} onClick={() => keep.run()}>
              {hit.length ? `Record: ${hit.length} already address it` : "Record: none of these address it"}
            </Button>
          </>
        ))}
    </div>
  );
}

function Gap({ analysis, g, reload }: { analysis: string; g: Shape<"GapOut">; reload: () => void }) {
  const base = `/gap-analyses/${analysis}/gaps/${g.id}` as const,
    [open, setOpen] = useState<"" | "search" | "review">(""),
    [v, setV] = useState({ verification: g.verification, note: g.review_note });
  const save = useAction(async () => {
    await api.patch(base, v as BodyOf<`/gap-analyses/${string}/gaps/${string}`, "patch">);
    setOpen("");
    reload();
  });
  const why = g.confidence_detail ?? {};
  return (
    <Card>
      <div className="space-y-4">
        <div>
          <p className="mb-2 flex flex-wrap items-center gap-2">
            <Badge tone="info">{label(g.kind)}</Badge>
            <Standing value={g.standing} />
            <Grade value={g.confidence} />
            {g.verification !== "unverified" && <Status value={g.verification} />}
            {!g.present && <Badge>No longer found</Badge>}
          </p>
          <h2 className="font-semibold leading-snug">{g.statement}</h2>
        </div>
        <Passages title="Passages that support it" rows={g.supporting} />
        <Passages title="Passages against it" rows={g.contradicting} />
        {!!why.held_back_by?.length && (
          <div className="text-sm">
            <h3 className="font-semibold">Why the confidence is not higher</h3>
            <ul className="mt-1 list-disc space-y-0.5 pl-5 text-muted-foreground">
              {[...why.held_back_by, ...(why.to_strengthen ?? [])].map((x: string) => (
                <li key={x}>{x}</li>
              ))}
            </ul>
          </div>
        )}
        <div className="text-sm">
          <h3 className="font-semibold">Research opportunity</h3>
          <p className="mt-1">{g.opportunity}</p>
          {!!g.questions.length && (
            <ul className="mt-1 list-disc space-y-0.5 pl-5 text-muted-foreground">
              {g.questions.map((x: string) => (
                <li key={x}>{x}</li>
              ))}
            </ul>
          )}
        </div>
        {g.reviewed_by && (
          <p className="text-sm text-muted-foreground">
            {label(g.verification)} by {g.reviewed_by} on {date(g.reviewed_at)}.
            {g.review_note ? ` ${g.review_note}` : ""}
          </p>
        )}
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="outline" onClick={() => setOpen("search")}>
            Check with a search
          </Button>
          <Button size="sm" variant="outline" onClick={() => setOpen("review")}>
            Record your verdict
          </Button>
        </div>
      </div>
      <Modal wide open={open === "search"} onClose={() => setOpen("")} title="Check this gap">
        <SearchGap
          base={base}
          gap={g}
          done={() => {
            setOpen("");
            reload();
          }}
        />
      </Modal>
      <Modal open={open === "review"} onClose={() => setOpen("")} title="Your verdict">
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            save.run();
          }}
        >
          <Field label="Verdict">
            <Select
              options={[
                { value: "unverified", label: "Not verified" },
                { value: "verified", label: "Verified by me" },
                { value: "rejected", label: "Rejected" },
              ]}
              value={v.verification}
              onChange={(e) => setV({ ...v, verification: e.target.value })}
            />
          </Field>
          <Field label="Note">
            <Textarea maxLength={4000} value={v.note} onChange={(e) => setV({ ...v, note: e.target.value })} />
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

export default function Analysis({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params),
    q = useApi(`/gap-analyses/${id}`),
    router = useRouter(),
    choice = useAiChoice(),
    [tab, setTab] = useState("observation"),
    [kind, setKind] = useState(""),
    [again, setAgain] = useState(false);
  const run = useAction(async () => {
    await api.post(`/gap-analyses/${id}/run`, choice.v);
    setAgain(false);
    q.reload();
  });
  return (
    <Load page={{ href: "/gaps", label: "Research Gap Discovery" }} q={q} rows={6}>
      {(a) => {
        const rows = a.gaps.filter((g) => g.standing === tab && (!kind || g.kind === kind)),
          c = a.coverage ?? {};
        return (
          <>
            <PageHeader
              back={{ href: "/gaps", label: "Research Gap Discovery" }}
              title={a.question}
              actions={
                <>
                  <Link
                    className="self-center text-sm text-link underline underline-offset-2 hover:decoration-2"
                    href={`/analysis/${a.collection_id}`}
                  >
                    Open its collection
                  </Link>
                  <ExportMenu
                    path={`/gap-analyses/${id}/report`}
                    name="research-gaps"
                    disabled={!a.analysed_at}
                    formats={[
                      { value: "docx", label: "Word" },
                      { value: "pdf", label: "PDF" },
                      { value: "md", label: "Markdown" },
                    ]}
                  />
                  <Button variant="outline" icon={RefreshCw} disabled={isRunning(a.job)} onClick={() => setAgain(true)}>
                    Analyse again
                  </Button>
                  <Confirm
                    icon={Trash2}
                    size="md"
                    label="Delete"
                    title="Delete this analysis?"
                    body="Your verdicts on its gaps are deleted as well."
                    onConfirm={async () => {
                      await api.del(`/gap-analyses/${id}`);
                      router.push("/gaps");
                    }}
                  />
                </>
              }
            />
            <div className="mb-6 space-y-3">
              <JobStatus job={a.job} reload={q.reload} working="Looking for gaps" />
              {a.analysed_at && (
                <Notice
                  title={`${num(c.studies ?? 0)} papers read, ${num(c.checked ?? 0)} checked by a reader. Databases searched: ${(c.databases ?? []).join(", ") || "none recorded"}.`}
                >
                  Not finding papers does not prove that a gap exists.
                  {!!c.limits?.length && (
                    <ul className="mt-1 list-disc pl-5">
                      {c.limits.map((x: string) => (
                        <li key={x}>{x}</li>
                      ))}
                    </ul>
                  )}
                </Notice>
              )}
              {!!a.notes?.length && <Notice>{a.notes.join(" ")}</Notice>}
            </div>
            {a.analysed_at && (
              <>
                <Tabs
                  value={tab}
                  onChange={setTab}
                  tabs={[
                    {
                      id: "observation",
                      label: `Observations (${a.gaps.filter((g) => g.standing === "observation").length})`,
                    },
                    {
                      id: "hypothesis",
                      label: `AI hypotheses (${a.gaps.filter((g) => g.standing === "hypothesis").length})`,
                    },
                    { id: "contradictions", label: "Conflicting findings" },
                  ]}
                />
                {tab === "contradictions" ? (
                  <Card>
                    <Contradictions rows={a.contradictions?.contradictions ?? a.contradictions} />
                  </Card>
                ) : (
                  <>
                    <div className="mb-4 max-w-60">
                      <Select
                        aria-label="Kind of gap"
                        placeholder="All kinds"
                        options={[...new Set(a.gaps.map((g) => g.kind))]
                          .sort()
                          .map((k) => ({ value: k, label: label(k) }))}
                        value={kind}
                        onChange={(e) => setKind(e.target.value)}
                      />
                    </div>
                    <div className="space-y-4">
                      {rows.length ? (
                        rows.map((g) => <Gap key={g.id} analysis={id} g={g} reload={q.reload} />)
                      ) : (
                        <Card>
                          <Empty title="None">
                            {tab === "hypothesis" && "Analyse again with Claude to get hypotheses."}
                          </Empty>
                        </Card>
                      )}
                    </div>
                  </>
                )}
              </>
            )}
            <Modal open={again} onClose={() => setAgain(false)} title="Analyse again">
              <div className="space-y-4">
                <p className="text-sm text-muted-foreground">
                  Use this after papers were added or checked. Your verdicts are kept.
                </p>
                <AiOptions choice={choice} label="Let Claude read unread papers and propose hypotheses." />
                <ErrorNote error={run.error} />
                <Button disabled={!choice.ready} pending={run.pending} onClick={() => run.run()}>
                  Analyse
                </Button>
              </div>
            </Modal>
          </>
        );
      }}
    </Load>
  );
}
