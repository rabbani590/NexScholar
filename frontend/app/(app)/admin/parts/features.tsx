"use client";
import { useState } from "react";
import { type AnswerOf, api, items, useAction, useApi } from "@/components/app/client";
import { Badge, Button, Card, Check, Field, Input, Load, Modal, Table } from "@/components/app/kit";
import { label, num } from "@/components/app/format";
import { Form } from "./shared";

type Feature = AnswerOf<"/admin/features">["items"][number];

export function Features() {
  const q = useApi("/admin/features"),
    plans = useApi("/admin/plans");
  const [f, setF] = useState<(Omit<Feature, "plans"> & { limit: string; some: boolean; plans: string[] }) | null>(null),
    codes = items(plans.data).map((p) => p.code as string);
  const save = useAction(async () => {
    if (!f) return;
    await api.put(`/admin/features/${f.id}`, {
      enabled: f.enabled,
      monthly_limit: f.limit === "" ? null : Number(f.limit),
      plans: f.some ? f.plans : null,
    });
    setF(null);
    q.reload();
  });
  const open = (x: Feature) => {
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
