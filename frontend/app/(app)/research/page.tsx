/* eslint-disable @typescript-eslint/no-explicit-any */
"use client";
import Link from "next/link";
import { items, useApi } from "@/components/app/client";
import { Badge, Card, Empty, Load, PageHeader, Status } from "@/components/app/kit";
import { AREAS } from "@/components/app/areas";
import { useWhileRunning, isRunning } from "@/components/app/research";
import { dateTime, money, num } from "@/components/app/format";

const WORK: Record<string, { name: string; href?: (j: any) => string }> = {
  "corpus.read": { name: "Read papers", href: (j) => `/analysis/${j.subject_id}` },
  "graph.build": { name: "Build a knowledge graph", href: (j) => `/graph/${j.subject_id}` },
  "agents.run": { name: "AI Research Team", href: (j) => `/team/${j.subject_id}` },
  "copilot.review": { name: "Check a thesis", href: (j) => `/thesis/${j.project_id}/review` },
  "viva.prepare": { name: "Prepare viva questions", href: (j) => `/viva/${j.subject_id}` },
  "journals.find": { name: "Find journals", href: (j) => `/journals/${j.subject_id}` },
  "gaps.analyse": { name: "Look for research gaps", href: (j) => `/gaps/${j.subject_id}` },
};

export default function Research() {
  const f = useApi("/features"),
    jobs = useApi("/jobs?limit=10"),
    list = items(f.data),
    work = items(jobs.data);
  useWhileRunning(work.find(isRunning), jobs.reload);
  return (
    <>
      <PageHeader
        title="Research Intelligence"
        description="Everything for your research in one place, with what is left of this month's limits and the work that runs in the background."
      />
      <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {AREAS.map(({ href, label, icon: Icon, feature, about }) => {
          const x = list.find((i) => i.id === feature);
          return (
            <li key={href}>
              <Link
                href={href}
                className="flex h-full flex-col rounded-lg border border-border bg-card p-5 shadow-card outline-none hover:border-primary focus-visible:ring-2 focus-visible:ring-ring"
              >
                <span className="flex items-center gap-2.5 font-heading font-bold">
                  <Icon className="size-5 text-link" aria-hidden />
                  {label}
                </span>
                <span className="mt-1.5 flex-1 text-sm text-muted-foreground">{about}</span>
                {x && !x.enabled ? (
                  <span className="mt-3">
                    <Badge tone="warn">Switched off by an administrator</Badge>
                  </span>
                ) : (
                  x?.monthly_limit != null && (
                    <span className="mt-3 text-xs text-muted-foreground">
                      {num(x.used)} of {num(x.monthly_limit)} {x.unit} this month
                    </span>
                  )
                )}
              </Link>
            </li>
          );
        })}
      </ul>
      <Card flush title="Background work" className="mt-6">
        <Load q={jobs} empty={<Empty title="Nothing has run yet" />}>
          {() => (
            <ul className="divide-y divide-border border-t border-border">
              {work.map((j) => {
                const w = WORK[j.kind],
                  text = w?.name ?? j.kind;
                return (
                  <li key={j.id} className="flex flex-wrap items-center gap-3 px-5 py-3 text-sm">
                    <span className="min-w-0 flex-1">
                      {w?.href && j.subject_id ? (
                        <Link className="font-medium hover:text-link hover:underline" href={w.href(j)}>
                          {text}
                        </Link>
                      ) : (
                        text
                      )}
                      <span className="block text-muted-foreground">
                        {dateTime(j.created_at)}
                        {j.cost_usd > 0 ? ` · AI cost ${money(j.cost_usd)}` : ""}
                        {j.error ? ` · ${j.error.message}` : ""}
                      </span>
                    </span>
                    <Status value={j.status} />
                  </li>
                );
              })}
            </ul>
          )}
        </Load>
      </Card>
    </>
  );
}
