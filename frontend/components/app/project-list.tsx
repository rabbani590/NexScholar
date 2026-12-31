"use client";
import Link from "next/link";
import type { LucideIcon } from "lucide-react";
import { items, useApi } from "./client";
import { Card, Empty, LinkButton, Load, PageHeader, Status } from "./kit";
import { useProjects } from "./session";

/** The first page of an area that works on one project at a time. `shared` adds projects that you reach as a team member. */
export function ChooseProject({
  title,
  description,
  icon,
  base,
  hint,
  shared,
}: {
  title: string;
  description: string;
  icon: LucideIcon;
  base: string;
  hint: string;
  shared?: boolean;
}) {
  const q = useProjects(),
    team = useApi(shared ? "/team/projects?limit=100" : null),
    others = items(team.data).filter((p) => !p.mine);
  const row = (p: { id: string; title: string; status?: string }, sub: string) => (
    <li key={p.id}>
      <Link
        href={`${base}/${p.id}`}
        className="flex h-full items-start justify-between gap-3 rounded-lg border border-border bg-card p-5 shadow-card hover:border-primary"
      >
        <span>
          <span className="font-semibold">{p.title}</span>
          <span className="mt-1 block text-sm text-muted-foreground">{sub}</span>
        </span>
        <Status value={p.status} />
      </Link>
    </li>
  );
  return (
    <>
      <PageHeader title={title} description={description} />
      <Load
        q={q}
        empty={
          others.length ? undefined : (
            <Card>
              <Empty
                icon={icon}
                title="Create a project first"
                action={<LinkButton href="/projects?new=1">New project</LinkButton>}
              >
                {hint}
              </Empty>
            </Card>
          )
        }
      >
        {(d) => (
          <ul className="grid gap-4 md:grid-cols-2">
            {items(d)
              .filter((p) => p.status !== "archived")
              .map((p) => row(p, p.domain))}
            {others.map((p) => row(p, `Project of ${p.owner}`))}
          </ul>
        )}
      </Load>
    </>
  );
}
