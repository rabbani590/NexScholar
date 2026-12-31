"use client";
import { use, useState } from "react";
import { CalendarRange, Pencil, Plus, Trash2 } from "lucide-react";
import { type AnswerOf, api, type BodyOf, items, type Shape, useAction, useApi } from "@/components/app/client";
import {
  Badge,
  Button,
  Card,
  Check,
  Confirm,
  Empty,
  ErrorNote,
  Field,
  IconButton,
  Input,
  Load,
  Meter,
  Modal,
  PageHeader,
  Select,
  Stat,
  Tabs,
  Textarea,
} from "@/components/app/kit";
import { DueList, History, isReviewer } from "@/components/app/together";
import { date, dateTime, label } from "@/components/app/format";
import { cn } from "@/lib/utils";

type PlanData = AnswerOf<`/projects/${string}/plan`>;
type Task = AnswerOf<`/projects/${string}/tasks`>["items"][number];
type TaskIn = BodyOf<`/projects/${string}/tasks`, "post">;
type StageKey = NonNullable<BodyOf<`/projects/${string}/plan`, "put">["stages"]>[number];
type StageIn = BodyOf<`/projects/${string}/plan/stages/${string}`, "patch">;
type Meeting = AnswerOf<`/projects/${string}/meetings`>["items"][number];
type Dated = Shape<"StageRow"> & { start_date: string; end_date: string };

const STAGE = [
  { value: "not_started", label: "Not started" },
  { value: "in_progress", label: "In progress" },
  { value: "done", label: "Done" },
  { value: "skipped", label: "Not needed" },
];
const TASK = [
  { value: "todo", label: "To do" },
  { value: "in_progress", label: "In progress" },
  { value: "done", label: "Done" },
];
const KEYS: StageKey[] = [
  "topic",
  "proposal",
  "literature",
  "methodology",
  "collection",
  "analysis",
  "results",
  "writing",
  "publication",
  "viva",
  "submission",
];
const NAMES: Record<string, string> = {
  topic: "Topic discovery",
  proposal: "Research proposal",
  literature: "Literature review",
  methodology: "Methodology",
  collection: "Data collection",
  analysis: "Data analysis",
  results: "Results",
  writing: "Thesis writing",
  publication: "Publication",
  viva: "Viva preparation",
  submission: "Thesis submission",
};
const at = (d: string) => new Date(`${d}T00:00:00Z`).getTime();
const iso = (y: number) => {
  const d = new Date();
  d.setFullYear(d.getFullYear() + y);
  return d.toISOString().slice(0, 10);
};
const BAR: Record<string, string> = {
  done: "bg-success",
  in_progress: "bg-primary",
  not_started: "bg-muted-foreground/45",
  skipped: "bg-muted",
};

