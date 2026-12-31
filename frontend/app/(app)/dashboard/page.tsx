/* eslint-disable @typescript-eslint/no-explicit-any */
"use client";
import Link from "next/link";
import { BookOpenText, FileUp, FolderPlus, Sparkles } from "lucide-react";
import { items, useApi } from "@/components/app/client";
import {
  Card,
  Empty,
  ErrorNote,
  LinkButton,
  Load,
  Meter,
  Notice,
  PageHeader,
  Stat,
  Status,
} from "@/components/app/kit";
import { Invitations } from "@/components/app/invitations";
import { DueList } from "@/components/app/together";
import { useMe } from "@/components/app/session";
import { date, money, num } from "@/components/app/format";
import type { UsageSummary } from "@/components/app/shapes";

export default function Dashboard() {
  const { me, reload } = useMe();
  const projects = useApi("/projects?limit=5"),
    chats = useApi("/conversations?limit=5"),
    docs = useApi("/documents?limit=5");
  const usage = useApi<UsageSummary>("/usage/me"),
    skills = useApi("/skills");
  const due = useApi("/planner/upcoming?days=14"),
    team = useApi("/team/invitations"),
    news = useApi("/alerts?unread=true&limit=4");
  const u = usage.data;
  const total = (q: any) => (q.data ? num(q.data.total ?? items(q.data).length) : q.error ? "—" : "…");
  return (
    <>
      <PageHeader
        tab="Dashboard"
        title={`Welcome, ${me.name.split(" ")[0]}`}
        description="Pick up where you left off, or start something new."
        actions={
          <>
            <LinkButton href="/projects?new=1" variant="outline" icon={FolderPlus}>
              New project
            </LinkButton>
            <LinkButton href="/assistant" icon={Sparkles}>
              Ask the assistant
            </LinkButton>
          </>
        }
      />
      {!me.premium && (
        <div className="mb-6">
          <Notice
            tone="warn"
            title="You are not on Premium yet"
            action={
              <LinkButton href="/subscription" size="sm">
                See Premium
              </LinkButton>
            }
          >
            AI skills, analysis and exports need an active subscription or an institution seat.
          </Notice>
        </div>
      )}
      <Invitations onChange={reload} />
      {me.pending_supervisor_invitations > 0 && (
        <div className="mb-6">
          <Notice
            title="A student invited you to supervise"
            action={
              <LinkButton href="/supervisor" size="sm">
                See invitations
              </LinkButton>
            }
          />
        </div>
      )}
      {items(team.data).length > 0 && (
        <div className="mb-6">
          <Notice
            title="You are invited to work on a project"
            action={
              <LinkButton href="/collaboration" size="sm">
                See invitations
              </LinkButton>
            }
          />
        </div>
      )}
      <div className="grid grid-cols-2 gap-3 sm:gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label="Projects" value={total(projects)} />
        <Stat label="Documents" value={total(docs)} />
        <Stat label="Conversations" value={total(chats)} />
        <Stat label="Research skills" value={total(skills)} />
      </div>
      <div className="mt-6 grid items-start gap-6 lg:grid-cols-3">
        <div className="grid min-w-0 gap-6 lg:col-span-2">
          <Card
            title="Recent projects"
            actions={
              <LinkButton href="/projects" size="sm" variant="ghost">
                All projects
              </LinkButton>
            }
          >
            <Load
              q={projects}
              empty={
                <Empty
                  title="No projects yet"
                  action={
                    <LinkButton href="/projects?new=1" icon={FolderPlus}>
                      Create your first project
                    </LinkButton>
                  }
                >
                  A project keeps your questions, papers, notes, results and thesis chapters together.
                </Empty>
              }
            >
              {(d) => (
                <ul className="-my-3 divide-y divide-border">
                  {items(d).map((p) => (
                    <li key={p.id}>
                      <Link
                        href={`/projects/${p.id}`}
                        className="flex items-center justify-between gap-4 py-3.5 hover:text-primary"
                      >
                        <span className="min-w-0">
                          <span className="block truncate font-medium">{p.title}</span>
                          <span className="block truncate text-sm text-muted-foreground">
                            {p.domain || "No domain set"} · updated {date(p.updated_at)}
                          </span>
                        </span>
                        <Status value={p.status} />
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </Load>
          </Card>
          <Card title="Recent conversations">
            <Load
              q={chats}
              empty={
                <Empty
                  title="No conversations yet"
                  action={
                    <LinkButton href="/assistant" variant="outline" icon={Sparkles}>
                      Start one
                    </LinkButton>
                  }
                />
              }
            >
              {(d) => (
                <ul className="-my-3 divide-y divide-border">
                  {items(d).map((c) => (
                    <li key={c.id}>
                      <Link
                        href={`/assistant?c=${c.id}`}
                        className="flex justify-between gap-4 py-3 text-sm hover:text-primary"
                      >
                        <span className="truncate">{c.title || "Untitled conversation"}</span>
                        <span className="shrink-0 text-muted-foreground">{date(c.last_message_at)}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </Load>
          </Card>
          {items(news.data).length > 0 && (
            <Card
              title={`New alerts (${(news.data as any).unread_total})`}
              actions={
                <LinkButton href="/alerts" size="sm" variant="ghost">
                  All alerts
                </LinkButton>
              }
            >
              <ul className="space-y-3 text-sm">
                {items(news.data).map((a) => (
                  <li key={a.id}>
                    <p className="text-xs text-muted-foreground">{(news.data as any).labels[a.kind]}</p>
                    <p className="line-clamp-2 font-medium">{a.title}</p>
                  </li>
                ))}
              </ul>
            </Card>
          )}
        </div>
        <div className="grid min-w-0 gap-6">
          {items(due.data).length > 0 && (
            <Card
              title="Coming up"
              actions={
                <LinkButton href="/planner" size="sm" variant="ghost">
                  Planner
                </LinkButton>
              }
            >
              <DueList rows={items(due.data).slice(0, 6)} />
            </Card>
          )}
          <Card
            title="AI usage this month"
            actions={
              <LinkButton href="/usage" size="sm" variant="ghost">
                Details
              </LinkButton>
            }
          >
            {usage.error ? (
              <ErrorNote error={usage.error} retry={usage.reload} />
            ) : u ? (
              <>
                <p className="text-2xl font-semibold">{money(u.spent_usd)}</p>
                <p className="mb-3 text-sm text-muted-foreground">of a {money(u.budget_usd)} monthly allowance</p>
                <Meter value={u.spent_usd} max={u.budget_usd} label="Monthly AI allowance used" />
                <p className="mt-3 text-sm text-muted-foreground">{num(u.requests)} requests</p>
              </>
            ) : (
              <div className="h-24 animate-pulse rounded-lg bg-skeleton" />
            )}
          </Card>
          <Card title="Quick start">
            <div className="grid gap-2">
              <LinkButton href="/literature" variant="outline" icon={BookOpenText}>
                Search the literature
              </LinkButton>
              <LinkButton href="/documents" variant="outline" icon={FileUp}>
                Upload a paper
              </LinkButton>
            </div>
          </Card>
        </div>
      </div>
    </>
  );
}
