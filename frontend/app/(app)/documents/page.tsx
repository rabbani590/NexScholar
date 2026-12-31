"use client";
import { useState } from "react";
import { Download, GitCompare, Table2 } from "lucide-react";
import { type AnswerOf, api, useAction } from "@/components/app/client";
import { DocumentList } from "@/components/app/documents";
import { Button, Empty, ErrorNote, Modal, Notice, PageHeader } from "@/components/app/kit";
import { Result } from "@/components/app/result";

export default function Documents() {
  const [sel, setSel] = useState<string[]>([]),
    [out, setOut] = useState<{
      kind: "papers" | "text" | "matrix";
      data: Partial<AnswerOf<"/literature/matrix", "post"> & AnswerOf<"/documents/compare", "post">>;
    } | null>(null);
  const run = useAction(async (kind: "papers" | "text" | "matrix") =>
    setOut({
      kind,
      data: await (kind === "matrix"
        ? api.post("/literature/matrix", { document_ids: sel, format: "json" })
        : api.post("/documents/compare", { document_ids: sel, mode: kind })),
    }),
  );
  const save = useAction(async (format: string) =>
    api.postDownload("/literature/matrix", `literature-matrix.${format}`, { document_ids: sel, format }),
  );
  const d = out?.data;
  return (
    <>
      <PageHeader
        title="Documents"
        description="Upload papers and datasets, read what was extracted, and compare them side by side."
        actions={
          <>
            <Button
              variant="outline"
              icon={GitCompare}
              disabled={sel.length < 2}
              pending={run.pending}
              onClick={() => run.run("papers")}
            >
              Compare papers
            </Button>
            <Button variant="outline" disabled={sel.length !== 2} pending={run.pending} onClick={() => run.run("text")}>
              Compare text
            </Button>
            <Button
              variant="outline"
              icon={Table2}
              disabled={!sel.length}
              pending={run.pending}
              onClick={() => run.run("matrix")}
            >
              Literature matrix
            </Button>
          </>
        }
      />
      <p className="mb-4 text-sm text-muted-foreground">
        {sel.length
          ? `${sel.length} selected.`
          : "Select two documents to compare their text, or several papers to compare their methods and findings."}
      </p>
      <div className="mb-4 empty:hidden">
        <ErrorNote error={run.error} />
      </div>
      <DocumentList selected={sel} onSelect={setSel} />
      <Modal
        wide
        open={!!out}
        onClose={() => setOut(null)}
        title={
          out?.kind === "matrix" ? "Literature matrix" : out?.kind === "text" ? "Text comparison" : "Paper comparison"
        }
      >
        {d && (
          <div className="space-y-5">
            {out!.kind !== "text" && (
              <Notice tone="warn" title="Draft, not checked">
                These entries were found by pattern in the files. Check each one in the paper before you use it.
              </Notice>
            )}
            {d.note && <p className="text-sm text-muted-foreground">{d.note}</p>}
            {out!.kind === "matrix" ? (
              <>
                <div className="flex flex-wrap gap-2">
                  {[
                    ["xlsx", "Excel"],
                    ["docx", "Word"],
                    ["csv", "CSV"],
                  ].map(([f, l]) => (
                    <Button
                      key={f}
                      size="sm"
                      variant="outline"
                      icon={Download}
                      pending={save.pending}
                      onClick={() => save.run(f)}
                    >
                      {l}
                    </Button>
                  ))}
                </div>
                <ErrorNote error={save.error} />
                <Result
                  data={(d.items ?? []).map((x) =>
                    Object.fromEntries(Object.entries(x).filter(([k]) => k !== "document_id")),
                  )}
                />
                {!!d.failures?.length && (
                  <Notice tone="warn" title="Some documents could not be read">
                    <Result data={d.failures} />
                  </Notice>
                )}
              </>
            ) : out!.kind === "text" ? (
              <>
                <p className="text-sm">
                  Similarity of the two texts: <strong>{Math.round((d.similarity ?? 0) * 100)}%</strong>.{" "}
                  {d.changes_total} changes.
                </p>
                {d.changes?.length ? <Result data={d.changes} /> : <Empty title="No differences found" />}
              </>
            ) : (
              <>
                <Result data={d.matrix} />
                {!!d.shared_designs?.length && (
                  <p className="text-sm">Designs found in all: {d.shared_designs.join(", ")}.</p>
                )}
              </>
            )}
          </div>
        )}
      </Modal>
    </>
  );
}
