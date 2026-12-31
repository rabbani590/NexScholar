"use client";
import Link from "next/link";
import { GraduationCap } from "lucide-react";
import { api, items, useAction, useApi } from "@/components/app/client";
import { Badge, Button, Card, Empty, ErrorNote, Load, Meter, PageHeader, Status } from "@/components/app/kit";
import { useMe, useProjects } from "@/components/app/session";
import { ACCESS } from "@/components/app/together";
import { date } from "@/components/app/format";

export default function Supervisor() {
  const { me } = useMe(),
    mine = useProjects();
  const q = useApi("/supervisor/projects?limit=100"),
    inv = useApi("/supervisor/invitations");
  const act = useAction(async (id: string, a: "accept" | "decline") => {
    await api.post(`/supervisor/invitations/${id}/${a}`);
    inv.reload();
    q.reload();
  });
  return (
    <>
      <PageHeader
        title="Supervisor Collaboration"
        description="Students decide who sees their work and can withdraw access at any time. Every look and every decision is in the project's history."
      />
      {items(inv.data).length > 0 && (
        <Card title="Invitations" className="mb-6">
          <ErrorNote error={act.error} />
          <ul className="divide-y divide-border">
            {items(inv.data).map((i) => (
              <li key={i.id} className="flex flex-wrap items-center gap-3 py-3">
                <span className="min-w-0 flex-1">
                  <span className="block font-medium">{i.project_title}</span>
                  <span className="text-sm text-muted-foreground">
                    {i.student_name}, as {ACCESS[i.role].toLowerCase()}
                  </span>
                </span>
                <Button size="sm" pending={act.pending} onClick={() => act.run(i.id, "accept")}>
                  Accept
                </Button>
                <Button size="sm" variant="outline" disabled={act.pending} onClick={() => act.run(i.id, "decline")}>
                  Decline
                </Button>
              </li>
            ))}
          </ul>
        </Card>
      )}
      {mine.list.length > 0 && (
        <Card
          title="Your own projects"
          description="Invite supervisors, submit chapters and send progress reports."
          className="mb-6"
        >
          <ul className="-my-3 divide-y divide-border">
            {mine.list
              .filter((p) => p.status !== "archived")
              .map((p) => (
                <li key={p.id}>
                  <Link
                    href={`/projects/${p.id}?tab=supervision`}
                    className="flex justify-between gap-4 py-3 text-sm hover:text-link"
                  >
                    <span className="font-medium">{p.title}</span>
                    <Status value={p.status} />
                  </Link>
                </li>
              ))}
          </ul>
        </Card>
      )}
      {(me.role === "supervisor" || !!q.data?.total || !mine.list.length) && (
        <h2 className="mb-3 font-heading text-lg font-bold">Projects you supervise</h2>
      )}
      <Load
        q={q}
        empty={
          me.role !== "supervisor" && mine.list.length ? null : (
            <Card>
              <Empty icon={GraduationCap} title="No shared projects">
                When a student gives you access from their project&apos;s Supervision tab, the project appears here.
              </Empty>
            </Card>
          )
        }
      >
        {(d) => (
          <ul className="grid gap-4 md:grid-cols-2">
            {items(d).map((p) => {
              const {
                milestones_total: total,
                milestones_done: done,
                milestones_overdue: late,
                chapters_in_review: waiting,
                chapters_approved: ok,
                chapters_total: ch,
              } = p.progress;
              return (
                <li key={p.id}>
                  <Link
                    href={`/supervisor/${p.id}`}
                    className="block h-full rounded-lg border border-border bg-card shadow-card p-5 hover:border-primary"
                  >
                    <span className="flex items-start justify-between gap-3">
                      <span className="font-semibold">{p.title}</span>
                      <Status value={p.status} />
                    </span>
                    <span className="mt-1 block text-sm text-muted-foreground">
                      {p.student_name}
                      {p.domain ? ` · ${p.domain}` : ""}
                    </span>
                    {total > 0 && (
                      <span className="mt-4 block">
                        <Meter value={done} max={total} label="Milestones done" />
                        <span className="mt-1.5 block text-xs text-muted-foreground">
                          {done} of {total} milestones done
                        </span>
                      </span>
                    )}
                    <span className="mt-3 flex items-center gap-2 text-xs text-muted-foreground">
                      {waiting > 0 && <Badge tone="warn">{waiting} to review</Badge>}
                      {late > 0 && <Badge tone="bad">{late} overdue</Badge>}
                      {ok} of {ch} chapters approved. Updated {date(p.updated_at)}
                    </span>
                  </Link>
                </li>
              );
            })}
          </ul>
        )}
      </Load>
    </>
  );
}
