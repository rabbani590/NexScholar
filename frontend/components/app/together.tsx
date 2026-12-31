"use client";
import { useState } from "react";
import { Eye, Plus } from "lucide-react";
import { api, type BodyOf, items, useAction, useApi } from "./client";
import {
  Badge,
  Button,
  Card,
  Confirm,
  Empty,
  ErrorNote,
  Field,
  Input,
  Load,
  Modal,
  Pager,
  Status,
  Textarea,
} from "./kit";
import { Markdown } from "./markdown";
import { date, dateTime, label, num } from "./format";

/** What supervision, the planner and teams share: history, chapter submissions and progress reports. */

export const ACCESS: Record<string, string> = {
  owner: "Owner",
  supervisor: "Supervisor",
  co_supervisor: "Co-supervisor",
  editor: "Editor",
  viewer: "Viewer",
};
export const isReviewer = (access: string) => access === "supervisor" || access === "co_supervisor";
const DID: Record<string, string> = {
  viewed: "looked at",
  "chapter.saved": "saved a version of",
  "chapter.submitted": "sent for review:",
  "chapter.withdrawn": "withdrew from review:",
  "chapter.approved": "approved",
  "chapter.revision_requested": "asked for a revision of",
  "chapter.comment": "commented on",
  "chapter.restored": "restored",
  "member.invited": "invited someone as",
  "member.joined": "joined as",
  "member.left": "left the team",
  "member.removed": "removed a team member",
  "member.role": "changed a member's role to",
  "supervisor.invited": "invited a",
  "supervisor.accepted": "accepted as",
  "supervisor.declined": "declined as",
  "supervisor.revoked": "removed the access of a",
  "supervisor.left": "gave up supervision",
  "task.created": "added the task",
  "task.done": "finished the task",
  "task.in_progress": "started the task",
  "task.todo": "reopened the task",
  "task.deleted": "deleted the task",
  "stage.done": "finished the stage",
  "stage.in_progress": "started the stage",
  "stage.not_started": "reset the stage",
  "stage.skipped": "skipped the stage",
  "plan.set": "set the timeline:",
  "plan.removed": "removed the timeline",
  "meeting.planned": "planned the meeting",
  "discussion.opened": "opened a discussion",
  "discussion.reply": "replied in a discussion",
  "file.shared": "shared",
  "file.version": "added",
  "file.removed": "took out of the library:",
  "evidence.added": "added to the evidence record:",
  "evidence.changed": "changed the claim",
  "evidence.deleted": "deleted the claim",
  "evidence.judged": "judged the evidence of",
  "repro.added": "recorded",
  "repro.deleted": "deleted the record of",
  "proposal.created": "started the proposal",
  "feedback.feedback": "gave feedback on:",
  "feedback.revision_request": "asked for a revision of:",
  "report.submitted": "sent the progress report for",
  "report.answered": "answered the progress report for",
};
const what = (kind: string) =>
  DID[kind] ??
  label(kind.replace(".", " "))
    .toLowerCase()
    .replace(
      /^(\w+) (created|updated|deleted|done)$/,
      (_, noun, verb) => `${verb === "created" ? "added" : verb === "done" ? "finished" : verb} the ${noun}`,
    );

export function History({ project, owner }: { project: string; owner: boolean }) {
  const [offset, setOffset] = useState(0),
    [views, setViews] = useState(false),
    q = useApi(`/projects/${project}/activity?limit=25&offset=${offset}${views ? "&kind=viewed" : ""}`);
  return (
    <Card
      flush
      title="Activity history"
      description={
        owner ? "Everything that others did in this project, and who opened it." : "What happened in this project."
      }
      actions={
        owner && (
          <Button
            size="sm"
            variant="outline"
            icon={Eye}
            aria-pressed={views}
            onClick={() => {
              setViews(!views);
              setOffset(0);
            }}
          >
            {views ? "Show everything" : "Only who opened it"}
          </Button>
        )
      }
    >
      <Load q={q} empty={<Empty title="Nothing recorded yet" />}>
        {(d) => (
          <>
            <ul className="divide-y divide-border border-t border-border">
              {items(d).map((a) => (
                <li key={a.id} className="flex flex-wrap justify-between gap-x-4 px-5 py-3 text-sm">
                  <span>
                    <strong className="font-medium">{a.actor_name}</strong> {what(a.kind)}{" "}
                    {a.text && <span>{a.text}</span>}
                    {a.words ? (
                      <span className="text-muted-foreground">
                        {" "}
                        ({a.words > 0 ? "+" : ""}
                        {num(a.words)} words)
                      </span>
                    ) : (
                      ""
                    )}
                  </span>
                  <span className="text-muted-foreground">{dateTime(a.created_at)}</span>
                </li>
              ))}
            </ul>
            <Pager total={d.total} limit={25} offset={offset} onChange={setOffset} />
          </>
        )}
      </Load>
    </Card>
  );
}

