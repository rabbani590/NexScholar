/* eslint-disable @typescript-eslint/no-explicit-any */
"use client";
import { useEffect, useState } from "react";
import { Plus } from "lucide-react";
import { api, ApiError, items, qs, useAction, useApi } from "@/components/app/client";
import {
  Badge,
  Bars,
  Button,
  Card,
  Check,
  Confirm,
  Empty,
  ErrorNote,
  Field,
  Input,
  LinkButton,
  Load,
  Modal,
  Notice,
  PageHeader,
  Pager,
  Select,
  Stat,
  Status,
  Table,
  Tabs,
  Textarea,
  type Column,
} from "@/components/app/kit";
import { Integrations } from "@/components/app/integrations";
import { RoleGate } from "@/components/app/shell";
import { useMe } from "@/components/app/session";
import { costBars } from "@/components/app/shapes";
import { bytes, date, dateTime, label, minor, money, num, toMinor } from "@/components/app/format";

const PROVIDERS = ["razorpay", "stripe"];
const ROLES = ["researcher", "supervisor", "institution_admin", "admin"].map((v) => ({ value: v, label: label(v) }));
const sums = (l: any[]) => (l.length ? l.map((m) => minor(m.amount_minor, m.currency)).join(" + ") : "None");
const iso = (d: string, end = false) => new Date(`${d}T${end ? "23:59:59" : "00:00:00"}`).toISOString();

