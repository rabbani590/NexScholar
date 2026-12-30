/* eslint-disable @typescript-eslint/no-explicit-any */
"use client";
import { use, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { FlaskConical, Sparkles, Trash2 } from "lucide-react";
import { api, useAction, useApi } from "@/components/app/client";
import { Button, Card, Check, Confirm, Empty, ErrorNote, LinkButton, Load, Notice, PageHeader, Select, Status } from "@/components/app/kit";
import { Result } from "@/components/app/result";
import { bytes, date } from "@/components/app/format";

export default function Document({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params); const router = useRouter(); const q = useApi(`/documents/${id}`);
  const [kind, setKind] = useState("summary"), [ok, setOk] = useState(false), [res, setRes] = useState<any>(null);
  const run = useAction(async () => { setRes(await api.post(`/documents/${id}/analyse`, { kind, consent: ok })); q.reload(); });
  const status = q.data?.status; const { reload } = q;
  useEffect(() => { if (!/^(pending|queued|processing|extracting|uploaded)$/.test(status ?? "")) return; const t = setInterval(reload, 3000); return () => clearInterval(t); }, [status, reload]);
  return <Load q={q}>{(d) => { const text = d.text ?? d.extracted_text ?? d.preview; const analysis = res ?? d.analysis ?? d.analyses; return <>
    <PageHeader back={{ href: "/documents", label: "Documents" }} title={d.filename ?? d.title} description={<span className="flex flex-wrap items-center gap-2"><Status value={d.status} />{bytes(d.size_bytes ?? d.size)} · added {date(d.created_at)}</span>} actions={<><LinkButton href={`/assistant?prompt=${encodeURIComponent(`Discuss the document "${d.filename ?? d.title}".`)}`} variant="outline" icon={Sparkles}>Ask about it</LinkButton><Confirm size="md" icon={Trash2} label="Delete" title="Delete this document?" body="The file and everything extracted from it are removed for good." onConfirm={async () => { await api.del(`/documents/${id}`); router.push("/documents"); }} /></>} />
    {(d.error ?? d.error_message) && <div className="mb-6"><Notice tone="bad" title="This file could not be read">{d.error ?? d.error_message}</Notice></div>}
    <div className="grid gap-6 lg:grid-cols-3">
      <div className="space-y-6 lg:col-span-2">
        <Card title="Analysis">{analysis && (!Array.isArray(analysis) || analysis.length) ? <Result data={analysis} skip={["id", "document_id"]} /> : <Empty icon={FlaskConical} title="Not analysed yet">Run an analysis to get a structured reading of this document.</Empty>}</Card>
        {text && <Card title="Extracted text"><pre className="max-h-[36rem] overflow-auto font-sans text-sm leading-relaxed whitespace-pre-wrap">{text}</pre></Card>}
        {d.tables?.length > 0 && <Card title="Extracted tables"><Result data={d.tables} /></Card>}
      </div>
      <div className="space-y-6">
        <Card title="Analyse"><div className="space-y-4"><Select aria-label="Type of analysis" value={kind} onChange={(e) => setKind(e.target.value)} options={[{ value: "summary", label: "Summary" }, { value: "paper", label: "Research paper analysis" }]} /><Check checked={ok} onChange={(e) => setOk(e.target.checked)} label="Send this document's text to Anthropic's Claude for this analysis." /><ErrorNote error={run.error} /><Button className="w-full" disabled={!ok} pending={run.pending} onClick={() => run.run()}>Run analysis</Button></div></Card>
        {d.metadata && Object.keys(d.metadata).length > 0 && <Card title="Details"><Result data={d.metadata} /></Card>}
      </div>
    </div></>; }}</Load>;
}
