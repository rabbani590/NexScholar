"use client";
import Link from "next/link";
import { CalendarRange } from "lucide-react";
import { items, useApi } from "@/components/app/client";
import { Badge, Card, Empty, LinkButton, Load, PageHeader } from "@/components/app/kit";
import { DueList } from "@/components/app/together";
import { useProjects } from "@/components/app/session";

export default function Planner() {
  const q = useProjects(),
    up = useApi("/planner/upcoming?days=30"),
    shared = useApi("/team/projects?limit=100"),
    students = useApi("/supervisor/projects?limit=100");
  const own = new Set(q.list.map((p) => p.id)),
    others = [...items(shared.data), ...items(students.data).map((p) => ({ ...p, owner: p.student_name }))].filter(
      (p) => !own.has(p.id),
    );
  const row = (p: { id: string; title: string; domain?: string; owner?: string }) => (
    <li key={p.id}>
      <Link
        href={`/planner/${p.id}`}
        className="block rounded-lg border border-border bg-card p-5 shadow-card hover:border-primary"
      >
        <span className="font-semibold">{p.title}</span>
        <span className="mt-1 block text-sm text-muted-foreground">{p.owner ? `With ${p.owner}` : p.domain}</span>
      </Link>
    </li>
  );
  return (
    <>
      <PageHeader
        title="PhD Journey Planner"
        description="Your doctorate from the first idea to submission: stages, tasks, meetings and reminders. You set every date. Your university's own deadlines are for you to add."
      />
      <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
        <div className="space-y-6">
          <Load
            q={q}
            empty={
              <Card>
                <Empty
                  icon={CalendarRange}
                  title="Create a project first"
                  action={<LinkButton href="/projects?new=1">New project</LinkButton>}
                >
                  A plan belongs to a research project.
                </Empty>
              </Card>
            }
          >
            {() => (
              <ul className="grid gap-4 md:grid-cols-2">{q.list.filter((p) => p.status !== "archived").map(row)}</ul>
            )}
          </Load>
          {others.length > 0 && (
            <section>
              <h2 className="mb-3 font-heading text-lg font-bold">Projects of others</h2>
              <ul className="grid gap-4 md:grid-cols-2">{others.map(row)}</ul>
            </section>
          )}
        </div>
        <Card
          title="Next 30 days"
          className="self-start"
          actions={up.data?.total ? <Badge>{up.data.total}</Badge> : undefined}
        >
          <Load q={up} empty={<p className="text-sm text-muted-foreground">Nothing is due.</p>}>
            {(d) => <DueList rows={items(d)} />}
          </Load>
        </Card>
      </div>
    </>
  );
}
