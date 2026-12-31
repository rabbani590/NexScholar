"use client";
import { useState } from "react";
import { api, type BodyOf, type Shape, useAction, useApi } from "@/components/app/client";
import { Check, Field, Input, Load, Select } from "@/components/app/kit";
import { date, money } from "@/components/app/format";
import { ROLES, iso, Form } from "./shared";

export function UserPanel({ id, onChange }: { id: string; onChange: () => void }) {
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
type Role = NonNullable<BodyOf<`/admin/users/${string}`, "patch">["role"]>;
function UserForms({ u, done }: { u: Shape<"UserDetail">; done: () => void }) {
  const [role, setRole] = useState(u.role as Role),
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
            <Select options={ROLES} value={role} onChange={(e) => setRole(e.target.value as Role)} />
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
