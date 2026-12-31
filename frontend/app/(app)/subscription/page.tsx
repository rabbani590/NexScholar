"use client";
import { useState } from "react";
import { Check, Crown, Receipt } from "lucide-react";
import { api, items, useAction, useApi } from "@/components/app/client";
import {
  Button,
  Card,
  Confirm,
  Empty,
  Field,
  ErrorNote,
  Input,
  LinkButton,
  Load,
  Notice,
  PageHeader,
  Select,
  Status,
  Table,
} from "@/components/app/kit";
import { useMe } from "@/components/app/session";
import { checkout, waitForPremium } from "@/components/app/checkout";
import { date, label, minor, money } from "@/components/app/format";

export default function Subscription() {
  const { me, reload: reloadMe } = useMe();
  const plans = useApi("/billing/plans"),
    sub = useApi("/billing/subscription"),
    pays = useApi("/billing/payments?limit=50");
  const [provider, setProvider] = useState(""),
    [phone, setPhone] = useState(""),
    [msg, setMsg] = useState<"" | "paid" | "waiting" | "closed">("");
  const ready = (plans.data?.providers ?? []).filter((p) => p.configured).map((p) => p.name);
  const using = provider || ready[0];
  const buy = useAction(async (code: string) => {
    setMsg("");
    const r = await checkout(code, using, me, phone);
    if (r === "redirect") return;
    if (r === "closed") {
      setMsg("closed");
      sub.reload();
      return;
    }
    setMsg("waiting");
    const s = await waitForPremium(r);
    setMsg(s.premium ? "paid" : "waiting");
    sub.reload();
    pays.reload();
    reloadMe();
  });
  return (
    <>
      <PageHeader title="Subscription" description="Your plan, payments and renewal." />
      <div className="space-y-3 empty:hidden [&:not(:empty)]:mb-6">
        {buy.error && <ErrorNote error={buy.error} />}
        {msg === "paid" && (
          <Notice tone="good" title="Payment confirmed">
            Premium is active on your account.
          </Notice>
        )}
        {msg === "waiting" && (
          <Notice>Waiting for the payment provider to confirm. Premium turns on by itself once it does.</Notice>
        )}
        {msg === "closed" && <Notice>The payment window was closed before the payment finished.</Notice>}
      </div>
      <Load q={sub} rows={2}>
        {(d) => {
          const s = d.subscription;
          return (
            <>
              {d.premium && s && (
                <section className="mb-6 rounded-lg border-t-4 border-gold bg-navy shadow-card p-6 dark:ring-1 dark:ring-border text-navy-foreground">
                  <div className="flex flex-wrap items-start justify-between gap-5">
                    <div>
                      <p className="flex items-center gap-2 text-sm text-gold">
                        <Crown className="size-4" aria-hidden />
                        {d.source === "institution" ? "Premium through your institution" : "Premium"}
                      </p>
                      <h2 className="mt-1 font-heading text-2xl font-bold">{d.plan?.name}</h2>
                      <p className="mt-2 text-sm text-navy-muted">
                        {s.cancel_at_period_end
                          ? `Ends on ${date(s.current_period_end)}. You keep Premium until then.`
                          : s.provider === "contract"
                            ? `Runs until ${date(s.current_period_end)}`
                            : `Renews on ${date(s.current_period_end)}`}
                      </p>
                      {s.status !== "active" && (
                        <p className="mt-3">
                          <Status value={s.status} />
                        </p>
                      )}
                    </div>
                    <dl className="flex gap-8 text-sm">
                      {d.source === "personal" && s.unit_amount_minor > 0 && (
                        <div>
                          <dt className="text-navy-muted">Price</dt>
                          <dd className="mt-1 text-lg font-semibold">
                            {minor(s.unit_amount_minor, s.currency)} a {s.interval}
                          </dd>
                        </div>
                      )}
                      <div>
                        <dt className="text-navy-muted">AI allowance</dt>
                        <dd className="mt-1 text-lg font-semibold">{money(d.ai_budget_usd)} a month</dd>
                      </div>
                    </dl>
                  </div>
                </section>
              )}
              {d.premium && (
                <div className="mb-6 flex flex-wrap gap-2">
                  <LinkButton href="/usage" variant="outline">
                    See AI usage
                  </LinkButton>
                  {d.source === "personal" && s && !s.cancel_at_period_end && s.provider !== "contract" && (
                    <Confirm
                      size="md"
                      label="Cancel subscription"
                      title="Cancel your subscription?"
                      body={`You keep Premium until ${date(s.current_period_end)}, and you will not be charged again. Your projects and documents stay in your account.`}
                      confirmLabel="Cancel subscription"
                      onConfirm={async () => {
                        await api.post("/billing/cancel");
                        sub.reload();
                      }}
                    />
                  )}
                </div>
              )}
              {!d.premium && (
                <>
                  {s && (s.status === "past_due" || s.status === "unpaid") && (
                    <div className="mb-6 space-y-3">
                      <Notice tone="warn" title="Your last payment did not go through">
                        {s.provider === "cashfree"
                          ? "Cancel this subscription, then subscribe again below."
                          : `Update your payment with ${label(s.provider)}, or cancel it and subscribe again below.`}
                      </Notice>
                      <Confirm
                        size="md"
                        label="Cancel subscription"
                        title="Cancel your subscription?"
                        body="You will not be charged again. Your projects and documents stay in your account."
                        confirmLabel="Cancel subscription"
                        onConfirm={async () => {
                          await api.post("/billing/cancel");
                          sub.reload();
                        }}
                      />
                    </div>
                  )}
                  <Load q={plans} rows={4}>
                    {(p) => (
                      <>
                        {!ready.length ? (
                          <div className="mb-5">
                            <Notice tone="warn" title="Payments are not configured">
                              Online payment is not set up on this server yet, so Premium cannot be bought here.
                            </Notice>
                          </div>
                        ) : (
                          ready.length > 1 && (
                            <label className="mb-5 flex items-center gap-3 text-sm">
                              Pay with
                              <Select
                                className="w-44"
                                options={ready.map((x) => ({ value: x, label: label(x) }))}
                                value={using}
                                onChange={(e) => setProvider(e.target.value)}
                              />
                            </label>
                          )
                        )}
                        {using === "cashfree" && (
                          <Field
                            className="mb-5 max-w-md"
                            label="Phone number"
                            hint="Cashfree needs it to set up the payment. We pass it on and do not keep it. You approve the plan today with a small amount that is given back, and the first payment follows in a day or two."
                          >
                            <Input
                              type="tel"
                              autoComplete="tel"
                              placeholder="+91 99000 00000"
                              value={phone}
                              onChange={(e) => setPhone(e.target.value)}
                            />
                          </Field>
                        )}
                        <div className="grid items-start gap-6 lg:grid-cols-2">
                          {items(p).map((x) => {
                            const prem = x.kind === "individual" && x.amount_minor;
                            return (
                              <section
                                key={x.id}
                                className={
                                  prem
                                    ? "rounded-lg border-t-4 border-gold bg-navy p-7 text-navy-foreground shadow-md"
                                    : "rounded-lg border border-border bg-card shadow-card p-7 shadow-sm"
                                }
                              >
                                <h2 className="flex items-center gap-2 font-heading text-xl font-bold">
                                  {prem && <Crown className="size-5 text-gold" aria-hidden />}
                                  {x.name}
                                </h2>
                                <p className="mt-3">
                                  {x.amount_minor ? (
                                    <>
                                      <span className="text-4xl font-bold tracking-tight">
                                        {minor(x.amount_minor, x.currency, true)}
                                      </span>
                                      <span className={prem ? "text-navy-muted" : "text-muted-foreground"}>
                                        {" "}
                                        a {x.interval}
                                      </span>
                                    </>
                                  ) : (
                                    <span className="text-2xl font-bold">Custom pricing</span>
                                  )}
                                </p>
                                {x.description && (
                                  <p
                                    className={`mt-3 text-sm leading-relaxed ${prem ? "text-navy-muted" : "text-muted-foreground"}`}
                                  >
                                    {x.description}
                                  </p>
                                )}
                                <ul className="my-6 space-y-2.5">
                                  {x.features.map((f: string) => (
                                    <li key={f} className="flex gap-2.5 text-sm">
                                      <Check
                                        className={`mt-0.5 size-4 shrink-0 ${prem ? "text-gold" : "text-primary"}`}
                                        aria-hidden
                                      />
                                      {f}
                                    </li>
                                  ))}
                                  {x.amount_minor && (
                                    <li className="flex gap-2.5 text-sm">
                                      <Check className="mt-0.5 size-4 shrink-0 text-gold" aria-hidden />
                                      {money(x.ai_budget_usd)} AI allowance each month
                                    </li>
                                  )}
                                </ul>
                                {x.amount_minor ? (
                                  <Button
                                    variant="gold"
                                    className="w-full"
                                    pending={buy.pending}
                                    disabled={
                                      !ready.length || (using === "cashfree" && phone.replace(/\D/g, "").length < 8)
                                    }
                                    onClick={() => buy.run(x.code)}
                                  >
                                    Subscribe
                                  </Button>
                                ) : (
                                  <LinkButton href="/contact" variant="outline">
                                    Talk to us
                                  </LinkButton>
                                )}
                              </section>
                            );
                          })}
                        </div>
                      </>
                    )}
                  </Load>
                </>
              )}
            </>
          );
        }}
      </Load>
      <Card flush title="Payments" className="mt-6">
        <Load q={pays} rows={2} empty={<Empty icon={Receipt} title="No payments yet" />}>
          {(d) => (
            <Table
              caption="Payments"
              rows={items(d)}
              columns={[
                { key: "d", label: "Date", render: (r) => date(r.paid_at ?? r.created_at) },
                { key: "a", label: "Amount", align: "right", render: (r) => minor(r.amount_minor, r.currency) },
                { key: "provider", label: "Paid through", render: (r) => label(r.provider) },
                { key: "status", label: "Status", render: (r) => <Status value={r.status} /> },
              ]}
            />
          )}
        </Load>
      </Card>
    </>
  );
}