/** Stages against time. Every bar carries its name and dates in the list below, so colour is only a help. */
function Timeline({ d, onPick }: { d: PlanData; onPick?: (s: Shape<"StageRow">) => void }) {
  const dated = d.stages.filter((s): s is Dated => !!s.start_date && !!s.end_date);
  const marks = d.milestones.filter((m): m is typeof m & { due_date: string } => !!m.due_date);
  const points = [
    ...(d.plan ? [d.plan.start_date, d.plan.end_date] : []),
    ...dated.flatMap((s) => [s.start_date, s.end_date]),
    ...marks.map((m) => m.due_date),
  ].map(at);
  const a = Math.min(...points),
    b = Math.max(...points),
    pos = (x: string) => ((at(x) - a) / (b - a || 1)) * 100;
  const years: number[] = [];
  for (let y = new Date(a).getUTCFullYear() + 1; Date.UTC(y, 0, 1) <= b; y++) years.push(y);
  const today = pos(d.today);
  return (
    <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Timeline">
      <div className="min-w-[40rem] pr-2 pb-1">
        <div className="grid grid-cols-[10rem_1fr] gap-x-3">
          <span />
          <div className="relative h-6 text-xs text-muted-foreground">
            {years.map((y) => (
              <span key={y} className="absolute -translate-x-1/2" style={{ left: `${pos(`${y}-01-01`)}%` }}>
                {y}
              </span>
            ))}
          </div>
        </div>
        <div className="relative">
          <div className="pointer-events-none absolute inset-y-0 right-0 left-[10.75rem]">
            {years.map((y) => (
              <span key={y} className="absolute inset-y-0 w-px bg-border" style={{ left: `${pos(`${y}-01-01`)}%` }} />
            ))}
            {today >= 0 && today <= 100 && (
              <span className="absolute inset-y-0 z-10 w-0.5 bg-gold" style={{ left: `${today}%` }}>
                <span className="sr-only">Today</span>
              </span>
            )}
          </div>
          <ul>
            {dated.map((s) => {
              const name = `${s.title}: ${date(s.start_date)} to ${date(s.end_date)}, ${STAGE.find((x) => x.value === s.status)?.label.toLowerCase()}`;
              const bar = <span className={cn("block h-4 rounded-sm", BAR[s.status])} />;
              return (
                <li key={s.id} className="grid grid-cols-[10rem_1fr] items-center gap-x-3 py-1.5 text-sm">
                  <span
                    className={cn("truncate", s.status === "skipped" && "text-muted-foreground line-through")}
                    title={s.title}
                  >
                    {s.title}
                  </span>
                  <span className="relative h-4">
                    {onPick ? (
                      <button
                        type="button"
                        aria-label={`Change ${name}`}
                        title={name}
                        onClick={() => onPick(s)}
                        className="absolute min-w-1 rounded-sm outline-none focus-visible:ring-[3px] focus-visible:ring-ring/60"
                        style={{ left: `${pos(s.start_date)}%`, width: `${pos(s.end_date) - pos(s.start_date)}%` }}
                      >
                        {bar}
                      </button>
                    ) : (
                      <span
                        role="img"
                        aria-label={name}
                        title={name}
                        className="absolute min-w-1"
                        style={{ left: `${pos(s.start_date)}%`, width: `${pos(s.end_date) - pos(s.start_date)}%` }}
                      >
                        {bar}
                      </span>
                    )}
                  </span>
                </li>
              );
            })}
            {!!marks.length && (
              <li className="grid grid-cols-[10rem_1fr] items-center gap-x-3 py-1.5 text-sm">
                <span>Milestones</span>
                <span className="relative h-4">
                  {marks.map((m) => (
                    <span
                      key={m.id}
                      role="img"
                      aria-label={`${m.title}, ${date(m.due_date)}`}
                      title={`${m.title}, ${date(m.due_date)}`}
                      className="absolute top-0.5 size-3 -translate-x-1/2 rotate-45 border border-card bg-gold"
                      style={{ left: `${pos(m.due_date)}%` }}
                    />
                  ))}
                </span>
              </li>
            )}
          </ul>
        </div>
        <p className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
          {STAGE.slice(0, 3).map((s) => (
            <span key={s.value} className="flex items-center gap-1.5">
              <span className={cn("size-2.5 rounded-sm", BAR[s.value])} />
              {s.label}
            </span>
          ))}
          <span className="flex items-center gap-1.5">
            <span className="h-3 w-0.5 bg-gold" />
            Today, {date(d.today)}
          </span>
        </p>
      </div>
    </div>
  );
}

