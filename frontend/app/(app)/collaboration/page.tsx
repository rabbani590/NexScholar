"use client";
import Link from "next/link";
import { Handshake } from "lucide-react";
import { api, items, useAction, useApi } from "@/components/app/client";
import { Badge, Button, Card, Empty, ErrorNote, Load, PageHeader } from "@/components/app/kit";
import { useProjects } from "@/components/app/session";
import { ACCESS } from "@/components/app/together";

export default function Collaboration() {
  const q = useApi("/team/projects?limit=100"),
    inv = useApi("/team/invitations"),
    mine = useProjects();
  const act = useAction(async (id: string, a: "accept" | "decline") => {
    await api.post(`/team/invitations/${id}/${a}`);
    inv.reload();
    q.reload();
  });
  const shared = new Set(items(q.data).map((p) => p.id)),
    alone = mine.list.filter((p) => !shared.has(p.id) && p.status !== "archived");
  return (
    <>
      <PageHeader
        title="Research Collaboration"
        description="Work on a project with other researchers. You choose who may edit and who may only read. Private notes, conversations with the assistant and supervision stay out of the team's sight."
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
                    From {i.from}, as {i.role === "editor" ? "an editor" : "a viewer"}
                  </span>
                </span>
                <Button size="sm" disabled={act.pending} onClick={() => act.run(i.id, "accept")}>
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
      <div className="space-y-8">
        <Load
          q={q}
          empty={
            <Card>
              <Empty icon={Handshake} title="No shared projects yet">
                Open one of your projects below and invite someone, or accept an invitation.
              </Empty>
            </Card>
          }
        >
          {(d) => (
            <ul className="grid gap-4 md:grid-cols-2">
              {items(d).map((p) => (
                <li key={p.id}>
                  <Link
                    href={`/collaboration/${p.id}`}
                    className="block h-full rounded-lg border border-border bg-card p-5 shadow-card hover:border-primary"
                  >
                    <span className="flex items-start justify-between gap-3">
                      <span className="font-semibold">{p.title}</span>
                      <Badge>{ACCESS[p.access]}</Badge>
                    </span>
                    <span className="mt-1 block text-sm text-muted-foreground">
                      {p.mine ? "Your project" : `Project of ${p.owner}`}, {p.members} people
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Load>
        {alone.length > 0 && (
          <Card title="Your other projects" description="Nobody else works on these.">
            <ul className="-my-3 divide-y divide-border">
              {alone.map((p) => (
                <li key={p.id}>
                  <Link
                    href={`/collaboration/${p.id}`}
                    className="flex justify-between gap-4 py-3 text-sm hover:text-link"
                  >
                    <span className="font-medium">{p.title}</span>
                    <span className="text-muted-foreground">Invite someone</span>
                  </Link>
                </li>
              ))}
            </ul>
          </Card>
        )}
      </div>
    </>
  );
}
