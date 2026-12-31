"use client";
import { useState } from "react";
import { type AnswerOf, api, useAction } from "@/components/app/client";
import { Badge, Button, ErrorNote, Field, Input, Modal, Status } from "@/components/app/kit";
import { dateTime, label, minor, toMinor } from "@/components/app/format";
import { Listing } from "./shared";

export function Payments() {
  const [p, setP] = useState<AnswerOf<"/admin/payments">["items"][number] | null>(null),
    [f, setF] = useState({ amount: "", reason: "" }),
    [tick, setTick] = useState(0);
  const left = p ? p.amount_minor - p.refunded_minor : 0;
  const go = useAction(async () => {
    if (!p) return;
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