function PlanForm({ id, d, onDone }: { id: string; d: PlanData; onDone: (d: PlanData) => void }) {
  const [f, setF] = useState({
    start_date: d.plan?.start_date ?? iso(0),
    end_date: d.plan?.end_date ?? iso(3),
    stages: (d.stages.length ? d.stages.map((s) => s.key).filter((k: string) => k !== "custom") : KEYS) as StageKey[],
  });
  const run = useAction(async () => onDone(await api.put(`/projects/${id}/plan`, f)));
  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        run.run();
      }}
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Start">
          <Input
            type="date"
            required
            value={f.start_date}
            onChange={(e) => setF({ ...f, start_date: e.target.value })}
          />
        </Field>
        <Field label="Planned submission">
          <Input type="date" required value={f.end_date} onChange={(e) => setF({ ...f, end_date: e.target.value })} />
        </Field>
      </div>
      <fieldset>
        <legend className="mb-2 text-sm font-medium">Stages</legend>
        <div className="grid gap-2 sm:grid-cols-2">
          {KEYS.map((k) => (
            <Check
              key={k}
              label={NAMES[k]}
              checked={f.stages.includes(k)}
              onChange={(e) =>
                setF({ ...f, stages: e.target.checked ? [...f.stages, k] : f.stages.filter((x) => x !== k) })
              }
            />
          ))}
        </div>
      </fieldset>
      <p className="text-sm text-muted-foreground">
        The time is shared out over the stages as a first draft. These are not your university&apos;s rules, so check
        each date and change it.
        {d.plan ? " Dates of these stages are replaced; what you finished and wrote stays." : ""}
      </p>
      <ErrorNote error={run.error} />
      <Button type="submit" disabled={!f.stages.length} pending={run.pending}>
        {d.plan ? "Share the time out again" : "Make the plan"}
      </Button>
    </form>
  );
}

