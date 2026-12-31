"use client";
import { useState } from "react";
import { type AnswerOf, api, ApiError, items, type Shape, useAction, useApi } from "@/components/app/client";
import {
  Card,
  Check,
  Confirm,
  Empty,
  ErrorNote,
  Field,
  Input,
  Load,
  Select,
  Table,
  Textarea,
} from "@/components/app/kit";
import { label, money } from "@/components/app/format";
import { Form } from "./shared";

export function Limits() {
  const q = useApi("/admin/limits");
  return <Load q={q}>{(d) => <LimitForms key={JSON.stringify(d)} d={d} reload={q.reload} />}</Load>;
}
function LimitForms({ d, reload }: { d: Shape<"LimitsOut">; reload: () => void }) {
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
          {d.plans.map((p) => (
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

export function Models() {
  const q = useApi("/admin/models"),
    s = useApi("/skills");
  return (
    <Load q={q}>{(d) => <ModelForm key={JSON.stringify(d)} d={d} skills={items(s.data)} reload={q.reload} />}</Load>
  );
}
function ModelForm({
  d,
  skills,
  reload,
}: {
  d: Shape<"ModelsConfig">;
  skills: AnswerOf<"/skills">["items"];
  reload: () => void;
}) {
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

export function Skills() {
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
