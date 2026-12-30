/* eslint-disable @typescript-eslint/no-explicit-any */
"use client";
import { useState } from "react";
import { GitCompare, Table2 } from "lucide-react";
import { api, useAction } from "@/components/app/client";
import { DocumentList } from "@/components/app/documents";
import { Button, ErrorNote, Modal, PageHeader } from "@/components/app/kit";
import { Result } from "@/components/app/result";

export default function Documents() {
  const [sel, setSel] = useState<string[]>([]), [out, setOut] = useState<{ title: string; data: any } | null>(null);
  const compare = useAction(async () => setOut({ title: "Document comparison", data: await api.post("/documents/compare", { document_ids: sel }) }));
  const matrix = useAction(async () => setOut({ title: "Literature matrix", data: await api.post("/literature/matrix", { document_ids: sel }) }));
  return <>
    <PageHeader title="Documents" description="Upload papers and datasets, read what was extracted, and compare them side by side." actions={<><Button variant="outline" icon={GitCompare} disabled={sel.length < 2} pending={compare.pending} onClick={() => compare.run()}>Compare</Button><Button variant="outline" icon={Table2} disabled={!sel.length} pending={matrix.pending} onClick={() => matrix.run()}>Literature matrix</Button></>} />
    <p className="mb-4 text-sm text-muted-foreground">{sel.length ? `${sel.length} selected.` : "Select two or more documents to compare them."}</p>
    <div className="mb-4 space-y-2"><ErrorNote error={compare.error} /><ErrorNote error={matrix.error} /></div>
    <DocumentList selected={sel} onSelect={setSel} />
    <Modal wide open={!!out} onClose={() => setOut(null)} title={out?.title ?? ""}><Result data={out?.data} /></Modal>
  </>;
}
