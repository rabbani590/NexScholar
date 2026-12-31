"use client";
import { useState } from "react";
import { Plus } from "lucide-react";
import { api, ApiError, type BodyOf, items, type Shape, useAction, useApi } from "@/components/app/client";
import {
  Badge,
  Button,
  Card,
  Check,
  ErrorNote,
  Field,
  Input,
  Load,
  Modal,
  Select,
  Table,
  Textarea,
} from "@/components/app/kit";
import { label, minor, money, toMinor } from "@/components/app/format";
import { PROVIDERS, Form } from "./shared";

type PlanIn = BodyOf<"/admin/plans", "post">;
type Draft = {
  id?: string;
  code: string;
  name: string;
  description: string;
  kind: PlanIn["kind"];
  currency: string;
  interval: PlanIn["interval"];
  price: string;
  text: string;
  ai_budget_usd: number | string;
  active: boolean;
};

export function Plans() {
  const q = useApi("/admin/plans");
  const [p, setP] = useState<Draft | null>(null),
    [err, setErr] = useState<ApiError | null>(null);
  const open = (x?: Shape<"PlanAdminOut">) => {
    save.setError(null);
    setP(
      x
        ? {
            ...x,
            kind: x.kind as Draft["kind"],
            interval: x.interval as Draft["interval"],
            price: x.amount_minor === null ? "" : String(x.amount_minor / 100),
            text: x.features.join("\n"),
          }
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
    if (!p) return;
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
  const set = (k: string) => (e: { target: { value: string } }) => p && setP({ ...p, [k]: e.target.value });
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
                                  await api.post(`/admin/plans/${x.id}/publish`, {
                                    provider: n as "stripe" | "razorpay",
                                  });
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
