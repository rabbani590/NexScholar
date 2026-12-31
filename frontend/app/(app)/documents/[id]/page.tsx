"use client";
import { use, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Download, FlaskConical, Sparkles, Trash2 } from "lucide-react";
import { type AnswerOf, api, items, qs, type Shape, useAction, useApi } from "@/components/app/client";
import {
  Badge,
  Button,
  Card,
  Check,
  Confirm,
  Empty,
  ErrorNote,
  LinkButton,
  Load,
  Notice,
  PageHeader,
  Pager,
  Select,
  Status,
  Tabs,
} from "@/components/app/kit";
import { Result } from "@/components/app/result";
import { bytes, date, dateTime, label, num } from "@/components/app/format";

const DATA = [".csv", ".xlsx"];

function Content({ id, part }: { id: string; part: "pages" | "tables" }) {
  const [offset, setOffset] = useState(0);
  const size = part === "pages" ? 5 : 10;
  const q = useApi(`/documents/${id}/content${qs({ part, limit: size, offset })}`);
  return (
    <Load q={q} empty={<Empty title={part === "pages" ? "No text was found" : "No tables were found"} />}>
      {(d) => (
        <>
          <div className="space-y-6">
            {items(d).map((x, i) =>
              part === "pages" ? (
                <section key={i}>
                  {x.page && (
                    <h3 className="mb-2 text-xs font-semibold text-muted-foreground">
                      Page {x.page}
                      {x.method === "ocr" ? ", read by OCR" : ""}
                    </h3>
                  )}
                  <p className="text-sm leading-relaxed whitespace-pre-wrap">{x.text}</p>
                </section>
              ) : (
                <Result key={i} data={x} />
              ),
            )}
          </div>
          <Pager total={d.total} limit={size} offset={offset} onChange={setOffset} />
        </>
      )}
    </Load>
  );
}

type Kind = "paper" | "dataset" | "summary";
function Analysis({ d, dataset }: { d: Shape<"DocumentOut">; dataset: boolean }) {
  const q = useApi(`/documents/${d.id}/analyses?limit=20`);
  const [kind, setKind] = useState<Kind>(dataset ? "dataset" : "paper"),
    [ok, setOk] = useState(false),
    [res, setRes] = useState<AnswerOf<`/documents/${string}/analyse`, "post"> | null>(null);
  const run = useAction(async () => {
    setRes(await api.post(`/documents/${d.id}/analyse`, { kind, ai_consent: kind === "summary" && ok }));
    q.reload();
  });
  const list = items(q.data),
    a = res ?? list[0];
  return (
    <div className="grid items-start gap-6 lg:grid-cols-[1fr_20rem]">
      <Card
        title={
          a
            ? ((
                { paper: "Paper reading", dataset: "Dataset profile", summary: "AI summary" } as Record<string, string>
              )[a.kind] ?? label(a.kind))
            : "Analysis"
        }
        description={a ? dateTime(a.created_at) : undefined}
      >
        {a ? (
          <div className="space-y-4">
            {typeof a.result.note === "string" && (
              <Notice tone="warn" title={a.origin === "ai" ? "Written by AI" : "Draft, not checked"}>
                {a.result.note}
              </Notice>
            )}
            <Result data={a.result} skip={["note", "sha256", "file", "status", "model"]} />
          </div>
        ) : (
          <Empty icon={FlaskConical} title="Not analysed yet">
            Run an analysis to get a structured reading of this document.
          </Empty>
        )}
      </Card>
      <div className="space-y-6">
        <Card title="Analyse">
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              run.run();
            }}
          >
            <Select
              aria-label="Type of analysis"
              value={kind}
              onChange={(e) => setKind(e.target.value as Kind)}
              options={
                dataset
                  ? [{ value: "dataset", label: "Dataset profile" }]
                  : [
                      { value: "paper", label: "Design, sample and findings" },
                      { value: "summary", label: "Summary by AI" },
                    ]
              }
            />
            {kind === "summary" ? (
              <Check
                checked={ok}
                onChange={(e) => setOk(e.target.checked)}
                label="Send this document's text to Anthropic's Claude to write the summary."
              />
            ) : (
              <p className="text-sm text-muted-foreground">Runs on this server. Nothing is sent elsewhere.</p>
            )}
            <ErrorNote error={run.error} />
            <Button
              type="submit"
              className="w-full"
              disabled={d.status !== "ready" || (kind === "summary" && !ok)}
              pending={run.pending}
            >
              Run analysis
            </Button>
          </form>
        </Card>
        {list.length > 1 && (
          <Card title="Earlier readings">
            <ul className="space-y-1">
              {list.map((x) => (
                <li key={x.id}>
                  <button
                    type="button"
                    className="text-sm text-link underline underline-offset-2 hover:decoration-2"
                    onClick={() => setRes(x)}
                  >
                    {label(x.kind)}, {dateTime(x.created_at)}
                  </button>
                </li>
              ))}
            </ul>
          </Card>
        )}
      </div>
    </div>
  );
}

