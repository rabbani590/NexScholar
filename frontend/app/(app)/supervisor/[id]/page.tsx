"use client";
import { use, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { CalendarRange, FolderKanban, PenLine } from "lucide-react";
import { api, type BodyOf, type Shape, useAction, useApi } from "@/components/app/client";
import {
  Badge,
  Button,
  Card,
  Confirm,
  Empty,
  ErrorNote,
  Field,
  LinkButton,
  Load,
  PageHeader,
  Select,
  Status,
  Textarea,
} from "@/components/app/kit";
import { Reports, Submissions } from "@/components/app/together";
import { Result } from "@/components/app/result";
import { Markdown } from "@/components/app/markdown";
import { date, dateTime, label, num, toLines } from "@/components/app/format";

type FeedbackIn = BodyOf<`/supervisor/projects/${string}/feedback`, "post">;

export default function Student({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const router = useRouter();
  const q = useApi(`/supervisor/projects/${id}`);
  const [f, setF] = useState({ area: "general", kind: "feedback", body: "" }),
    [cites, setCites] = useState<Shape<"ThesisCheck"> | null>(null);
  const send = useAction(async () => {
    await api.post(`/supervisor/projects/${id}/feedback`, {
      ...f,
      area: f.area as FeedbackIn["area"],
      kind: f.kind as FeedbackIn["kind"],
    });
    setF({ ...f, body: "" });
    q.reload();
  });
  const check = useAction(async () => setCites(await api.get(`/projects/${id}/thesis/check`)));
  return (
    <Load page={{ href: "/supervisor", label: "Supervisor Collaboration" }} q={q}>
      {(p) => (
        <>
          <PageHeader
            back={{ href: "/supervisor", label: "Supervisor Collaboration" }}
            title={p.title}
            description={[p.student_name, p.domain].filter(Boolean).join(" · ")}
            actions={
              <>
                <Confirm
                  size="md"
                  variant="outline"
                  label="Leave"
                  title="Give up access to this project?"
                  body="You will no longer see it. The student would have to invite you again."
                  onConfirm={async () => {
                    await api.del(`/supervisor/projects/${id}`);
                    router.push("/supervisor");
                  }}
                />
                <LinkButton href={`/thesis/${id}`} icon={PenLine}>
                  Review chapters
                </LinkButton>
                <LinkButton href={`/projects/${id}`} variant="outline" icon={FolderKanban}>
                  Whole project
                </LinkButton>
                <LinkButton href={`/planner/${id}`} variant="outline" icon={CalendarRange}>
                  Plan and meetings
                </LinkButton>
              </>
            }
          />
          <div className="grid gap-6 lg:grid-cols-3">
            <div className="space-y-6 lg:col-span-2">
              <Card title="Chapters">
                {!p.chapters.length ? (
                  <Empty title="No chapters yet" />
                ) : (
                  <ul className="-my-3 divide-y divide-border">
                    {p.chapters.map((x) => (
                      <li key={x.id} className="flex items-center justify-between gap-3 py-3">
                        <Link href={`/thesis/${id}`} className="hover:text-link">
                          {x.title}
                        </Link>
                        <span className="flex items-center gap-3 text-sm text-muted-foreground">
                          {num(x.word_count)} words
                          <Status value={x.status} />
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
              <Submissions project={id} />
              <Reports project={id} access={p.access} />
              <Card title="Methodology">
                {p.methodology ? (
                  <Markdown text={p.methodology} />
                ) : (
                  <p className="text-sm text-muted-foreground">The student has not described the methodology yet.</p>
                )}
                {toLines(p.questions) && (
                  <div className="mt-5">
                    <h3 className="mb-2 text-sm font-semibold">Research questions</h3>
                    <Result data={p.questions} />
                  </div>
                )}
              </Card>
              <Card
                title="Citation and consistency check"
                actions={
                  <Button size="sm" variant="outline" pending={check.pending} onClick={() => check.run()}>
                    Run check
                  </Button>
                }
              >
                <ErrorNote error={check.error} />
                {cites ? (
                  <Result data={cites} />
                ) : (
                  <p className="text-sm text-muted-foreground">
                    Compares in-text citations, numbering and objectives across the chapters.
                  </p>
                )}
              </Card>
            </div>
            <div className="space-y-6">
              <Card title="Give feedback">
                <form
                  className="space-y-4"
                  onSubmit={(e) => {
                    e.preventDefault();
                    send.run();
                  }}
                >
                  <Field label="About">
                    <Select
                      options={["general", "methodology", "citations", "milestones"].map((v) => ({
                        value: v,
                        label: label(v),
                      }))}
                      value={f.area}
                      onChange={(e) => setF({ ...f, area: e.target.value })}
                    />
                  </Field>
                  <Field label="Type">
                    <Select
                      options={[
                        { value: "feedback", label: "Feedback" },
                        { value: "revision_request", label: "Request a revision" },
                      ]}
                      value={f.kind}
                      onChange={(e) => setF({ ...f, kind: e.target.value })}
                    />
                  </Field>
                  <Field label="Message">
                    <Textarea required rows={5} value={f.body} onChange={(e) => setF({ ...f, body: e.target.value })} />
                  </Field>
                  <ErrorNote error={send.error} />
                  <Button type="submit" className="w-full" pending={send.pending}>
                    Send to student
                  </Button>
                </form>
              </Card>
              <Card title="Milestones">
                {!p.milestones.length ? (
                  <p className="text-sm text-muted-foreground">None set.</p>
                ) : (
                  <ul className="-my-3 divide-y divide-border">
                    {p.milestones.map((x) => (
                      <li key={x.id} className="flex items-start justify-between gap-3 py-3 text-sm">
                        <span>
                          {x.title}
                          {x.due_date && <span className="block text-muted-foreground">Due {date(x.due_date)}</span>}
                        </span>
                        <Status value={x.status} />
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
              <Card title="Feedback so far">
                {!p.feedback.length ? (
                  <p className="text-sm text-muted-foreground">Nothing sent yet.</p>
                ) : (
                  <ul className="-my-3 divide-y divide-border">
                    {p.feedback.map((c) => (
                      <li key={c.id} className="py-3 text-sm">
                        <p className="flex flex-wrap items-center gap-2">
                          <strong>{c.author_name}</strong>
                          <Badge>{label(c.area)}</Badge>
                          {c.resolved && <Badge tone="good">Resolved</Badge>}
                        </p>
                        <p className="mt-1 whitespace-pre-wrap">{c.body}</p>
                        <p className="mt-1 text-xs text-muted-foreground">{dateTime(c.created_at)}</p>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
            </div>
          </div>
        </>
      )}
    </Load>
  );
}
