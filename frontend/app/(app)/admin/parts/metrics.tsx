/* eslint-disable @typescript-eslint/no-explicit-any */
"use client";
import { items, useApi } from "@/components/app/client";
import { Badge, Bars, Card, Load, Notice, Stat } from "@/components/app/kit";
import { costBars } from "@/components/app/shapes";
import { bytes, label, money, num } from "@/components/app/format";
import { sums } from "./shared";

export function Metrics() {
  const q = useApi("/admin/metrics"),
    skills = useApi("/skills");
  const names = Object.fromEntries(items(skills.data).map((s) => [s.id, s.name]));
  return (
    <Load q={q} rows={6}>
      {(m) => (
        <div className="space-y-6">
          {m.payments.unmatched_webhooks + m.payments.refunds_needing_attention > 0 && (
            <Notice tone="warn" title="Payments need attention">
              {num(m.payments.refunds_needing_attention)} refunds without a clear result and{" "}
              {num(m.payments.unmatched_webhooks)} payment messages that match no subscription.
            </Notice>
          )}
          <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
            <Stat
              label="Users"
              value={num(m.users.total)}
              hint={`${num(m.users.new_this_month)} new this month, ${num(m.users.suspended)} suspended`}
            />
            <Stat
              label="Active subscriptions"
              value={num(m.subscriptions.active)}
              hint={`${num(m.subscriptions.past_due)} past due`}
            />
            <Stat label="Monthly recurring revenue" value={sums(m.mrr)} />
            <Stat
              label="Cancellations"
              value={num(m.subscriptions.cancelled_this_month)}
              hint={`This month. ${num(m.subscriptions.ending_at_period_end)} more will end`}
            />
            <Stat label="AI spend this month" value={m.ai.available ? money(m.ai.cost_usd) : "Unknown"} />
            <Stat
              label="AI cost per user"
              value={m.ai.available ? money(m.ai.cost_per_user_usd) : "Unknown"}
              hint={m.ai.available ? `${num(m.ai.users_with_usage)} users with AI use` : undefined}
            />
            <Stat
              label="Failed AI requests"
              value={m.ai.available ? num(m.ai.failed) : "Unknown"}
              hint={m.ai.available ? `of ${num(m.ai.requests)} this month` : undefined}
            />
            <Stat
              label="Storage"
              value={
                m.storage.available
                  ? bytes(m.storage.bytes ?? m.storage.total_bytes ?? m.storage.size_bytes)
                  : "Unknown"
              }
            />
            <Stat label="Payments received" value={sums(m.payments.received_this_month)} hint="This month" />
            <Stat label="Refunded" value={sums(m.payments.refunded_this_month)} hint="This month" />
            <Stat label="Failed payments" value={num(m.payments.failed_this_month)} hint="This month" />
            <Stat label="Institutions" value={num(m.institutions.active)} hint={`${num(m.institutions.seats)} seats`} />
          </div>
          {m.ai.available && (
            <div className="grid gap-6 lg:grid-cols-2">
              <Card title="AI cost by model">
                <Bars data={costBars(m.ai.by_model ?? [])} format={money} />
              </Card>
              <Card title="AI cost by skill">
                <Bars data={costBars(m.ai.by_skill ?? [], names).slice(0, 12)} format={money} />
              </Card>
              <Card title="Highest AI cost by user">
                <Bars
                  data={(m.ai.top_users ?? []).map((u: any) => ({
                    label: u.email ?? "Deleted account",
                    value: u.cost_usd,
                  }))}
                  format={money}
                />
              </Card>
              <Card title="Close to their AI limit">
                {!m.ai.cost_alerts?.length ? (
                  <p className="text-sm text-muted-foreground">Nobody.</p>
                ) : (
                  <ul className="-my-2 divide-y divide-border">
                    {m.ai.cost_alerts.map((a: any) => (
                      <li key={a.user_id} className="flex justify-between gap-3 py-2 text-sm">
                        <span className="truncate">{a.email}</span>
                        <span className="tabular-nums">
                          {money(a.cost_usd)} of {money(a.budget_usd)}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
            </div>
          )}
          <Card title="Payment providers">
            <ul className="grid gap-3 sm:grid-cols-2">
              {Object.entries<any>(m.payments.providers).map(([n, p]) => (
                <li key={n} className="flex items-center gap-2 text-sm">
                  <strong className="mr-1">{label(n)}</strong>
                  <Badge tone={p.payments ? "good" : "neutral"}>
                    {p.payments ? "Payments set up" : "Not configured"}
                  </Badge>
                  {p.payments && !p.webhooks && <Badge tone="warn">No webhook secret</Badge>}
                </li>
              ))}
            </ul>
          </Card>
        </div>
      )}
    </Load>
  );
}