export default function Document({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const router = useRouter();
  const q = useApi(`/documents/${id}`);
  const [tab, setTab] = useState("analysis");
  const again = useAction(async () => {
      await api.post(`/documents/${id}/reprocess`, { ocr: "always" });
      q.reload();
    }),
    dl = useAction(async (name: string) => api.download(`/documents/${id}/download`, name));
  const status = q.data?.status;
  const { reload } = q;
  useEffect(() => {
    if (status !== "processing") return;
    const t = setInterval(reload, 3000);
    return () => clearInterval(t);
  }, [status, reload]);
  return (
    <Load page={{ href: "/documents", label: "Documents" }} q={q}>
      {(d) => {
        const dataset = DATA.includes(d.ext);
        return (
          <>
            <PageHeader
              back={{ href: "/documents", label: "Documents" }}
              title={d.filename}
              description={
                <span className="flex flex-wrap items-center gap-2">
                  <Status value={d.status} />
                  {[
                    bytes(d.size_bytes),
                    d.page_count && `${num(d.page_count)} pages`,
                    d.table_count && `${num(d.table_count)} tables`,
                    `added ${date(d.created_at)}`,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                  {d.used_ocr && <Badge>Read by OCR</Badge>}
                </span>
              }
              actions={
                <>
                  {dataset ? (
                    <LinkButton href="/statistics" variant="outline">
                      Open statistics
                    </LinkButton>
                  ) : (
                    <LinkButton
                      href={`/assistant?prompt=${encodeURIComponent(`Discuss the document "${d.filename}".`)}`}
                      variant="outline"
                      icon={Sparkles}
                    >
                      Ask about it
                    </LinkButton>
                  )}
                  <Button variant="outline" icon={Download} pending={dl.pending} onClick={() => dl.run(d.filename)}>
                    Download
                  </Button>
                  <Confirm
                    size="md"
                    icon={Trash2}
                    label="Delete"
                    title="Delete this document?"
                    body="The file and everything extracted from it are removed for good."
                    onConfirm={async () => {
                      await api.del(`/documents/${id}`);
                      router.push("/documents");
                    }}
                  />
                </>
              }
            />
            <div className="mb-6 space-y-3 empty:hidden">
              <ErrorNote error={dl.error ?? again.error} />
              {d.status === "processing" && <Notice>This file is being read. The page updates by itself.</Notice>}
              {d.error && (
                <Notice tone="bad" title="This file could not be read">
                  {d.error.message}
                </Notice>
              )}
              {!!d.warnings.length && (
                <Notice
                  tone="warn"
                  title="Check the extracted text"
                  action={
                    d.ext === ".pdf" && !d.used_ocr ? (
                      <Button size="sm" variant="outline" pending={again.pending} onClick={() => again.run()}>
                        Read again with OCR
                      </Button>
                    ) : undefined
                  }
                >
                  <Result data={d.warnings} />
                </Notice>
              )}
              {!!d.injection_flags.length && (
                <Notice tone="warn" title="Hidden instructions found">
                  This file contains text that looks like instructions to an AI. It is treated as content and not
                  followed.
                </Notice>
              )}
            </div>
            <Tabs
              tabs={[
                { id: "analysis", label: "Analysis" },
                ...(dataset ? [] : [{ id: "pages", label: "Extracted text" }]),
                { id: "tables", label: "Tables" },
              ]}
              value={tab}
              onChange={setTab}
            />
            {tab === "analysis" ? (
              <Analysis key={d.status} d={d} dataset={dataset} />
            ) : (
              d.status === "ready" && (
                <Card>
                  <Content key={tab} id={id} part={tab as "pages" | "tables"} />
                </Card>
              )
            )}
          </>
        );
      }}
    </Load>
  );
}