const blankTask = {
  title: "",
  description: "",
  status: "todo",
  priority: "normal",
  due_date: "",
  assignee_id: "",
  stage_id: "",
};
type TaskForm = typeof blankTask & { id?: string };
function Tasks({ id, d, onChange }: { id: string; d: PlanData; onChange: () => void }) {
  const base = `/projects/${id}/tasks` as const,
    [show, setShow] = useState("open"),
    q = useApi(
      `${base}?limit=100&${show === "mine" ? "status=open&mine=true" : show === "all" ? "" : `status=${show}`}`,
    ),
    [f, setF] = useState<TaskForm | null>(null),
    edit = d.access !== "viewer";
  const again = () => {
    q.reload();
    onChange();
  };
  const save = useAction(async () => {
    if (!f) return;
    const b = {
      title: f.title,
      description: f.description,
      status: f.status as TaskIn["status"],
      priority: f.priority as TaskIn["priority"],
      due_date: f.due_date || null,
      assignee_id: f.assignee_id || null,
      stage_id: f.stage_id || null,
    };
    if (f.id) await api.patch(`${base}/${f.id}`, b);
    else await api.post(base, b);
    setF(null);
    again();
  });
  const move = useAction(async (t: Task, status: TaskIn["status"]) => {
    await api.patch(`${base}/${t.id}`, { status });
    again();
  });
  return (
    <Card
      title="Tasks"
      actions={
        <>
          <Select
            aria-label="Show"
            className="w-36"
            options={[
              { value: "open", label: "Open" },
              { value: "mine", label: "Given to me" },
              { value: "done", label: "Done" },
              { value: "all", label: "All" },
            ]}
            value={show}
            onChange={(e) => setShow(e.target.value)}
          />
          {edit && (
            <Button
              icon={Plus}
              onClick={() => {
                save.setError(null);
                setF({ ...blankTask });
              }}
            >
              Add task
            </Button>
          )}
        </>
      }
    >
      <ErrorNote error={move.error} />
      <Load q={q} empty={<Empty title="No tasks here" />}>
        {(x) => (
          <ul className="-my-3 divide-y divide-border">
            {items(x).map((t) => {
              const late = t.due_date && t.status !== "done" && t.due_date < d.today;
              return (
                <li key={t.id} className="flex flex-wrap items-start gap-3 py-3">
                  <div className="min-w-48 flex-1">
                    <p className="flex flex-wrap items-center gap-2 font-medium">
                      {t.title}
                      {t.priority === "high" && <Badge tone="warn">High priority</Badge>}
                      {late && <Badge tone="bad">Overdue</Badge>}
                    </p>
                    {t.description && (
                      <p className="mt-1 text-sm whitespace-pre-wrap text-muted-foreground">{t.description}</p>
                    )}
                    <p className="mt-1 text-sm text-muted-foreground">
                      {[
                        t.assignee ? `For ${t.assignee}` : "Not given to anyone",
                        t.due_date && `due ${date(t.due_date)}`,
                        d.stages.find((s) => s.id === t.stage_id)?.title,
                      ]
                        .filter(Boolean)
                        .join(", ")}
                    </p>
                  </div>
                  <Select
                    aria-label={`Status of ${t.title}`}
                    className="w-36"
                    options={TASK}
                    value={t.status}
                    onChange={(e) => move.run(t, e.target.value as TaskIn["status"])}
                  />
                  {edit && (
                    <span className="flex">
                      <IconButton
                        label={`Edit ${t.title}`}
                        icon={Pencil}
                        onClick={() => {
                          save.setError(null);
                          setF({
                            ...t,
                            due_date: t.due_date ?? "",
                            assignee_id: t.assignee_id ?? "",
                            stage_id: t.stage_id ?? "",
                          });
                        }}
                      />
                      {d.access === "owner" && (
                        <Confirm
                          iconOnly
                          icon={Trash2}
                          label={`Delete ${t.title}`}
                          title="Delete this task?"
                          body={t.title}
                          confirmLabel="Delete"
                          onConfirm={async () => {
                            await api.del(`${base}/${t.id}`);
                            again();
                          }}
                        />
                      )}
                    </span>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </Load>
      <Modal open={!!f} onClose={() => setF(null)} title={f?.id ? "Edit task" : "Add a task"}>
        {f && (
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              save.run();
            }}
          >
            <Field label="Task">
              <Input required maxLength={300} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} />
            </Field>
            <Field label="Details">
              <Textarea rows={3} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} />
            </Field>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Who">
                <Select
                  placeholder="Nobody yet"
                  options={d.people.map((p) => ({ value: p.id, label: p.name }))}
                  value={f.assignee_id}
                  onChange={(e) => setF({ ...f, assignee_id: e.target.value })}
                />
              </Field>
              <Field label="Due">
                <Input type="date" value={f.due_date} onChange={(e) => setF({ ...f, due_date: e.target.value })} />
              </Field>
              <Field label="Stage">
                <Select
                  placeholder="No stage"
                  options={d.stages.map((s) => ({ value: s.id, label: s.title }))}
                  value={f.stage_id}
                  onChange={(e) => setF({ ...f, stage_id: e.target.value })}
                />
              </Field>
              <Field label="Priority">
                <Select
                  options={["low", "normal", "high"].map((v) => ({ value: v, label: label(v) }))}
                  value={f.priority}
                  onChange={(e) => setF({ ...f, priority: e.target.value })}
                />
              </Field>
            </div>
            <ErrorNote error={save.error} />
            <div className="flex justify-end">
              <Button type="submit" pending={save.pending}>
                Save
              </Button>
            </div>
          </form>
        )}
      </Modal>
    </Card>
  );
}

type Blank = { at: string; minutes: number | string } & Pick<
  Meeting,
  "title" | "place" | "agenda" | "notes" | "decisions"
>;
const local = (s: string) => {
  const d = new Date(s);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
};
function Meetings({ id, owner, onChange }: { id: string; owner: boolean; onChange: () => void }) {
  const base = `/projects/${id}/meetings` as const,
    q = useApi(`${base}?limit=100`),
    [f, setF] = useState<(Omit<Partial<Meeting>, "minutes"> & Blank) | null>(null),
    again = () => {
      q.reload();
      onChange();
    };
  const save = useAction(async () => {
    if (!f) return;
    const b = {
      title: f.title,
      held_at: new Date(f.at).toISOString(),
      minutes: Number(f.minutes),
      place: f.place,
      agenda: f.agenda,
      notes: f.notes,
      decisions: f.decisions,
    };
    if (f.id) await api.patch(`${base}/${f.id}`, b);
    else await api.post(base, b);
    setF(null);
    again();
  });
  return (
    <Card
      title="Supervisor meetings"
      description="Seen by the researcher and the supervisors, not by the team."
      actions={
        <Button
          size="sm"
          icon={Plus}
          onClick={() => {
            save.setError(null);
            setF({
              title: "Supervision meeting",
              at: "",
              minutes: 60,
              place: "",
              agenda: "",
              notes: "",
              decisions: "",
            });
          }}
        >
          Plan a meeting
        </Button>
      }
    >
      <Load q={q} empty={<Empty title="No meetings yet" />}>
        {(x) => (
          <ul className="-my-4 divide-y divide-border">
            {items(x).map((m) => (
              <li key={m.id} className="space-y-2 py-4 text-sm">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="mr-auto">
                    <span className="font-medium">{m.title}</span>
                    <span className="block text-muted-foreground">
                      {dateTime(m.held_at)}, {m.minutes} minutes{m.place && `, ${m.place}`}
                    </span>
                  </span>
                  <IconButton
                    label={`Edit ${m.title}`}
                    icon={Pencil}
                    onClick={() => {
                      save.setError(null);
                      setF({ ...m, at: local(m.held_at) });
                    }}
                  />
                  {owner && (
                    <Confirm
                      iconOnly
                      icon={Trash2}
                      label={`Delete ${m.title}`}
                      title="Delete this meeting?"
                      body="Its notes and decisions are deleted too."
                      confirmLabel="Delete"
                      onConfirm={async () => {
                        await api.del(`${base}/${m.id}`);
                        again();
                      }}
                    />
                  )}
                </div>
                {(
                  [
                    ["agenda", "Agenda"],
                    ["notes", "Notes"],
                    ["decisions", "Decisions"],
                  ] as const
                ).map(
                  ([k, l]) =>
                    m[k] && (
                      <div key={k}>
                        <p className="font-medium">{l}</p>
                        <p className="whitespace-pre-wrap">{m[k]}</p>
                      </div>
                    ),
                )}
              </li>
            ))}
          </ul>
        )}
      </Load>
      <Modal wide open={!!f} onClose={() => setF(null)} title={f?.id ? "Edit meeting" : "Plan a meeting"}>
        {f && (
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              save.run();
            }}
          >
            <Field label="Title">
              <Input required maxLength={300} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} />
            </Field>
            <div className="grid gap-4 sm:grid-cols-3">
              <Field label="When" hint="In your own time zone">
                <Input
                  type="datetime-local"
                  required
                  value={f.at}
                  onChange={(e) => setF({ ...f, at: e.target.value })}
                />
              </Field>
              <Field label="Minutes">
                <Input
                  type="number"
                  min={5}
                  max={600}
                  required
                  value={f.minutes}
                  onChange={(e) => setF({ ...f, minutes: e.target.value })}
                />
              </Field>
              <Field label="Place or link">
                <Input value={f.place} onChange={(e) => setF({ ...f, place: e.target.value })} />
              </Field>
            </div>
            {(
              [
                ["agenda", "Agenda"],
                ["notes", "Notes"],
                ["decisions", "Decisions"],
              ] as const
            ).map(([k, l]) => (
              <Field key={k} label={l}>
                <Textarea rows={3} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} />
              </Field>
            ))}
            <ErrorNote error={save.error} />
            <div className="flex justify-end">
              <Button type="submit" pending={save.pending}>
                Save
              </Button>
            </div>
          </form>
        )}
      </Modal>
    </Card>
  );
}