export function Submissions({ project }: { project: string }) {
  const q = useApi(`/projects/${project}/submissions?limit=100`),
    [open, setOpen] = useState<string | null>(null),
    text = useApi(open ? `/projects/${project}/submissions/${open}` : null);
  return (
    <Card title="Chapter submissions" description="Each one keeps the text exactly as it was sent.">
      <Load
        q={q}
        empty={
          <Empty title="Nothing submitted yet">Open a chapter in the Thesis Studio and choose Send for review.</Empty>
        }
      >
        {(d) => (
          <ul className="-my-4 divide-y divide-border">
            {items(d).map((s) => (
              <li key={s.id} className="py-4 text-sm">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="mr-auto font-medium">{s.title}</span>
                  <Status value={s.status} />
                </div>
                <p className="mt-1 text-muted-foreground">
                  Sent {dateTime(s.created_at)}, {num(s.word_count)} words
                  {s.decided_by_name &&
                    `. ${s.status === "approved" ? "Approved" : "Answered"} by ${s.decided_by_name}, ${date(s.decided_at)}`}
                </p>
                {s.note && <p className="mt-2 whitespace-pre-wrap">{s.note}</p>}
                {s.decision_note && (
                  <blockquote className="mt-2 border-l-2 border-border pl-3 whitespace-pre-wrap">
                    {s.decision_note}
                  </blockquote>
                )}
                <Button size="sm" variant="ghost" className="mt-1 -ml-3" onClick={() => setOpen(s.id)}>
                  Read the submitted text
                </Button>
              </li>
            ))}
          </ul>
        )}
      </Load>
      <Modal wide open={!!open} onClose={() => setOpen(null)} title={text.data?.title ?? "Submitted text"}>
        <Load q={text}>
          {(t) => (
            <div className="max-h-[65dvh] overflow-y-auto" tabIndex={0} role="region" aria-label="Submitted text">
              <Markdown text={t.content} />
            </div>
          )}
        </Load>
      </Modal>
    </Card>
  );
}

