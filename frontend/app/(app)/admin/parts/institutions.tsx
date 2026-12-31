"use client";
import type { Shape } from "@/lib/routes";
import { useState } from "react";
import { api, items, useAction, useApi } from "@/components/app/client";
import { Button, Check, ErrorNote, Field, Input, Load, Status } from "@/components/app/kit";
import { date, label, num, toMinor } from "@/components/app/format";
import { iso, Form } from "./shared";

export function NewInstitution({ onDone }: { onDone: () => void }) {
  const [f, setF] = useState({ name: "", country: "", billing_email: "", admin_email: "" });
  const go = useAction(async () => {
    await api.post("/admin/institutions", f);
    onDone();
  });
  const b = (k: keyof typeof f) => ({
    value: f[k],
    onChange: (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value }),
  });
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
export function InstitutionPanel({ inst, onChange }: { inst: Shape<"InstitutionOut">; onChange: () => void }) {
  const q = useApi(`/admin/subscriptions?institution_id=${inst.id}&limit=100`);
  const [active, setActive] = useState<boolean>(inst.active);
  const [c, setC] = useState({ seats: "25", amount: "", currency: "USD", from: "", to: "", reference: "" }),
    [pay, setPay] = useState<{ id: string; amount: string; currency: string; reference: string; on: string } | null>(
      null,
    ),
    [seats, setSeats] = useState<{ id: string; n: string } | null>(null);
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
    if (!pay) return;
    await api.post(`/admin/institutions/${inst.id}/contracts/${pay.id}/payments`, {
      amount_minor: toMinor(pay.amount, pay.currency),
      currency: pay.currency,
      reference: pay.reference,
      paid_at: iso(pay.on),
    });
    setPay(null);
  });
  const change = useAction(async () => {
    if (!seats) return;
    await api.patch(`/admin/institutions/${inst.id}/contracts/${seats.id}`, { seats: Number(seats.n) });
    setSeats(null);
    done();
  });
  const b = (k: keyof typeof c) => ({
    value: c[k],
    onChange: (e: { target: { value: string } }) => setC({ ...c, [k]: e.target.value }),
  });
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
