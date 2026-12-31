"use client";
import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { FolderPlus } from "lucide-react";
import { api, items, qs, useAction, useApi } from "@/components/app/client";
import {
  Button,
  Card,
  Empty,
  ErrorNote,
  Field,
  Input,
  Load,
  Modal,
  PageHeader,
  Pager,
  Select,
  Skeleton,
  Status,
  Textarea,
} from "@/components/app/kit";
import { date } from "@/components/app/format";
import { PROJECT_STATUSES } from "@/components/app/project-fields";

function Projects() {
  const sp = useSearchParams(),
    router = useRouter();
  const [f, setF] = useState({ q: sp.get("q") ?? "", status: "", domain: "" }),
    [offset, setOffset] = useState(0),
    [live, setLive] = useState(f);
  const [open, setOpen] = useState(sp.get("new") === "1"),
    [form, setForm] = useState({ title: "", domain: "", abstract: "" });
  useEffect(() => {
    const t = setTimeout(() => {
      setLive(f);
      setOffset(0);
    }, 250);
    return () => clearTimeout(t);
  }, [f]);
  useEffect(() => {
    const q = sp.get("q");
    // eslint-disable-next-line react-hooks/set-state-in-effect -- the header search changes the address
    if (q !== null) setF((x) => ({ ...x, q }));
    if (sp.get("new") === "1") setOpen(true);
  }, [sp]);
  const q = useApi(`/projects${qs({ ...live, limit: 20, offset })}`);
  const make = useAction(async () => {
    const p = await api.post("/projects", form);
    router.push(`/projects/${p.id}`);
  });
  const filtered = !!(live.q || live.status || live.domain);
  return (
    <>
      <PageHeader
        title="Research projects"
        description="Everything for one study in one place: questions, papers, notes, results and chapters."
        actions={
          <Button icon={FolderPlus} onClick={() => setOpen(true)}>
            New project
          </Button>
        }
      />
      <div className="mb-4 grid gap-3 sm:grid-cols-[1fr_12rem_12rem]">
        <Input
          aria-label="Search"
          placeholder="Search title and abstract"
          value={f.q}
          onChange={(e) => setF({ ...f, q: e.target.value })}
        />
        <Input
          aria-label="Research domain"
          placeholder="Domain"
          value={f.domain}
          onChange={(e) => setF({ ...f, domain: e.target.value })}
        />
        <Select
          aria-label="Status"
          placeholder="Not archived"
          options={[{ value: "all", label: "All, with archived" }, ...PROJECT_STATUSES]}
          value={f.status}
          onChange={(e) => setF({ ...f, status: e.target.value })}
        />
      </div>
      <Load
        q={q}
        rows={5}
        empty={
          <Card>
            {filtered ? (
              <Empty title="No projects match">Change the search or filters.</Empty>
            ) : (
              <Empty
                title="Create your first project"
                action={<Button onClick={() => setOpen(true)}>New project</Button>}
              >
                You can start with just a title.
              </Empty>
            )}
          </Card>
        }
      >
        {(d) => (
          <>
            <ul className="grid gap-4 md:grid-cols-2">
              {items(d).map((p) => (
                <li key={p.id}>
                  <Link
                    href={`/projects/${p.id}`}
                    className="flex h-full flex-col rounded-lg border border-border bg-card shadow-card p-5 outline-none hover:border-primary focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    <span className="flex items-start justify-between gap-3">
                      <span className="font-semibold">{p.title}</span>
                      <Status value={p.status} />
                    </span>
                    {p.abstract && (
                      <span className="mt-2 line-clamp-2 text-sm leading-relaxed text-muted-foreground">
                        {p.abstract}
                      </span>
                    )}
                    <span className="mt-auto pt-4 text-xs text-muted-foreground">
                      {p.domain ? `${p.domain} · ` : ""}Updated {date(p.updated_at)}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
            <Pager total={d.total ?? 0} limit={20} offset={offset} onChange={setOffset} />
          </>
        )}
      </Load>
      <Modal open={open} onClose={() => setOpen(false)} title="New project">
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            make.run();
          }}
        >
          <Field label="Title">
            <Input
              required
              autoFocus
              maxLength={500}
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
            />
          </Field>
          <Field label="Research domain">
            <Input maxLength={200} value={form.domain} onChange={(e) => setForm({ ...form, domain: e.target.value })} />
          </Field>
          <Field label="Abstract" hint="Optional. You can add it later.">
            <Textarea value={form.abstract} onChange={(e) => setForm({ ...form, abstract: e.target.value })} />
          </Field>
          <ErrorNote error={make.error} />
          <div className="flex justify-end">
            <Button type="submit" pending={make.pending}>
              Create project
            </Button>
          </div>
        </form>
      </Modal>
    </>
  );
}
export default function Page() {
  return (
    <Suspense fallback={<Skeleton />}>
      <Projects />
    </Suspense>
  );
}