const PARTS = [
  ["done", "What I did"],
  ["problems", "What stands in the way"],
  ["next_steps", "What comes next"],
  ["questions", "Questions for my supervisors"],
] as const;
const day = (n = 0) => {
  const d = new Date();
  d.setDate(d.getDate() + n);
  return d.toISOString().slice(0, 10);
};
type ReportForm = BodyOf<`/projects/${string}/progress-reports`, "post"> & { id?: string };
export function Reports({ project, access }: { project: string; access: string }) {
  const owner = access === "owner",
    base = `/projects/${project}/progress-reports` as const,
    q = useApi(`${base}?limit=50`),
    [f, setF] = useState<ReportForm | null>(null),
    [answer, setAnswer] = useState<{ id: string; body: string } | null>(null);
  const save = useAction(async (send: boolean) => {
    if (!f) return;
    const { period_start, period_end, done, problems, next_steps, questions } = f;
    const body = { period_start, period_end, done, problems, next_steps, questions };
    const r = f.id ? await api.patch(`${base}/${f.id}`, body) : await api.post(base, body);
    if (send) {
      setF({ ...f, id: r.id });
      await api.post(`${base}/${r.id}/submit`);
    }
    setF(null);
    q.reload();
  });
  const reply = useAction(async () => {
    await api.post(`/supervisor/projects/${project}/progress-reports/${answer!.id}/respond`, { body: answer!.body });
    setAnswer(null);
    q.reload();
  });
  return (
    <Card
      title="Progress reports"
      description={owner ? "Only a report that you send is seen by your supervisors." : "Reports the student sent you."}
      actions={
        owner && (
          <Button
            size="sm"
            icon={Plus}
            onClick={() => {
              save.setError(null);
              setF({
                period_start: day(-30),
                period_end: day(),
                done: "",
                problems: "",
                next_steps: "",
                questions: "",
              });
            }}
          >
            Write a report
          </Button>
        )
      }
    >
      <Load q={q} empty={<Empty title="No reports yet" />}>
        {(d) => (
          <ul className="-my-4 divide-y divide-border">
            {items(d).map((r) => (
              <li key={r.id} className="space-y-3 py-4 text-sm">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="mr-auto font-medium">
                    {date(r.period_start)} to {date(r.period_end)}
                  </span>
                  {r.status === "draft" ? (
                    <>
                      <Badge tone="warn">Draft</Badge>
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => {
                          save.setError(null);
                          setF(r);
                        }}
                      >
                        Continue
                      </Button>
                      <Confirm
                        label="Delete"
                        title="Delete this draft?"
                        body="It was not sent to anyone."
                        onConfirm={async () => {
                          await api.del(`${base}/${r.id}`);
                          q.reload();
                        }}
                      />
                    </>
                  ) : (
                    <span className="text-muted-foreground">Sent {date(r.submitted_at)}</span>
                  )}
                </div>
                {PARTS.map(
                  ([k, l]) =>
                    r[k] && (
                      <div key={k}>
                        <p className="font-medium">{l}</p>
                        <p className="whitespace-pre-wrap">{r[k]}</p>
                      </div>
                    ),
                )}
                {r.figures && (
                  <p className="text-muted-foreground">
                    When it was sent: {num(r.figures.word_count)} words, {r.figures.chapters_approved} of{" "}
                    {r.figures.chapters_total} chapters approved, {r.figures.milestones_done} of{" "}
                    {r.figures.milestones_total} milestones done
                    {r.figures.milestones_overdue ? `, ${r.figures.milestones_overdue} overdue` : ""}.
                  </p>
                )}
                {r.response && (
                  <blockquote className="border-l-2 border-primary pl-3">
                    <p className="font-medium">
                      {r.responded_by_name}, {date(r.responded_at)}
                    </p>
                    <p className="whitespace-pre-wrap">{r.response}</p>
                  </blockquote>
                )}
                {!owner && (
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      reply.setError(null);
                      setAnswer({ id: r.id, body: r.response });
                    }}
                  >
                    {r.response ? "Change your answer" : "Answer"}
                  </Button>
                )}
              </li>
            ))}
          </ul>
        )}
      </Load>
      <Modal wide open={!!f} onClose={() => setF(null)} title="Progress report">
        {f && (
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              save.run(false);
            }}
          >
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="From">
                <Input
                  type="date"
                  required
                  value={f.period_start}
                  onChange={(e) => setF({ ...f, period_start: e.target.value })}
                />
              </Field>
              <Field label="To">
                <Input
                  type="date"
                  required
                  value={f.period_end}
                  onChange={(e) => setF({ ...f, period_end: e.target.value })}
                />
              </Field>
            </div>
            {PARTS.map(([k, l]) => (
              <Field key={k} label={l}>
                <Textarea rows={3} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} />
              </Field>
            ))}
            <p className="text-sm text-muted-foreground">
              Your chapter and milestone figures are added when you send it. A report that was sent cannot be changed.
            </p>
            <ErrorNote error={save.error} />
            <div className="flex justify-end gap-2">
              <Button type="submit" variant="outline" pending={save.pending}>
                Save draft
              </Button>
              <Button pending={save.pending} onClick={() => save.run(true)}>
                Send to my supervisors
              </Button>
            </div>
          </form>
        )}
      </Modal>
      <Modal open={!!answer} onClose={() => setAnswer(null)} title="Answer the report">
        {answer && (
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              reply.run();
            }}
          >
            <Field label="Your answer">
              <Textarea
                required
                rows={6}
                value={answer.body}
                onChange={(e) => setAnswer({ ...answer, body: e.target.value })}
              />
            </Field>
            <ErrorNote error={reply.error} />
            <div className="flex justify-end">
              <Button type="submit" pending={reply.pending}>
                Send
              </Button>
            </div>
          </form>
        )}
      </Modal>
    </Card>
  );
}

const DUE: Record<string, string> = { task: "Task", milestone: "Milestone", stage: "End of stage", meeting: "Meeting" };
type Due = { id: string; kind: string; title: string; date: string; project?: string };
/** Dates that are close or have passed. */
export function DueList({ rows, today }: { rows: Due[]; today?: string }) {
  const now = today ?? day();
  return (
    <ul className="-my-3 divide-y divide-border">
      {rows.map((x) => (
        <li key={x.kind + x.id} className="flex flex-wrap items-center gap-2 py-3 text-sm">
          <span className="min-w-44 flex-1">
            <span className="block font-medium">{x.title}</span>
            <span className="text-muted-foreground">
              {DUE[x.kind]}
              {x.project ? ` in ${x.project}` : ""}
            </span>
          </span>
          {x.date < now ? (
            <Badge tone="bad">Overdue, {date(x.date)}</Badge>
          ) : (
            <Badge tone={x.date === now ? "warn" : "neutral"}>{x.date === now ? "Today" : date(x.date)}</Badge>
          )}
        </li>
      ))}
    </ul>
  );
}
