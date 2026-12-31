"use client";
import type { Shape } from "@/lib/routes";
import { use, useState } from "react";
import { useRouter } from "next/navigation";
import { Mic, Square, Trash2 } from "lucide-react";
import { type AnswerOf, api, useAction, useApi } from "@/components/app/client";
import {
  Badge,
  Button,
  Card,
  Confirm,
  Empty,
  ErrorNote,
  Load,
  Notice,
  PageHeader,
  Textarea,
} from "@/components/app/kit";
import { ExportMenu, JobStatus } from "@/components/app/research";
import { useDictation } from "@/components/app/speech";
import { label } from "@/components/app/format";
import { cn } from "@/lib/utils";

type Viva = AnswerOf<`/viva-sessions/${string}`>;

const TONE = { weak: "bad", developing: "warn", clear: "info", strong: "good" } as Record<
  string,
  "bad" | "warn" | "info" | "good"
>;
const FORMATS = [
  { value: "docx", label: "Word" },
  { value: "pdf", label: "PDF" },
  { value: "md", label: "Markdown" },
];

function Feedback({ f, criteria }: { f: Shape<"Feedback">; criteria: Record<string, string> }) {
  const said = (x: Shape<"Remark">) => (
    <li key={x.text}>
      {x.text}
      {x.quote && <span className="mt-0.5 block text-muted-foreground">You said: “{x.quote}”</span>}
    </li>
  );
  return (
    <div className="space-y-4 text-sm">
      {f.contradicts_thesis && (
        <Notice tone="warn" title="This differs from your thesis">
          {f.contradicts_thesis}
        </Notice>
      )}
      <ul className="divide-y divide-border border-y border-border">
        {Object.entries(f.levels).map(([k, v]) => (
          <li key={k} className="grid gap-1 py-2 sm:grid-cols-[13rem_7rem_1fr]">
            <span className="font-medium">{criteria[k]}</span>
            <span>
              <Badge tone={TONE[v.level]}>{label(v.level)}</Badge>
            </span>
            <span className="text-muted-foreground">{v.why}</span>
          </li>
        ))}
      </ul>
      <div className="grid gap-4 md:grid-cols-3">
        {!!f.good.length && (
          <div>
            <h3 className="font-semibold">Keep</h3>
            <ul className="mt-1 list-disc space-y-1 pl-5">{f.good.map(said)}</ul>
          </div>
        )}
        {!!f.weak.length && (
          <div>
            <h3 className="font-semibold">Weak points</h3>
            <ul className="mt-1 list-disc space-y-1 pl-5">{f.weak.map(said)}</ul>
          </div>
        )}
        {!!f.improve.length && (
          <div>
            <h3 className="font-semibold">Next time</h3>
            <ul className="mt-1 list-disc space-y-1 pl-5">
              {f.improve.map((x: string) => (
                <li key={x}>{x}</li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </div>
  );
}

function Question({
  v,
  q,
  set,
  next,
}: {
  v: Viva;
  q: Shape<"VivaQuestionOut">;
  set: (v: Viva) => void;
  next?: () => void;
}) {
  const [text, setText] = useState<string>(q.feedback ? "" : q.answer),
    [spoken, setSpoken] = useState(false),
    [again, setAgain] = useState(false),
    open = v.status === "active" && (!q.feedback || again);
  const mic = useDictation((t) => {
    setSpoken(true);
    setText((x) => (x ? `${x} ${t}` : t));
  });
  const send = useAction(async () => {
    mic.stop();
    set(await api.post(`/viva-sessions/${v.id}/questions/${q.id}/answer`, { answer: text, spoken }));
    setAgain(false);
    setText("");
  });
  return (
    <Card>
      <div className="space-y-5">
        <div>
          <p className="mb-2 flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
            Question {q.position}
            {q.follows && <Badge tone="gold">Follow-up</Badge>}
            <Badge>{label(q.area)}</Badge>
          </p>
          <h2 className="font-heading text-xl leading-snug font-bold">{q.question}</h2>
          {q.quote && (
            <details className="mt-3 text-sm">
              <summary className="cursor-pointer font-medium">Where this comes from</summary>
              <blockquote className="mt-2 rounded-lg bg-muted px-3 py-2">{q.quote}</blockquote>
              <p className="mt-1 text-muted-foreground">{q.place}</p>
            </details>
          )}
        </div>
        {q.feedback && !again && (
          <>
            <div>
              <h3 className="text-sm font-semibold">Your answer</h3>
              <p className="mt-1 text-sm leading-relaxed whitespace-pre-wrap">{q.answer}</p>
            </div>
            <Feedback f={q.feedback} criteria={v.criteria} />
            {!!q.listens_for.length && (
              <details className="text-sm">
                <summary className="cursor-pointer font-medium">What a strong answer contains</summary>
                <ul className="mt-2 list-disc pl-5">
                  {q.listens_for.map((x: string) => (
                    <li key={x}>{x}</li>
                  ))}
                </ul>
              </details>
            )}
            {!!q.attempts.length && (
              <details className="text-sm">
                <summary className="cursor-pointer font-medium">Earlier attempts ({q.attempts.length})</summary>
                <ul className="mt-2 space-y-3">
                  {q.attempts.map((a, i) => (
                    <li key={i} className="rounded-lg bg-muted p-3 whitespace-pre-wrap">
                      {a.answer}
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </>
        )}
        {open && (
          <form
            className="space-y-3"
            onSubmit={(e) => {
              e.preventDefault();
              send.run();
            }}
          >
            <Textarea
              aria-label="Your answer"
              required
              rows={8}
              maxLength={20000}
              placeholder="Answer as you would in the room: the answer first, then the reason."
              value={text}
              onChange={(e) => setText(e.target.value)}
            />
            <div className="flex flex-wrap items-center gap-2">
              <Button type="submit" pending={send.pending} disabled={!text.trim()}>
                Give my answer
              </Button>
              {mic.supported && (
                <Button
                  variant="outline"
                  icon={mic.on ? Square : Mic}
                  aria-pressed={mic.on}
                  onClick={mic.on ? mic.stop : mic.start}
                >
                  {mic.on ? "Stop speaking" : "Speak"}
                </Button>
              )}
            </div>
            {mic.supported ? (
              <p className="text-xs text-muted-foreground">
                Your browser turns speech into text, and some browsers use their maker&apos;s online service for that.
                NexScholar gets only the words.
              </p>
            ) : (
              <p className="text-xs text-muted-foreground">This browser has no dictation, so type your answer.</p>
            )}
            {mic.error && <Notice tone="warn">{mic.error}</Notice>}
            <ErrorNote error={send.error} />
          </form>
        )}
        {q.feedback && !again && (
          <div className="flex flex-wrap gap-2">
            {next && <Button onClick={next}>Next question</Button>}
            {v.status === "active" && (
              <Button variant="outline" onClick={() => setAgain(true)}>
                Answer again
              </Button>
            )}
          </div>
        )}
        {!q.feedback && v.status === "finished" && (
          <p className="text-sm text-muted-foreground">{q.answer || "Not answered."}</p>
        )}
      </div>
    </Card>
  );
}

function Summary({ v }: { v: Viva }) {
  const s = v.summary,
    total = (c: Shape<"CriterionSummary">) => c.answers;
  return (
    <Card
      title="How your answers went"
      description={`${s.answered} of ${s.questions} questions answered. Levels describe your answers. They are not a mark.`}
    >
      <div className="space-y-5 text-sm">
        {!!s.criteria.length && (
          <ul className="space-y-3">
            {s.criteria.map((c) => (
              <li key={c.id} className="grid gap-1 sm:grid-cols-[13rem_1fr] sm:items-center">
                <span className="font-medium">{c.name}</span>
                <span className="flex flex-wrap gap-1.5">
                  {["weak", "developing", "clear", "strong"]
                    .filter((k) => c.counts[k])
                    .map((k) => (
                      <Badge key={k} tone={TONE[k]}>
                        {label(k)} {c.counts[k]} of {total(c)}
                      </Badge>
                    ))}
                </span>
              </li>
            ))}
          </ul>
        )}
        {!!s.contradictions.length && (
          <Notice tone="warn" title="Answers that differed from your thesis">
            <ul className="list-disc pl-5">
              {s.contradictions.map((c) => (
                <li key={c.position + c.text}>
                  Question {c.position}: {c.text}
                </li>
              ))}
            </ul>
          </Notice>
        )}
        {!!s.improve.length && (
          <div>
            <h3 className="font-semibold">What to practise</h3>
            <ul className="mt-1 list-disc space-y-1 pl-5">
              {s.improve.map((x: string) => (
                <li key={x}>{x}</li>
              ))}
            </ul>
          </div>
        )}
        {!!s.again.length && <p>Answer again: question {[...new Set(s.again)].join(", ")}.</p>}
      </div>
    </Card>
  );
}

export default function Session({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params),
    q = useApi(`/viva-sessions/${id}`),
    router = useRouter(),
    [at, setAt] = useState<string | null>(null);
  const status = useAction(async (s: "active" | "finished") =>
    q.setData(await api.patch(`/viva-sessions/${id}`, { status: s })),
  );
  return (
    <Load page={{ href: "/viva", label: "Viva Simulator" }} q={q} rows={6}>
      {(v) => {
        const list = v.questions,
          first = list.find((x) => !x.feedback) ?? list[0],
          cur = list.find((x) => x.id === at) ?? first,
          after = cur && list[list.indexOf(cur) + 1];
        return (
          <>
            <PageHeader
              back={{ href: "/viva", label: "Viva Simulator" }}
              title={v.project_title}
              description={v.note}
              actions={
                <>
                  {v.summary.answered > 0 && (
                    <ExportMenu path={`/viva-sessions/${id}/report`} name="viva-practice" formats={FORMATS} />
                  )}
                  {v.status !== "preparing" && (
                    <Button
                      variant="outline"
                      pending={status.pending}
                      onClick={() => status.run(v.status === "active" ? "finished" : "active")}
                    >
                      {v.status === "active" ? "Finish" : "Open again"}
                    </Button>
                  )}
                  <Confirm
                    icon={Trash2}
                    size="md"
                    label="Delete"
                    title="Delete this session?"
                    body="Your answers and the feedback are deleted."
                    onConfirm={async () => {
                      await api.del(`/viva-sessions/${id}`);
                      router.push("/viva");
                    }}
                  />
                </>
              }
            />
            <div className="mb-6 space-y-3">
              <JobStatus job={v.job} reload={q.reload} working="The examiner is reading your thesis" />
              <ErrorNote error={status.error} />
              {!!v.notes.length && <Notice>{v.notes.join(" ")}</Notice>}
            </div>
            {v.status === "finished" && (
              <div className="mb-6">
                <Summary v={v} />
              </div>
            )}
            {cur ? (
              <div className="space-y-6">
                <nav aria-label="Questions" className="flex flex-wrap gap-1.5">
                  {list.map((x) => (
                    <button
                      key={x.id}
                      type="button"
                      aria-current={x.id === cur.id ? "true" : undefined}
                      aria-label={`Question ${x.position}${x.follows ? "b, follow-up" : ""}, ${x.feedback ? "answered" : "open"}`}
                      onClick={() => setAt(x.id)}
                      className={cn(
                        "min-w-10 rounded-md border px-3 py-2 text-sm outline-none focus-visible:ring-[3px] focus-visible:ring-ring/60",
                        x.id === cur.id
                          ? "border-primary bg-primary/10 font-semibold"
                          : "border-border bg-card hover:bg-muted",
                        x.feedback && x.id !== cur.id && "text-muted-foreground",
                      )}
                    >
                      {x.position}
                      {x.follows ? "b" : ""}
                      {x.feedback ? " ✓" : ""}
                    </button>
                  ))}
                </nav>
                <Question
                  key={cur.id}
                  v={v}
                  q={cur}
                  set={(d) => {
                    setAt(cur.id);
                    q.setData(d);
                  }}
                  next={after ? () => setAt(after.id) : undefined}
                />
                {v.status === "active" && v.summary.answered > 0 && !after && <Summary v={v} />}
              </div>
            ) : (
              v.job?.status === "failed" && (
                <Card>
                  <Empty title="No questions were written">Delete this session and start another one.</Empty>
                </Card>
              )
            )}
          </>
        );
      }}
    </Load>
  );
}
