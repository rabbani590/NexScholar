"use client";
import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Files, Plus } from "lucide-react";
import { api, items, useAction, useApi } from "@/components/app/client";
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
  Textarea,
} from "@/components/app/kit";
import { Allowance } from "@/components/app/research";
import { useProjects } from "@/components/app/session";
import { date, num } from "@/components/app/format";

export default function Analysis() {
  const [offset, setOffset] = useState(0),
    [open, setOpen] = useState(false),
    [f, setF] = useState({ name: "", question: "", project_id: "" });
  const q = useApi(`/collections?limit=25&offset=${offset}`),
    projects = useProjects(),
    router = useRouter();
  const create = useAction(async () => {
    const c = await api.post("/collections", { ...f, project_id: f.project_id || null });
    router.push(`/analysis/${c.id}`);
  });
  return (
    <>
      <PageHeader
        title="Multi-Paper Analysis"
        description="Put papers in a collection, read them together, compare them in a matrix, and ask questions that are answered with page references."
        actions={
          <Button icon={Plus} onClick={() => setOpen(true)}>
            New collection
          </Button>
        }
      />
      <Card flush title="Collections" actions={<Allowance feature="multi_paper" />}>
        <Load
          q={q}
          empty={
            <Empty
              icon={Files}
              title="No collections yet"
              action={<Button onClick={() => setOpen(true)}>New collection</Button>}
            >
              A collection also feeds the Knowledge Graph and Gap Discovery.
            </Empty>
          }
        >
          {(d) => (
            <>
              <ul className="divide-y divide-border border-t border-border">
                {items(d).map((c) => (
                  <li key={c.id}>
                    <Link href={`/analysis/${c.id}`} className="flex items-center gap-4 px-5 py-4 hover:bg-muted/40">
                      <span className="min-w-0 flex-1">
                        <span className="block truncate font-medium">{c.name}</span>
                        {c.question && <span className="line-clamp-1 text-sm text-muted-foreground">{c.question}</span>}
                      </span>
                      <span className="text-sm whitespace-nowrap text-muted-foreground">
                        {num(c.papers)} papers · {date(c.updated_at)}
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
              <Pager total={d.total} limit={25} offset={offset} onChange={setOffset} />
            </>
          )}
        </Load>
      </Card>
      <Modal open={open} onClose={() => setOpen(false)} title="New collection">
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            create.run();
          }}
        >
          <Field label="Name">
            <Input required maxLength={200} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
          </Field>
          <Field label="Research question" hint="Optional. It helps to judge which papers matter.">
            <Textarea maxLength={2000} value={f.question} onChange={(e) => setF({ ...f, question: e.target.value })} />
          </Field>
          <Field label="Project" hint="Your supervisors can read collections of a project.">
            <Select
              placeholder="No project"
              options={projects.options}
              value={f.project_id}
              onChange={(e) => setF({ ...f, project_id: e.target.value })}
            />
          </Field>
          <ErrorNote error={create.error} />
          <Button type="submit" pending={create.pending}>
            Create
          </Button>
        </form>
      </Modal>
    </>
  );
}
