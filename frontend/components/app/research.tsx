"use client";
import type { Shape } from "@/lib/routes";
import { useEffect, useState } from "react";
import { ChevronDown, Download } from "lucide-react";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { api, items, useAction, useApi } from "./client";
import { Badge, Button, Check, ErrorNote, Field, Input, Meter, Notice } from "./kit";
import { label, money, num } from "./format";

/** Parts that every research screen shares: background work, consent for AI, sources and exports. */

const RUNNING = ["queued", "running"];
type Job =
  | Pick<Shape<"JobOut">, "id" | "status" | "done" | "total" | "step" | "cost_usd" | "max_cost_usd" | "error">
  | null
  | undefined;
export const isRunning = (job: Job) => !!job && RUNNING.includes(job.status);

/** Reloads while a job runs. */
export function useWhileRunning(job: Job, reload: () => void) {
  const on = isRunning(job);
  useEffect(() => {
    if (!on) return;
    const t = setInterval(reload, 2500);
    return () => clearInterval(t);
  }, [on, reload]);
}

export function JobStatus({ job, reload, working = "Working" }: { job: Job; reload: () => void; working?: string }) {
  const stop = useAction(async () => {
    if (job) await api.post(`/jobs/${job.id}/cancel`);
    reload();
  });
  useWhileRunning(job, reload);
  if (!job) return null;
  if (isRunning(job))
    return (
      <div role="status" className="rounded-lg border border-border bg-card p-4 shadow-card">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-3 text-sm">
          <p>
            <span className="font-medium">{working}.</span> {job.status === "queued" ? "Waiting to start." : job.step}
            {job.total ? ` ${num(job.done)} of ${num(job.total)}.` : ""}
          </p>
          <Button size="sm" variant="outline" pending={stop.pending} onClick={() => stop.run()}>
            Stop
          </Button>
        </div>
        <Meter value={job.done} max={job.total || 1} label="Progress" />
        {job.cost_usd > 0 && (
          <p className="mt-2 text-xs text-muted-foreground">
            AI cost so far: {money(job.cost_usd)}
            {job.max_cost_usd ? ` of at most ${money(job.max_cost_usd)}` : ""}
          </p>
        )}
        <ErrorNote error={stop.error} />
      </div>
    );
  if (job.status === "failed")
    return (
      <Notice tone="bad" title="The work did not finish">
        {job.error?.message}
      </Notice>
    );
  if (job.status === "cancelled") return <Notice tone="warn">Stopped. The parts that were finished are kept.</Notice>;
  return null;
}

export type AiChoice = { ai: boolean; ai_consent: boolean; max_cost_usd: number };
/** AI is off until the person turns it on and agrees that text leaves NexScholar. */
export function useAiChoice(on = false) {
  const [v, set] = useState<AiChoice>({ ai: on, ai_consent: false, max_cost_usd: 5 });
  return { v, set, ready: !v.ai || v.ai_consent };
}
export function AiOptions({
  choice,
  label: text,
  always,
  cost = true,
}: {
  choice: ReturnType<typeof useAiChoice>;
  label: React.ReactNode;
  always?: boolean;
  cost?: boolean;
}) {
  const { v, set } = choice;
  return (
    <div className="space-y-3 rounded-lg border border-border bg-muted/50 p-4">
      {always ? (
        <p className="text-sm">{text}</p>
      ) : (
        <Check label={text} checked={v.ai} onChange={(e) => set({ ...v, ai: e.target.checked })} />
      )}
      {v.ai && (
        <>
          <Consent value={v.ai_consent} onChange={(c) => set({ ...v, ai_consent: c })} />
          {cost && (
            <Field
              label="Stop at this AI cost (USD)"
              hint="It also counts toward your monthly AI allowance."
              className="max-w-60"
            >
              <Input
                type="number"
                min={0.5}
                max={100}
                step={0.5}
                value={v.max_cost_usd}
                onChange={(e) => set({ ...v, max_cost_usd: Number(e.target.value) })}
              />
            </Field>
          )}
        </>
      )}
    </div>
  );
}
export const Consent = ({ value, onChange }: { value: boolean; onChange: (v: boolean) => void }) => (
  <Check
    label="I agree that the text needed for this is sent to Anthropic's Claude API."
    checked={value}
    onChange={(e) => onChange(e.target.checked)}
  />
);

const GRADE: Record<string, "good" | "warn" | "bad" | "neutral"> = {
  strong: "good",
  moderate: "good",
  high: "good",
  weak: "warn",
  medium: "warn",
  low: "warn",
  unsupported: "bad",
};
export const Grade = ({ value }: { value?: string | null }) =>
  value ? <Badge tone={GRADE[value] ?? "neutral"}>Confidence: {value}</Badge> : null;
export const Standing = ({ value }: { value: string }) => (
  <Badge tone={value === "evidenced" || value === "observation" ? "good" : "warn"}>
    {value === "evidenced"
      ? "Evidenced"
      : value === "observation"
        ? "Observation"
        : value === "hypothesis"
          ? "AI hypothesis"
          : "Inferred"}
  </Badge>
);

export const doiLink = (doi?: string | null) =>
  doi ? (
    <a
      className="break-all text-link underline underline-offset-2 hover:decoration-2"
      href={`https://doi.org/${doi}`}
      target="_blank"
      rel="noopener noreferrer"
    >
      {doi}
    </a>
  ) : null;