function Metrics() {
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

/** Paged admin table with optional search and filter. */
function Listing({
  path,
  title,
  columns,
  search,
  filter,
  actions,
  tick,
}: {
  path: string;
  title: string;
  columns: (reload: () => void) => Column<any>[];
  search?: string;
  filter?: { name: string; label: string; options: string[] };
  actions?: React.ReactNode;
  tick?: number;
}) {
  const [t, setT] = useState(""),
    [s, setS] = useState(""),
    [f, setF] = useState(""),
    [offset, setOffset] = useState(0);
  useEffect(() => {
    const x = setTimeout(() => {
      setS(t);
      setOffset(0);
    }, 250);
    return () => clearTimeout(x);
  }, [t]);
  const q = useApi(`${path}${qs({ q: s, ...(filter ? { [filter.name]: f } : {}), limit: 25, offset })}`);
  const { reload } = q;
  useEffect(() => {
    if (tick) reload();
  }, [tick, reload]);
  return (
    <Card flush title={title} actions={actions}>
      {(search || filter) && (
        <div className="flex flex-wrap gap-3 px-5 pb-4">
          {search && (
            <Input
              aria-label={search}
              placeholder={search}
              className="max-w-sm"
              value={t}
              onChange={(e) => setT(e.target.value)}
            />
          )}
          {filter && (
            <Select
              aria-label={filter.label}
              className="w-48"
              placeholder={filter.label}
              options={filter.options.map((v) => ({ value: v, label: label(v) }))}
              value={f}
              onChange={(e) => {
                setF(e.target.value);
                setOffset(0);
              }}
            />
          )}
        </div>
      )}
      <Load q={q} rows={5} empty={<Empty title="Nothing to show" />}>
        {(d) => (
          <>
            <Table caption={title} rows={items(d)} columns={columns(reload)} />
            <Pager total={d.total ?? 0} limit={25} offset={offset} onChange={setOffset} />
          </>
        )}
      </Load>
    </Card>
  );
}

const Form = ({
  go,
  children,
  button = "Save",
}: {
  go: { run: () => Promise<unknown>; pending: boolean; error: ApiError | null };
  children: React.ReactNode;
  button?: string;
}) => (
  <form
    className="space-y-4"
    onSubmit={(e) => {
      e.preventDefault();
      go.run();
    }}
  >
    {children}
    <ErrorNote error={go.error} />
    <div className="flex justify-end">
      <Button type="submit" pending={go.pending}>
        {button}
      </Button>
    </div>
  </form>
);

function UserPanel({ id, onChange }: { id: string; onChange: () => void }) {
  const q = useApi(`/admin/users/${id}`);
  return (
    <Load q={q}>
      {(u) => (
        <UserForms
          key={u.role + u.is_active + u.ai_budget_usd + u.premium}
          u={u}
          done={() => {
            q.reload();
            onChange();
          }}
        />
      )}
    </Load>
  );
}
function UserForms({ u, done }: { u: any; done: () => void }) {
  const [role, setRole] = useState(u.role),
    [active, setActive] = useState(u.is_active),
    [b, setB] = useState({ amount: String(u.ai_budget_usd), reason: "" }),
    [g, setG] = useState({ ends: "", reason: "" });
  const save = useAction(async () => {
    await api.patch(`/admin/users/${u.id}`, { role, is_active: active });
    done();
  });
  const budget = useAction(async () => {
    await api.put(`/admin/limits/users/${u.id}`, { ai_budget_usd: Number(b.amount), reason: b.reason });
    done();
  });
  const grant = useAction(async () => {
    await api.post("/admin/subscriptions/grant", { user_id: u.id, ends_at: iso(g.ends, true), reason: g.reason });
    done();
  });
  const [why, setWhy] = useState("");
  const mfa = useAction(async () => {
    await api.post(`/admin/users/${u.id}/reset-mfa`, { reason: why });
    setWhy("");
    done();
  });
  return (
    <div className="space-y-8">
      <dl className="grid grid-cols-2 gap-x-8 gap-y-3 text-sm sm:grid-cols-3">
        {(
          [
            ["Email", u.email],
            ["Joined", date(u.created_at)],
            ["Last sign-in", date(u.last_login_at)],
            ["Premium", u.premium ? "Yes" : "No"],
            ["AI use this month", u.ai_usage_this_month ? money(u.ai_usage_this_month.cost_usd) : "Unknown"],
            ["AI limit", money(u.ai_budget_usd)],
          ] as const
        ).map(([k, v]) => (
          <div key={k}>
            <dt className="text-muted-foreground">{k}</dt>
            <dd className="break-words">{v}</dd>
          </div>
        ))}
      </dl>
      <section>
        <h3 className="mb-3 font-heading font-bold">Access</h3>
        <Form go={save}>
          <Field label="Role">
            <Select options={ROLES} value={role} onChange={(e) => setRole(e.target.value)} />
          </Field>
          <Check label="This account can sign in" checked={active} onChange={(e) => setActive(e.target.checked)} />
          <p className="text-sm text-muted-foreground">Any change signs the person out on every device.</p>
        </Form>
      </section>
      <section>
        <h3 className="mb-3 font-heading font-bold">Monthly AI limit</h3>
        <Form go={budget} button="Set limit">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="US dollars">
              <Input
                type="number"
                min={0}
                step="0.01"
                required
                value={b.amount}
                onChange={(e) => setB({ ...b, amount: e.target.value })}
              />
            </Field>
            <Field label="Reason">
              <Input required minLength={3} value={b.reason} onChange={(e) => setB({ ...b, reason: e.target.value })} />
            </Field>
          </div>
        </Form>
      </section>
      {u.mfa_enabled && (
        <section>
          <h3 className="mb-3 font-heading font-bold">Lost two-step sign-in</h3>
          <Form go={mfa} button="Turn it off">
            <Field label="Reason" hint="Check who the person is first. The reason goes into the audit log.">
              <Input required minLength={10} maxLength={500} value={why} onChange={(e) => setWhy(e.target.value)} />
            </Field>
          </Form>
        </section>
      )}
      {!u.premium && (
        <section>
          <h3 className="mb-3 font-heading font-bold">Give free Premium</h3>
          <Form go={grant} button="Give access">
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Until">
                <Input type="date" required value={g.ends} onChange={(e) => setG({ ...g, ends: e.target.value })} />
              </Field>
              <Field label="Reason">
                <Input
                  required
                  minLength={3}
                  value={g.reason}
                  onChange={(e) => setG({ ...g, reason: e.target.value })}
                />
              </Field>
            </div>
          </Form>
        </section>
      )}
    </div>
  );
}

function Plans() {
  const q = useApi("/admin/plans");
  const [p, setP] = useState<any>(null),
    [err, setErr] = useState<ApiError | null>(null);
  const open = (x?: any) => {
    save.setError(null);
    setP(
      x
        ? { ...x, price: x.amount_minor === null ? "" : String(x.amount_minor / 100), text: x.features.join("\n") }
        : {
            code: "",
            name: "",
            description: "",
            kind: "individual",
            currency: "USD",
            interval: "month",
            price: "",
            text: "",
            ai_budget_usd: 30,
            active: true,
          },
    );
  };
  const save = useAction(async () => {
    const b = {
      name: p.name,
      description: p.description,
      currency: p.currency,
      features: p.text
        .split("\n")
        .map((x: string) => x.trim())
        .filter(Boolean),
      ai_budget_usd: Number(p.ai_budget_usd),
      ...(p.price ? { amount_minor: toMinor(p.price, p.currency) } : {}),
    };
    if (p.id) await api.patch(`/admin/plans/${p.id}`, { ...b, active: p.active });
    else await api.post("/admin/plans", { ...b, code: p.code, kind: p.kind, interval: p.interval });
    setP(null);
    q.reload();
  });
  const set = (k: string) => (e: any) => setP({ ...p, [k]: e.target.value });
  return (
    <>
      <div className="mb-4">
        <ErrorNote error={err} />
      </div>
      <Card
        flush
        title="Plans"
        description="A new price applies to new subscribers only, and has to be published again."
        actions={
          <Button size="sm" icon={Plus} onClick={() => open()}>
            New plan
          </Button>
        }
      >
        <Load q={q}>
          {(d) => (
            <Table
              caption="Plans"
              rows={items(d)}
              columns={[
                {
                  key: "name",
                  label: "Plan",
                  render: (x) => (
                    <>
                      <span className="font-medium">{x.name}</span>
                      <span className="block text-muted-foreground">{x.code}</span>
                    </>
                  ),
                },
                {
                  key: "a",
                  label: "Price",
                  align: "right",
                  render: (x) =>
                    x.amount_minor === null ? "By contract" : `${minor(x.amount_minor, x.currency)} a ${x.interval}`,
                },
                { key: "ai_budget_usd", label: "AI limit", align: "right", render: (x) => money(x.ai_budget_usd) },
                {
                  key: "active",
                  label: "Status",
                  render: (x) => <Badge tone={x.active ? "good" : "neutral"}>{x.active ? "On sale" : "Hidden"}</Badge>,
                },
                {
                  key: "p",
                  label: "Published",
                  render: (x) =>
                    x.amount_minor === null ? (
                      "—"
                    ) : (
                      <span className="flex flex-wrap gap-2">
                        {PROVIDERS.map((n) =>
                          x.provider_refs[n] ? (
                            <Badge key={n} tone="good">
                              {label(n)}
                            </Badge>
                          ) : (
                            <Button
                              key={n}
                              size="sm"
                              variant="outline"
                              onClick={async () => {
                                setErr(null);
                                try {
                                  await api.post(`/admin/plans/${x.id}/publish`, { provider: n });
                                  q.reload();
                                } catch (e) {
                                  setErr(e as ApiError);
                                }
                              }}
                            >
                              Publish to {label(n)}
                            </Button>
                          ),
                        )}
                      </span>
                    ),
                },
                {
                  key: "e",
                  label: "",
                  render: (x) => (
                    <Button size="sm" variant="outline" onClick={() => open(x)}>
                      Edit
                    </Button>
                  ),
                },
              ]}
            />
          )}
        </Load>
      </Card>
      <Modal wide open={!!p} onClose={() => setP(null)} title={p?.id ? "Edit plan" : "New plan"}>
        {p && (
          <Form go={save}>
            {!p.id && (
              <div className="grid gap-4 sm:grid-cols-3">
                <Field label="Code" hint="Small letters, digits and _">
                  <Input required pattern="[a-z0-9_]{3,64}" value={p.code} onChange={set("code")} />
                </Field>
                <Field label="Kind">
                  <Select
                    options={["individual", "institution"].map((v) => ({ value: v, label: label(v) }))}
                    value={p.kind}
                    onChange={set("kind")}
                  />
                </Field>
                <Field label="Billed">
                  <Select
                    options={[
                      { value: "month", label: "Monthly" },
                      { value: "year", label: "Yearly" },
                    ]}
                    value={p.interval}
                    onChange={set("interval")}
                  />
                </Field>
              </div>
            )}
            <Field label="Name">
              <Input required value={p.name} onChange={set("name")} />
            </Field>
            <Field label="Description">
              <Textarea rows={2} value={p.description} onChange={set("description")} />
            </Field>
            <div className="grid gap-4 sm:grid-cols-3">
              <Field label="Price" hint={p.id ? undefined : "Empty means sold by contract"}>
                <Input type="number" min="0.01" step="0.01" value={p.price} onChange={set("price")} />
              </Field>
              <Field label="Currency">
                <Input required pattern="[A-Z]{3}" value={p.currency} onChange={set("currency")} />
              </Field>
              <Field label="Monthly AI limit, USD">
                <Input
                  type="number"
                  min={0}
                  step="0.01"
                  required
                  value={p.ai_budget_usd}
                  onChange={set("ai_budget_usd")}
                />
              </Field>
            </div>
            <Field label="Features" hint="One per line">
              <Textarea rows={8} value={p.text} onChange={set("text")} />
            </Field>
            {p.id && (
              <Check label="On sale" checked={p.active} onChange={(e) => setP({ ...p, active: e.target.checked })} />
            )}
          </Form>
        )}
      </Modal>
    </>
  );
}

function Limits() {
  const q = useApi("/admin/limits");
  return <Load q={q}>{(d) => <LimitForms key={JSON.stringify(d)} d={d} reload={q.reload} />}</Load>;
}
function LimitForms({ d, reload }: { d: any; reload: () => void }) {
  const [f, setF] = useState({ a: String(d.default_budget_usd), t: String(d.alert_threshold_pct) });
  const save = useAction(async () => {
    await api.patch("/admin/limits", { default_budget_usd: Number(f.a), alert_threshold_pct: Number(f.t) });
    reload();
  });
  return (
    <div className="grid items-start gap-6 lg:grid-cols-2">
      <Card title="Defaults">
        <Form go={save}>
          <Field label="Monthly AI limit without a plan, USD">
            <Input
              type="number"
              min={0}
              step="0.01"
              required
              value={f.a}
              onChange={(e) => setF({ ...f, a: e.target.value })}
            />
          </Field>
          <Field label="Warn at this share of the limit, %">
            <Input
              type="number"
              min={1}
              max={100}
              required
              value={f.t}
              onChange={(e) => setF({ ...f, t: e.target.value })}
            />
          </Field>
        </Form>
      </Card>
      <Card title="Limits by plan" description="Change these on the plan.">
        <ul className="-my-2 divide-y divide-border">
          {d.plans.map((p: any) => (
            <li key={p.id} className="flex justify-between py-2 text-sm">
              <span>{label(p.code)}</span>
              <span className="tabular-nums">{money(p.ai_budget_usd)}</span>
            </li>
          ))}
        </ul>
      </Card>
      <Card flush title="Personal limits" description="Set one from a user's Manage button." className="lg:col-span-2">
        {!d.overrides.length ? (
          <Empty title="No personal limits" />
        ) : (
          <Table
            caption="Personal limits"
            rows={d.overrides}
            rowKey={(r) => r.user_id}
            columns={[
              { key: "email", label: "User" },
              { key: "ai_budget_usd", label: "Limit", align: "right", render: (r) => money(r.ai_budget_usd) },
              { key: "reason", label: "Reason" },
              {
                key: "x",
                label: "",
                render: (r) => (
                  <Confirm
                    label="Remove"
                    title="Remove this personal limit?"
                    body="The limit of their plan applies again."
                    onConfirm={async () => {
                      await api.del(`/admin/limits/users/${r.user_id}`);
                      reload();
                    }}
                  />
                ),
              },
            ]}
          />
        )}
      </Card>
    </div>
  );
}

function Models() {
  const q = useApi("/admin/models"),
    s = useApi("/skills");
  return (
    <Load q={q}>{(d) => <ModelForm key={JSON.stringify(d)} d={d} skills={items(s.data)} reload={q.reload} />}</Load>
  );
}
function ModelForm({ d, skills, reload }: { d: any; skills: any[]; reload: () => void }) {
  const [def, setDef] = useState(d.default ?? ""),
    [allowed, setAllowed] = useState(d.allowed.join("\n")),
    [by, setBy] = useState<Record<string, string>>(d.by_skill),
    [pick, setPick] = useState("");
  const save = useAction(async () => {
    await api.put("/admin/models", {
      default: def.trim() || null,
      allowed: allowed
        .split("\n")
        .map((x: string) => x.trim())
        .filter(Boolean),
      by_skill: Object.fromEntries(Object.entries(by).filter(([, v]) => v.trim())),
    });
    reload();
  });
  return (
    <Card
      title="AI models"
      description="Leave everything empty to use the built-in routing, which picks a model by the difficulty of the work."
    >
      <Form go={save}>
        <Field label="Default model" hint="A Claude model id">
          <Input pattern="claude-[a-z0-9.\-]+" value={def} onChange={(e) => setDef(e.target.value)} />
        </Field>
        <Field label="Allowed models" hint="One id per line. Empty allows every model the gateway knows.">
          <Textarea rows={4} value={allowed} onChange={(e) => setAllowed(e.target.value)} />
        </Field>
        <fieldset className="space-y-3">
          <legend className="text-sm font-medium">Model for one skill</legend>
          {Object.entries(by).map(([k, v]) => (
            <div key={k} className="grid grid-cols-2 items-center gap-3 text-sm">
              <span>{skills.find((s) => s.id === k)?.name ?? k}</span>
              <Input
                aria-label={`Model for ${k}`}
                pattern="claude-[a-z0-9.\-]+"
                value={v}
                placeholder="Empty removes this rule"
                onChange={(e) => setBy({ ...by, [k]: e.target.value })}
              />
            </div>
          ))}
          <Select
            aria-label="Add a skill"
            placeholder="Add a skill"
            options={skills.filter((s) => !(s.id in by)).map((s) => ({ value: s.id, label: s.name }))}
            value={pick}
            onChange={(e) => {
              if (e.target.value) setBy({ ...by, [e.target.value]: "" });
              setPick("");
            }}
          />
        </fieldset>
      </Form>
    </Card>
  );
}

function Skills() {
  const q = useApi("/skills");
  const [err, setErr] = useState<ApiError | null>(null);
  return (
    <Card title="Skill availability" description="A skill that is off cannot be started by anyone.">
      <ErrorNote error={err} />
      <Load q={q}>
        {(d) => (
          <ul className="grid gap-x-10 md:grid-cols-2">
            {items(d).map((s) => (
              <li key={s.id} className="border-b border-border py-3">
                <Check
                  label={s.name}
                  checked={s.available}
                  onChange={async (e) => {
                    setErr(null);
                    try {
                      await api.patch(`/admin/skills/${s.id}`, { enabled: e.target.checked });
                      q.reload();
                    } catch (x) {
                      setErr(x as ApiError);
                    }
                  }}
                />
              </li>
            ))}
          </ul>
        )}
      </Load>
    </Card>
  );
}

function Features() {
  const q = useApi("/admin/features"),
    plans = useApi("/admin/plans");
  const [f, setF] = useState<any>(null),
    codes = items(plans.data).map((p) => p.code as string);
  const save = useAction(async () => {
    await api.put(`/admin/features/${f.id}`, {
      enabled: f.enabled,
      monthly_limit: f.limit === "" ? null : Number(f.limit),
      plans: f.some ? f.plans : null,
    });
    setF(null);
    q.reload();
  });
  const open = (x: any) => {
    save.setError(null);
    setF({
      ...x,
      limit: x.monthly_limit === null ? "" : String(x.monthly_limit),
      some: x.plans !== null,
      plans: x.plans ?? codes,
    });
  };
  return (
    <>
      <Card
        flush
        title="Research features"
        description="Who may use each feature, and how often one person may use it in a month. AI spending has its own limit."
      >
        <Load q={q}>
          {(d) => (
            <Table
              caption="Research features"
              rows={items(d)}
              columns={[
                { key: "label", label: "Feature", className: "font-medium" },
                {
                  key: "enabled",
                  label: "State",
                  render: (x) => <Badge tone={x.enabled ? "good" : "warn"}>{x.enabled ? "On" : "Off"}</Badge>,
                },
                {
                  key: "plans",
                  label: "Plans",
                  render: (x) => (x.plans ? x.plans.map(label).join(", ") : "Every plan"),
                },
                {
                  key: "monthly_limit",
                  label: "Monthly limit",
                  render: (x) => (x.monthly_limit === null ? "None" : `${num(x.monthly_limit)} ${x.unit}`),
                },
                {
                  key: "used",
                  label: "Used this month",
                  render: (x) =>
                    x.unit
                      ? `${num(x.used)} by ${num(x.people)} ${x.people === 1 ? "person" : "people"}`
                      : "Not counted",
                },
                {
                  key: "x",
                  label: "",
                  align: "right",
                  render: (x) => (
                    <Button size="sm" variant="outline" onClick={() => open(x)}>
                      Edit
                    </Button>
                  ),
                },
              ]}
            />
          )}
        </Load>
      </Card>
      <Modal open={!!f} onClose={() => setF(null)} title={f?.label ?? "Feature"}>
        {f && (
          <Form go={save}>
            <Check
              label="This feature is on"
              checked={f.enabled}
              onChange={(e) => setF({ ...f, enabled: e.target.checked })}
            />
            {f.unit && (
              <Field label={`Monthly limit for each person, in ${f.unit}`} hint="Empty means no limit.">
                <Input
                  type="number"
                  min={0}
                  max={1000000}
                  value={f.limit}
                  onChange={(e) => setF({ ...f, limit: e.target.value })}
                />
              </Field>
            )}
            <Check
              label="Only for some plans"
              checked={f.some}
              onChange={(e) => setF({ ...f, some: e.target.checked })}
            />
            {f.some && (
              <fieldset className="space-y-2 pl-7">
                <legend className="sr-only">Plans</legend>
                {codes.map((c) => (
                  <Check
                    key={c}
                    label={label(c)}
                    checked={f.plans.includes(c)}
                    onChange={(e) =>
                      setF({ ...f, plans: e.target.checked ? [...f.plans, c] : f.plans.filter((k: string) => k !== c) })
                    }
                  />
                ))}
              </fieldset>
            )}
          </Form>
        )}
      </Modal>
    </>
  );
}

function NewInstitution({ onDone }: { onDone: () => void }) {
  const [f, setF] = useState({ name: "", country: "", billing_email: "", admin_email: "" });
  const go = useAction(async () => {
    await api.post("/admin/institutions", f);
    onDone();
  });
  const b = (k: keyof typeof f) => ({ value: f[k], onChange: (e: any) => setF({ ...f, [k]: e.target.value }) });
  return (
    <Form go={go} button="Create">
      <Field label="Name">
        <Input required minLength={2} {...b("name")} />
      </Field>
      <Field label="Country">
        <Input {...b("country")} />
      </Field>
      <Field label="Billing email">
        <Input type="email" required {...b("billing_email")} />
      </Field>
      <Field label="First administrator's email" hint="They accept the invitation after signing in with this address.">
        <Input type="email" required {...b("admin_email")} />
      </Field>
    </Form>
  );
}
function InstitutionPanel({ inst, onChange }: { inst: any; onChange: () => void }) {
  const q = useApi(`/admin/subscriptions?institution_id=${inst.id}&limit=100`);
  const [active, setActive] = useState<boolean>(inst.active);
  const [c, setC] = useState({ seats: "25", amount: "", currency: "USD", from: "", to: "", reference: "" }),
    [pay, setPay] = useState<any>(null),
    [seats, setSeats] = useState<any>(null);
  const done = () => {
    q.reload();
    onChange();
  };
  const status = useAction(async (v: boolean) => {
    await api.patch(`/admin/institutions/${inst.id}`, { active: v });
    setActive(v);
    onChange();
  });
  const add = useAction(async () => {
    await api.post(`/admin/institutions/${inst.id}/contracts`, {
      seats: Number(c.seats),
      amount_minor: toMinor(c.amount, c.currency),
      currency: c.currency,
      starts_at: iso(c.from),
      ends_at: iso(c.to, true),
      reference: c.reference,
    });
    setC({ ...c, reference: "", amount: "" });
    done();
  });
  const record = useAction(async () => {
    await api.post(`/admin/institutions/${inst.id}/contracts/${pay.id}/payments`, {
      amount_minor: toMinor(pay.amount, pay.currency),
      currency: pay.currency,
      reference: pay.reference,
      paid_at: iso(pay.on),
    });
    setPay(null);
  });
  const change = useAction(async () => {
    await api.patch(`/admin/institutions/${inst.id}/contracts/${seats.id}`, { seats: Number(seats.n) });
    setSeats(null);
    done();
  });
  const b = (k: keyof typeof c) => ({ value: c[k], onChange: (e: any) => setC({ ...c, [k]: e.target.value }) });
  return (
    <div className="space-y-8">
      <section>
        <Check
          label="This institution is active"
          checked={active}
          disabled={status.pending}
          onChange={(e) => status.run(e.target.checked)}
        />
        <p className="mt-1 text-sm text-muted-foreground">
          When it is off, its members lose their seats. Its contracts are not cancelled.
        </p>
        <ErrorNote error={status.error} />
      </section>
      <section>
        <h3 className="mb-3 font-heading font-bold">Contracts</h3>
        <Load q={q} empty={<p className="text-sm text-muted-foreground">None yet.</p>}>
          {(d) => (
            <ul className="divide-y divide-border">
              {items(d).map((s) => (
                <li key={s.id} className="flex flex-wrap items-center gap-3 py-3 text-sm">
                  <span className="min-w-0 flex-1">
                    <strong>{s.contract_reference ?? label(s.provider)}</strong>
                    <span className="block text-muted-foreground">
                      {num(s.seats)} seats, {date(s.current_period_start)} to {date(s.current_period_end)}
                    </span>
                  </span>
                  <Status value={s.status} />
                  {s.provider === "contract" && (
                    <>
                      <Button size="sm" variant="outline" onClick={() => setSeats({ id: s.id, n: String(s.seats) })}>
                        Seats
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => setPay({ id: s.id, amount: "", currency: s.currency, reference: "", on: "" })}
                      >
                        Record payment
                      </Button>
                    </>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Load>
        {seats && (
          <div className="mt-3 rounded-lg border border-border p-4">
            <Form go={change} button="Change seats">
              <Field label="Seats">
                <Input
                  type="number"
                  min={1}
                  required
                  value={seats.n}
                  onChange={(e) => setSeats({ ...seats, n: e.target.value })}
                />
              </Field>
            </Form>
          </div>
        )}
        {pay && (
          <div className="mt-3 rounded-lg border border-border p-4">
            <Form go={record} button="Record payment">
              <div className="grid gap-4 sm:grid-cols-3">
                <Field label={`Amount, ${pay.currency}`}>
                  <Input
                    type="number"
                    min="0.01"
                    step="0.01"
                    required
                    value={pay.amount}
                    onChange={(e) => setPay({ ...pay, amount: e.target.value })}
                  />
                </Field>
                <Field label="Paid on">
                  <Input type="date" required value={pay.on} onChange={(e) => setPay({ ...pay, on: e.target.value })} />
                </Field>
                <Field label="Bank reference">
                  <Input
                    required
                    value={pay.reference}
                    onChange={(e) => setPay({ ...pay, reference: e.target.value })}
                  />
                </Field>
              </div>
            </Form>
          </div>
        )}
      </section>
      <section>
        <h3 className="mb-3 font-heading font-bold">New contract</h3>
        <Form go={add} button="Add contract">
          <div className="grid gap-4 sm:grid-cols-3">
            <Field label="Seats">
              <Input type="number" min={1} required {...b("seats")} />
            </Field>
            <Field label="Total price">
              <Input type="number" min={0} step="0.01" required {...b("amount")} />
            </Field>
            <Field label="Currency">
              <Input required pattern="[A-Z]{3}" {...b("currency")} />
            </Field>
            <Field label="Starts">
              <Input type="date" required {...b("from")} />
            </Field>
            <Field label="Ends">
              <Input type="date" required {...b("to")} />
            </Field>
            <Field label="Reference">
              <Input required {...b("reference")} />
            </Field>
          </div>
        </Form>
      </section>
    </div>
  );
}

function Payments() {
  const [p, setP] = useState<any>(null),
    [f, setF] = useState({ amount: "", reason: "" }),
    [tick, setTick] = useState(0);
  const left = p ? p.amount_minor - p.refunded_minor : 0;
  const go = useAction(async () => {
    await api.post("/admin/refunds", {
      payment_id: p.id,
      amount_minor: f.amount ? toMinor(f.amount, p.currency) : null,
      reason: f.reason,
    });
    setP(null);
    setTick((t) => t + 1);
  });
  return (
    <div className="space-y-6">
      <Listing
        path="/admin/payments"
        title="Payments"
        tick={tick}
        filter={{ name: "status", label: "Any status", options: ["paid", "failed"] }}
        columns={() => [
          { key: "d", label: "Date", render: (r) => dateTime(r.paid_at ?? r.created_at) },
          { key: "provider", label: "Provider", render: (r) => label(r.provider) },
          { key: "a", label: "Amount", align: "right", render: (r) => minor(r.amount_minor, r.currency) },
          {
            key: "r",
            label: "Refunded",
            align: "right",
            render: (r) => (r.refunded_minor ? minor(r.refunded_minor, r.currency) : "—"),
          },
          { key: "status", label: "Status", render: (r) => <Status value={r.status} /> },
          {
            key: "x",
            label: "",
            render: (r) =>
              r.status === "paid" &&
              r.provider !== "contract" &&
              r.refunded_minor < r.amount_minor && (
                <Button
                  size="sm"
                  variant="danger"
                  onClick={() => {
                    go.setError(null);
                    setF({ amount: "", reason: "" });
                    setP(r);
                  }}
                >
                  Refund
                </Button>
              ),
          },
        ]}
      />
      <Listing
        path="/admin/refunds"
        title="Refunds"
        tick={tick}
        columns={() => [
          { key: "created_at", label: "Date", render: (r) => dateTime(r.created_at) },
          { key: "a", label: "Amount", align: "right", render: (r) => minor(r.amount_minor, r.currency) },
          {
            key: "status",
            label: "Status",
            render: (r) =>
              r.status === "unknown" ? <Badge tone="warn">Check with provider</Badge> : <Status value={r.status} />,
          },
          { key: "reason", label: "Reason" },
          { key: "error", label: "Problem" },
        ]}
      />
      <Modal open={!!p} onClose={() => setP(null)} title="Refund payment">
        {p && (
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              go.run();
            }}
          >
            <p className="text-sm text-muted-foreground">
              The money goes back through {label(p.provider)} and cannot be taken back. The subscription is not
              cancelled by this.
            </p>
            <Field
              label={`Amount, ${p.currency}`}
              hint={`Leave empty to refund all that is left, ${minor(left, p.currency)}.`}
            >
              <Input
                type="number"
                min="0.01"
                step="0.01"
                value={f.amount}
                onChange={(e) => setF({ ...f, amount: e.target.value })}
              />
            </Field>
            <Field label="Reason">
              <Input required minLength={3} value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} />
            </Field>
            <ErrorNote error={go.error} />
            <div className="flex justify-end gap-2">
              <Button variant="outline" onClick={() => setP(null)}>
                Go back
              </Button>
              <Button type="submit" variant="danger" pending={go.pending}>
                Send refund of {f.amount ? minor(toMinor(f.amount, p.currency), p.currency) : minor(left, p.currency)}
              </Button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}

const TABS = [
  "overview",
  "users",
  "subscriptions",
  "payments",
  "institutions",
  "plans",
  "limits",
  "models",
  "skills",
  "features",
  "audit",
].map((id) => ({
  id,
  label: ({ limits: "AI limits", audit: "Audit log" } as Record<string, string>)[id] ?? label(id),
}));
export default function Admin() {
  const { me } = useMe();
  const [tab, setTab] = useState("overview"),
    [user, setUser] = useState<any>(null),
    [inst, setInst] = useState<any>(null),
    [make, setMake] = useState(false),
    [tick, setTick] = useState(0),
    [err, setErr] = useState<ApiError | null>(null);
  const bump = () => setTick((t) => t + 1);
  if (me.role === "admin" && !me.mfa_enabled)
    return (
      <>
        <PageHeader title="Administration" />
        <Notice
          tone="warn"
          title="Turn on two-step sign-in"
          action={
            <LinkButton href="/account" size="sm">
              Set up
            </LinkButton>
          }
        >
          Administrators need two-step sign-in before they can open this area.
        </Notice>
      </>
    );
  return (
    <RoleGate me={me} roles={["admin"]}>
      <PageHeader
        title="Administration"
        description="Accounts, revenue and AI spending. Research content is never shown here."
      />
      <Tabs
        tabs={me.is_super_admin ? [...TABS, { id: "integrations", label: "Integrations" }] : TABS}
        value={tab}
        onChange={setTab}
      />
      <ErrorNote error={err} />
      {tab === "overview" && <Metrics />}
      {tab === "users" && (
        <Listing
          key="u"
          path="/admin/users"
          title="Users"
          search="Search name or email"
          filter={{ name: "role", label: "All roles", options: ROLES.map((r) => r.value) }}
          tick={tick}
          columns={() => [
            {
              key: "email",
              label: "User",
              render: (u) => (
                <>
                  <span className="font-medium">{u.name}</span>
                  <span className="block text-muted-foreground">{u.email}</span>
                </>
              ),
            },
            { key: "role", label: "Role", render: (u) => label(u.role) },
            {
              key: "is_active",
              label: "Account",
              render: (u) => <Badge tone={u.is_active ? "good" : "bad"}>{u.is_active ? "Active" : "Suspended"}</Badge>,
            },
            { key: "mfa_enabled", label: "Two-step" },
            { key: "created_at", label: "Joined", render: (u) => date(u.created_at) },
            {
              key: "x",
              label: "",
              render: (u) => (
                <Button size="sm" variant="outline" onClick={() => setUser(u)}>
                  Manage
                </Button>
              ),
            },
          ]}
        />
      )}
      {tab === "subscriptions" && (
        <Listing
          key="s"
          path="/admin/subscriptions"
          title="Subscriptions"
          search="Search customer"
          filter={{
            name: "status",
            label: "Any status",
            options: ["active", "past_due", "pending", "cancelled", "expired"],
          }}
          columns={(reload) => [
            { key: "c", label: "Customer", render: (s) => s.user_email ?? s.institution_name ?? "Deleted account" },
            { key: "plan_code", label: "Plan", render: (s) => label(s.plan_code) },
            {
              key: "a",
              label: "Price",
              align: "right",
              render: (s) => `${minor(s.unit_amount_minor, s.currency)}${s.seats > 1 ? ` × ${num(s.seats)}` : ""}`,
            },
            {
              key: "status",
              label: "Status",
              render: (s) => (
                <span className="flex flex-wrap gap-1">
                  <Status value={s.status} />
                  {s.cancel_at_period_end && <Badge>Ending</Badge>}
                </span>
              ),
            },
            { key: "provider", label: "Provider", render: (s) => label(s.provider) },
            { key: "end", label: "Period ends", render: (s) => date(s.current_period_end) },
            {
              key: "x",
              label: "",
              render: (s) => (
                <span className="flex justify-end gap-2">
                  {s.provider !== "contract" && (
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={async () => {
                        setErr(null);
                        try {
                          await api.post(`/admin/subscriptions/${s.id}/sync`);
                          reload();
                        } catch (e) {
                          setErr(e as ApiError);
                        }
                      }}
                    >
                      Refresh
                    </Button>
                  )}
                  {["active", "past_due"].includes(s.status) && !s.cancel_at_period_end && (
                    <Confirm
                      label="Cancel"
                      title="Cancel this subscription?"
                      body="It is not renewed. Access continues to the end of the paid period."
                      confirmLabel="Cancel subscription"
                      onConfirm={async () => {
                        await api.post(`/admin/subscriptions/${s.id}/cancel`, { at_period_end: true });
                        reload();
                      }}
                    />
                  )}
                </span>
              ),
            },
          ]}
        />
      )}
      {tab === "payments" && <Payments />}
      {tab === "institutions" && (
        <Listing
          key="i"
          path="/admin/institutions"
          title="Institutions"
          search="Search institutions"
          tick={tick}
          actions={
            <Button size="sm" icon={Plus} onClick={() => setMake(true)}>
              New institution
            </Button>
          }
          columns={() => [
            {
              key: "name",
              label: "Name",
              render: (i) => (
                <>
                  <span className="font-medium">{i.name}</span>
                  <span className="block text-muted-foreground">{i.country}</span>
                </>
              ),
            },
            { key: "billing_email", label: "Billing email" },
            { key: "seats", label: "Seats", align: "right", render: (i) => `${num(i.seats_used)} of ${num(i.seats)}` },
            {
              key: "active",
              label: "Status",
              render: (i) => <Badge tone={i.active ? "good" : "neutral"}>{i.active ? "Active" : "Inactive"}</Badge>,
            },
            {
              key: "x",
              label: "",
              render: (i) => (
                <Button size="sm" variant="outline" onClick={() => setInst(i)}>
                  Manage
                </Button>
              ),
            },
          ]}
        />
      )}
      {tab === "plans" && <Plans />}
      {tab === "limits" && <Limits />}
      {tab === "models" && <Models />}
      {tab === "skills" && <Skills />}
      {tab === "features" && <Features />}
      {tab === "integrations" && me.is_super_admin && <Integrations />}
      {tab === "audit" && (
        <Listing
          key="a"
          path="/admin/audit"
          title="Audit log"
          columns={() => [
            { key: "created_at", label: "When", render: (a) => dateTime(a.created_at) },
            { key: "actor", label: "Who", render: (a) => a.actor_email ?? a.actor_id ?? "System" },
            { key: "action", label: "Action", render: (a) => label(a.action.replace(/\./g, " ")) },
            { key: "target", label: "Target", className: "max-w-48 break-all" },
            {
              key: "meta",
              label: "Details",
              className: "max-w-md break-words text-muted-foreground",
              render: (a) =>
                Object.entries(a.meta)
                  .map(([k, v]) => `${label(k)}: ${typeof v === "object" ? JSON.stringify(v) : v}`)
                  .join("; "),
            },
          ]}
        />
      )}
      <Modal wide open={!!user} onClose={() => setUser(null)} title={user?.name ?? "User"}>
        {user && <UserPanel id={user.id} onChange={bump} />}
      </Modal>
      <Modal open={make} onClose={() => setMake(false)} title="New institution">
        <NewInstitution
          onDone={() => {
            setMake(false);
            bump();
          }}
        />
      </Modal>
      <Modal wide open={!!inst} onClose={() => setInst(null)} title={inst?.name ?? "Institution"}>
        {inst && <InstitutionPanel inst={inst} onChange={bump} />}
      </Modal>
    </RoleGate>
  );
}
