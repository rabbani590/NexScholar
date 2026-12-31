"use client";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { FileUp, Trash2 } from "lucide-react";
import { api, ApiError, items, qs, useApi } from "./client";
import { Button, Card, Confirm, Empty, ErrorNote, Input, Load, Notice, Pager, Select, Status } from "./kit";
import { useProjects } from "./session";
import { bytes, date } from "./format";
import { cn } from "@/lib/utils";

const ACCEPT = ["pdf", "docx", "xlsx", "csv", "pptx", "txt"];
const busy = (s?: string) => s === "processing";

export function DocumentList({
  projectId,
  selected,
  onSelect,
}: {
  projectId?: string;
  selected?: string[];
  onSelect?: (ids: string[]) => void;
}) {
  const [find, setFind] = useState(""),
    [live, setLive] = useState(""),
    [project, setProject] = useState(projectId ?? ""),
    [offset, setOffset] = useState(0);
  const projects = useProjects();
  const q = useApi(`/documents${qs({ project_id: project, q: live, limit: 25, offset })}`);
  const [errors, setErrors] = useState<string[]>([]),
    [pending, setPending] = useState(0),
    [over, setOver] = useState(false);
  const file = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const t = setTimeout(() => {
      setLive(find);
      setOffset(0);
    }, 250);
    return () => clearTimeout(t);
  }, [find]);
  const working = items(q.data).some((d) => busy(d.status));
  const { reload } = q;
  useEffect(() => {
    if (!working) return;
    const t = setInterval(reload, 4000);
    return () => clearInterval(t);
  }, [working, reload]);

  const upload = async (files: File[]) => {
    setErrors([]);
    setPending(files.length);
    for (const f of files) {
      try {
        if (!ACCEPT.includes(f.name.split(".").pop()?.toLowerCase() ?? ""))
          throw new ApiError(0, "type", "This file type is not supported.");
        const fd = new FormData();
        fd.append("file", f);
        if (project) fd.append("project_id", project);
        await api.post("/documents", fd);
      } catch (e) {
        setErrors((x) => [...x, `${f.name}: ${(e as Error).message}`]);
      }
      setPending((n) => n - 1);
    }
    reload();
  };
  return (
    <Card flush>
      <div className="px-5">
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setOver(true);
          }}
          onDragLeave={() => setOver(false)}
          onDrop={(e) => {
            e.preventDefault();
            setOver(false);
            upload(Array.from(e.dataTransfer.files));
          }}
          className={cn(
            "flex flex-col items-center gap-2 rounded-lg border border-dashed border-input px-4 py-8 text-center text-sm",
            over && "border-primary bg-primary/10",
          )}
        >
          <p>Drop files here, or choose them from your device.</p>
          <p className="text-muted-foreground">
            PDF, Word, Excel, CSV, PowerPoint or text.{" "}
            {projectId ? "The people you share this project with can open them." : "Your files stay private to you."}
          </p>
          <Button
            className="mt-1"
            variant="outline"
            icon={FileUp}
            pending={pending > 0}
            onClick={() => file.current?.click()}
          >
            {pending ? `Uploading, ${pending} left` : "Choose files"}
          </Button>
          <input
            ref={file}
            type="file"
            multiple
            hidden
            accept={ACCEPT.map((x) => "." + x).join(",")}
            onChange={(e) => {
              upload(Array.from(e.target.files ?? []));
              e.target.value = "";
            }}
          />
        </div>
        {errors.length > 0 && (
          <div className="mt-3">
            <Notice tone="bad" title="Some files were not uploaded">
              <ul>
                {errors.map((e) => (
                  <li key={e}>{e}</li>
                ))}
              </ul>
            </Notice>
          </div>
        )}
        <div className="my-4 flex flex-col gap-3 sm:flex-row">
          <Input
            aria-label="Search documents"
            placeholder="Search documents"
            value={find}
            onChange={(e) => setFind(e.target.value)}
          />
          {!projectId && (
            <Select
              aria-label="Project"
              className="sm:w-64"
              placeholder="All projects"
              options={projects.options}
              value={project}
              onChange={(e) => {
                setProject(e.target.value);
                setOffset(0);
              }}
            />
          )}
        </div>
      </div>
      <Load
        q={q}
        empty={
          <Empty title={live ? "No documents match" : "No documents yet"}>
            {!live && "Uploaded papers and datasets appear here once they are stored."}
          </Empty>
        }
      >
        {(d) => (
          <>
            <ul className="divide-y divide-border border-t border-border">
              {items(d).map((x) => (
                <li key={x.id} className="flex items-center gap-3 px-5 py-3.5">
                  {onSelect && (
                    <input
                      type="checkbox"
                      aria-label={`Select ${x.filename}`}
                      className="size-4 accent-primary"
                      checked={selected?.includes(x.id) ?? false}
                      onChange={(e) =>
                        onSelect(
                          e.target.checked ? [...(selected ?? []), x.id] : (selected ?? []).filter((i) => i !== x.id),
                        )
                      }
                    />
                  )}
                  <Link href={`/documents/${x.id}`} className="min-w-0 flex-1 hover:text-link">
                    <span className="block truncate font-medium">{x.filename}</span>
                    <span className="text-sm text-muted-foreground">
                      {[bytes(x.size_bytes), date(x.created_at)].join(" · ")}
                    </span>
                  </Link>
                  <Status value={x.status} />
                  <Confirm
                    iconOnly
                    icon={Trash2}
                    label="Delete document"
                    title="Delete this document?"
                    body={
                      <>
                        The file <strong>{x.filename}</strong> and everything extracted from it are removed for good.
                      </>
                    }
                    confirmLabel="Delete"
                    onConfirm={async () => {
                      await api.del(`/documents/${x.id}`);
                      onSelect?.((selected ?? []).filter((i) => i !== x.id));
                      reload();
                    }}
                  />
                </li>
              ))}
            </ul>
            <Pager total={d.total ?? 0} limit={25} offset={offset} onChange={setOffset} />
          </>
        )}
      </Load>
      {q.error && q.data !== undefined && <ErrorNote error={q.error} retry={reload} />}
    </Card>
  );
}
