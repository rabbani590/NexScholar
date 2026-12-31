"use client";
import { items, useApi } from "@/components/app/client";
import { Bars, Card, LinkButton, Load, Meter, Notice, PageHeader, Stat } from "@/components/app/kit";
import { useProjects } from "@/components/app/session";
import { costBars, type UsageSummary } from "@/components/app/shapes";
import { compact, date, money, num } from "@/components/app/format";

export default function Usage() {
  const q = useApi<UsageSummary>("/usage/me"),
    skills = useApi("/skills"),
    projects = useProjects(),
    features = useApi("/features");
  const skillNames = Object.fromEntries(items(skills.data).map((s) => [s.id, s.name]));
  const projectNames = Object.fromEntries(projects.list.map((p) => [p.id, p.title]));
  return (
    <>
      <PageHeader
        title="AI usage"
        description="What the assistant and AI tools have used this month, measured from each request."
        actions={
          <LinkButton href="/subscription" variant="outline">
            Your plan
          </LinkButton>
        }
      />
      <Load q={q} rows={5}>
        {(u) => (
          <div className="space-y-6">
            {u.percent_used >= 80 && (
              <Notice
                tone={u.percent_used >= 100 ? "bad" : "warn"}
                title={u.percent_used >= 100 ? "Monthly allowance used" : "Close to your monthly allowance"}
              >
                AI features {u.percent_used >= 100 ? "start again" : "pause at 100% and start again"} on{" "}
                {date(u.resets_at)}. Your projects, documents and exports keep working.
              </Notice>
            )}
            <Card title="This month">
              <p className="text-3xl font-semibold">
                {money(u.spent_usd)}
                <span className="ml-2 text-base font-normal text-muted-foreground">of {money(u.budget_usd)}</span>
              </p>
              <div className="mt-4">
                <Meter value={u.spent_usd} max={u.budget_usd} label="Allowance used" />
              </div>
              <p className="mt-3 text-sm text-muted-foreground">
                {money(u.remaining_usd)} left. Resets on {date(u.resets_at)}.
              </p>
            </Card>
            <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
              <Stat label="Requests" value={num(u.requests)} hint={u.failed ? `${num(u.failed)} failed` : undefined} />
              <Stat label="Input tokens" value={compact(u.input_tokens)} />
              <Stat label="Output tokens" value={compact(u.output_tokens)} />
              <Stat label="Cached tokens" value={compact(u.cached_tokens)} hint="Reused at a lower price" />
            </div>
            <div className="grid gap-6 lg:grid-cols-2">
              <Card title="Cost by skill">
                <Bars data={costBars(u.by_skill, skillNames)} format={money} />
              </Card>
              <Card title="Cost by project">
                <Bars data={costBars(u.by_project, projectNames, "No project")} format={money} />
              </Card>
              <Card title="Cost by model">
                <Bars data={costBars(u.by_model)} format={money} />
              </Card>
            </div>
            <Card
              title="Research features this month"
              description="Some features also have a number of uses for each month, because they need a lot of computing."
            >
              <ul className="grid gap-x-10 gap-y-5 md:grid-cols-2">
                {items(features.data)
                  .filter((f) => f.enabled && f.monthly_limit !== null)
                  .map((f) => (
                    <li key={f.id}>
                      <p className="mb-1.5 flex justify-between gap-3 text-sm">
                        <span className="font-medium">{f.label}</span>
                        <span className="tabular-nums text-muted-foreground">
                          {num(f.used)} of {num(f.monthly_limit)} {f.unit}
                        </span>
                      </p>
                      <Meter value={f.used} max={f.monthly_limit} label={`${f.label} used`} />
                    </li>
                  ))}
              </ul>
            </Card>
          </div>
        )}
      </Load>
    </>
  );
}