type Quote = Pick<Shape<"Quoted">, "title" | "year" | "doi" | "page" | "quote"> & Partial<Shape<"Quoted">>;
/** Passages behind a statement, each with its paper and place. */
export function Passages({ rows, title }: { rows: Quote[]; title?: string }) {
  if (!rows?.length) return null;
  return (
    <div>
      {title && <p className="mb-2 text-sm font-semibold">{title}</p>}
      <ul className="space-y-3">
        {rows.map((e, i) => (
          <li key={i} className="border-l-2 border-border pl-3 text-sm">
            {e.quote && <blockquote className="font-document leading-relaxed">“{e.quote}”</blockquote>}
            {!e.quote && e.why && <p>{e.why}</p>}
            <p className="mt-1 text-muted-foreground">
              {e.title ?? e.study}
              {e.year ? ` (${e.year})` : ""}
              {e.page ? `, p. ${e.page}` : e.section ? `, ${e.section}` : e.quote ? ", no page number" : ""}.{" "}
              {doiLink(e.doi)}{" "}
              {"checked" in e && <span>{e.checked ? "Checked by a reader." : "Not checked by a reader yet."}</span>}
            </p>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** One button that offers the file formats. */
export function ExportMenu({
  path,
  formats,
  name,
  disabled,
}: {
  path: string;
  formats: { value: string; label: string }[];
  name: string;
  disabled?: boolean;
}) {
  const run = useAction(async (format: string) =>
    api.download(
      `${path}${path.includes("?") ? "&" : "?"}format=${format}`,
      `${name}.${format === "csv" && name.includes("graph") ? "zip" : format}`,
    ),
  );
  return (
    <div>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="outline" icon={Download} disabled={disabled} pending={run.pending}>
            Export
            <ChevronDown className="size-4 text-muted-foreground" aria-hidden />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          {formats.map((f) => (
            <DropdownMenuItem key={f.value} onSelect={() => run.run(f.value)}>
              {f.label}
            </DropdownMenuItem>
          ))}
        </DropdownMenuContent>
      </DropdownMenu>
      <ErrorNote error={run.error} />
    </div>
  );
}

export function useCollections(projectId?: string) {
  const q = useApi(`/collections?limit=100${projectId ? `&project_id=${projectId}` : ""}`);
  return {
    ...q,
    list: items(q.data),
    options: items(q.data).map((c) => ({ value: c.id, label: `${c.name} (${c.papers} papers)` })),
  };
}

/** What is left of a feature's monthly limit. Shown only where there is a limit. */
export function Allowance({ feature }: { feature: string }) {
  const q = useApi("/features");
  const f = items(q.data).find((x) => x.id === feature);
  if (!f) return null;
  if (!f.enabled)
    return (
      <Notice tone="warn" title="Switched off">
        An administrator has switched this feature off.
      </Notice>
    );
  return f.monthly_limit === null ? null : (
    <span className="block text-sm text-muted-foreground">
      {num(f.used)} of {num(f.monthly_limit)} {f.unit} used this month.
    </span>
  );
}
export const lines = (s: string) =>
  s
    .split(/\n|;/)
    .map((x) => x.trim())
    .filter(Boolean);

/** Findings about one relationship that point in different directions, side by side. */
export function Contradictions({ rows }: { rows: Shape<"Contradiction">[] }) {
  if (!rows?.length) return <p className="text-sm text-muted-foreground">None found in the papers that were read.</p>;
  return (
    <ul className="space-y-8">
      {rows.map((c, i) => (
        <li key={i}>
          <p className="flex flex-wrap items-center gap-2">
            <span className="font-medium">{c.about.replace(">", "and")}</span>
            <Badge tone="warn">{label(c.kind)}</Badge>
          </p>
          {c.caution && <p className="mt-1 text-sm text-muted-foreground">{c.caution}</p>}
          <div className="mt-3 grid gap-5 md:grid-cols-2">
            {Object.entries(c.sides).map(([side, xs]) => (
              <Passages key={side} title={`Reported as ${side}`} rows={xs} />
            ))}
          </div>
          {!!c.differences_to_examine?.length && (
            <div className="mt-3 text-sm">
              <p className="font-medium">How the studies differ</p>
              <ul className="mt-1 list-disc space-y-0.5 pl-5">
                {c.differences_to_examine.map((d) => (
                  <li key={String(d.dimension)}>
                    {label(String(d.dimension))}:{" "}
                    {Object.entries(d)
                      .filter(([k]) => k !== "dimension")
                      .map(([k, v]) => `${k}: ${[v].flat().join(", ") || "not reported"}`)
                      .join("; ")}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </li>
      ))}
    </ul>
  );
}

/** Figures that an AI text would change. The researcher approves them before the text is used. */
export function Figures({
  changes,
  approved,
  onChange,
}: {
  changes: Shape<"NumberChanges"> | null | undefined;
  approved: boolean;
  onChange: (v: boolean) => void;
}) {
  if (!changes) return null;
  return (
    <div className="mt-4">
      <Notice tone="warn" title="This suggestion changes figures">
        {!!changes.removed.length && <p>No longer there: {changes.removed.join(", ")}</p>}
        {!!changes.added.length && <p>New: {changes.added.join(", ")}</p>}
        {changes.reordered && <p>The same figures stand in another order.</p>}
        <div className="mt-2">
          <Check
            label="I compared them with my own work and approve the change."
            checked={approved}
            onChange={(e) => onChange(e.target.checked)}
          />
        </div>
      </Notice>
    </div>
  );
}