type StageForm = Pick<Shape<"StageRow">, "title" | "note" | "status"> & {
  id?: string;
  key?: string;
  start_date?: string | null;
  end_date?: string | null;
};
export default function Plan({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params),
    q = useApi(`/projects/${id}/plan`),
    [tab, setTab] = useState("timeline"),
    [s, setS] = useState<StageForm | null>(null),
    [again, setAgain] = useState(false);
  const save = useAction(async () => {
    if (!s) return;
    const b = {
      title: s.title,
      start_date: s.start_date || null,
      end_date: s.end_date || null,
      note: s.note,
      status: s.status as StageIn["status"],
    };
    if (s.id) await api.patch(`/projects/${id}/plan/stages/${s.id}`, b);
    else
      await api.post(`/projects/${id}/plan/stages`, { title: b.title, start_date: b.start_date, end_date: b.end_date });
    setS(null);
    q.reload();
  });
  const remind = useAction(async (on: boolean) => {
    await api.patch(`/projects/${id}/plan`, { reminders: on });
    q.reload();
  });
  const pick = (x: StageForm) => {
    save.setError(null);
    setS({ ...x, start_date: x.start_date ?? "", end_date: x.end_date ?? "" });
  };
  return (
    <Load page={{ href: "/planner", label: "PhD Journey Planner" }} q={q}>
      {(d) => {
        const owner = d.access === "owner",
          met = owner || isReviewer(d.access),
          p = d.progress;
        return (
          <>
            <PageHeader
              back={{ href: "/planner", label: "PhD Journey Planner" }}
              title={d.project.title}
              description={d.plan ? `${date(d.plan.start_date)} to ${date(d.plan.end_date)}` : undefined}
              actions={
                owner &&
                d.plan && (
                  <>
                    <Button variant="outline" onClick={() => setAgain(true)}>
                      Change dates
                    </Button>
                    <Confirm
                      size="md"
                      label="Remove timeline"
                      title="Remove the timeline?"
                      body="The stages are deleted. Tasks, milestones and meetings stay."
                      confirmLabel="Remove"
                      onConfirm={async () => {
                        await api.del(`/projects/${id}/plan`);
                        q.reload();
                      }}
                    />
                  </>
                )
              }
            />
            <Tabs
              tabs={[
                { id: "timeline", label: "Timeline" },
                { id: "tasks", label: "Tasks" },
                ...(met ? [{ id: "meetings", label: "Meetings" }] : []),
                { id: "history", label: "History" },
              ]}
              value={tab}
              onChange={setTab}
            />
            {tab === "timeline" &&
              (!d.plan ? (
                owner ? (
                  <Card title="Make your plan" className="max-w-2xl">
                    <PlanForm id={id} d={d} onDone={q.setData} />
                  </Card>
                ) : (
                  <Card>
                    <Empty icon={CalendarRange} title="No timeline yet">
                      The researcher has not made one.
                    </Empty>
                  </Card>
                )
              ) : (
                <div className="space-y-6">
                  <div className="grid grid-cols-2 gap-3 sm:gap-4 sm:grid-cols-3">
                    <Stat
                      label="Stages done"
                      value={`${p.done} of ${p.stages}`}
                      hint={
                        <span className="mt-2 block">
                          <Meter value={p.done} max={p.stages || 1} label="Stages done" />
                        </span>
                      }
                    />
                    <Stat
                      label="Now"
                      value={<span className="text-lg">{p.current?.title ?? "Finished"}</span>}
                      hint={p.current?.end_date && `Planned until ${date(p.current.end_date)}`}
                    />
                    <Stat
                      label="Behind the plan"
                      value={p.late.length}
                      hint={p.late.map((x) => x.title).join(", ") || "No stage is late."}
                    />
                  </div>
                  <Card title="Timeline">
                    <Timeline d={d} onPick={owner ? pick : undefined} />
                  </Card>
                  <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
                    <Card
                      title="Stages"
                      actions={
                        owner && (
                          <Button
                            size="sm"
                            variant="outline"
                            icon={Plus}
                            onClick={() => pick({ title: "", note: "", status: "not_started" })}
                          >
                            Add your own
                          </Button>
                        )
                      }
                    >
                      <ul className="-my-3 divide-y divide-border">
                        {d.stages.map((x) => (
                          <li key={x.id} className="flex items-start gap-3 py-3 text-sm">
                            <div className="min-w-0 flex-1">
                              <p className="font-medium">{x.title}</p>
                              <p className="text-muted-foreground">
                                {x.start_date || x.end_date
                                  ? `${date(x.start_date)} to ${date(x.end_date)}`
                                  : "No dates"}
                              </p>
                              {x.note && <p className="mt-1 whitespace-pre-wrap">{x.note}</p>}
                            </div>
                            <Badge
                              tone={x.status === "done" ? "good" : x.status === "in_progress" ? "info" : "neutral"}
                            >
                              {STAGE.find((o) => o.value === x.status)?.label}
                            </Badge>
                            {owner && <IconButton label={`Change ${x.title}`} icon={Pencil} onClick={() => pick(x)} />}
                          </li>
                        ))}
                      </ul>
                    </Card>
                    <div className="space-y-6">
                      <Card title="Close or overdue">
                        {d.due.length ? (
                          <DueList rows={d.due} today={d.today} />
                        ) : (
                          <p className="text-sm text-muted-foreground">Nothing in the next 30 days.</p>
                        )}
                      </Card>
                      {owner && (
                        <Card title="Reminders">
                          <Check
                            label={`Email me ${d.plan.remind_days.length ? `${d.plan.remind_days.join(" and ")} days before, and on the day itself` : "on the day itself"}.`}
                            checked={d.plan.reminders}
                            disabled={remind.pending}
                            onChange={(e) => remind.run(e.target.checked)}
                          />
                          <ErrorNote error={remind.error} />
                        </Card>
                      )}
                    </div>
                  </div>
                </div>
              ))}
            {tab === "tasks" && <Tasks id={id} d={d} onChange={q.reload} />}
            {tab === "meetings" && met && <Meetings id={id} owner={owner} onChange={q.reload} />}
            {tab === "history" && <History project={id} owner={owner} />}
            <Modal open={again} onClose={() => setAgain(false)} title="Change the dates">
              <PlanForm
                id={id}
                d={d}
                onDone={(x) => {
                  q.setData(x);
                  setAgain(false);
                }}
              />
            </Modal>
            <Modal open={!!s} onClose={() => setS(null)} title={s?.id ? "Change stage" : "Add a stage"}>
              {s && (
                <form
                  className="space-y-4"
                  onSubmit={(e) => {
                    e.preventDefault();
                    save.run();
                  }}
                >
                  <Field label="Name">
                    <Input
                      required
                      maxLength={200}
                      value={s.title}
                      onChange={(e) => setS({ ...s, title: e.target.value })}
                    />
                  </Field>
                  <div className="grid gap-4 sm:grid-cols-2">
                    <Field label="Start">
                      <Input
                        type="date"
                        value={s.start_date ?? ""}
                        onChange={(e) => setS({ ...s, start_date: e.target.value })}
                      />
                    </Field>
                    <Field label="End">
                      <Input
                        type="date"
                        value={s.end_date ?? ""}
                        onChange={(e) => setS({ ...s, end_date: e.target.value })}
                      />
                    </Field>
                  </div>
                  {s.id && (
                    <>
                      <Field label="Progress">
                        <Select
                          options={STAGE}
                          value={s.status}
                          onChange={(e) => setS({ ...s, status: e.target.value })}
                        />
                      </Field>
                      <Field label="Notes">
                        <Textarea rows={3} value={s.note} onChange={(e) => setS({ ...s, note: e.target.value })} />
                      </Field>
                    </>
                  )}
                  <ErrorNote error={save.error} />
                  <div className="flex justify-between gap-2">
                    {s.id ? (
                      <Confirm
                        label="Delete stage"
                        title="Delete this stage?"
                        body="Tasks of this stage stay."
                        onConfirm={async () => {
                          await api.del(`/projects/${id}/plan/stages/${s.id}`);
                          setS(null);
                          q.reload();
                        }}
                      />
                    ) : (
                      <span />
                    )}
                    <Button type="submit" pending={save.pending}>
                      Save
                    </Button>
                  </div>
                </form>
              )}
            </Modal>
          </>
        );
      }}
    </Load>
  );
}
