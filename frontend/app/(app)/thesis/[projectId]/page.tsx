"use client";
import { use, useCallback, useEffect, useRef, useState } from "react";
import {
  ImagePlus,
  Check as CheckIcon,
  Download,
  Eye,
  History,
  ListChecks,
  MessageSquare,
  Pencil,
  Plus,
  Quote,
  ShieldCheck,
  Sparkles,
  X,
  type LucideIcon,
} from "lucide-react";
import { api, ApiError, type BodyOf, items, qs, type Shape, useAction, useApi } from "@/components/app/client";
import {
  Badge,
  Button,
  Card,
  Confirm,
  Empty,
  ErrorNote,
  Field,
  Input,
  LinkButton,
  Load,
  Modal,
  Notice,
  PageHeader,
  Select,
  Skeleton,
  Status,
  Textarea,
} from "@/components/app/kit";
import { Markdown } from "@/components/app/markdown";
import { ChapterEvidence } from "@/components/app/evidence";
import { Figures } from "@/components/app/research";
import { isReviewer } from "@/components/app/together";
import { Result } from "@/components/app/result";
import { dateTime, label, num, citeKey } from "@/components/app/format";
import { cn } from "@/lib/utils";

type Side = "assist" | "comments" | "evidence" | "versions";

const ACTIONS = [
  { value: "outline", label: "Suggest an outline" },
  { value: "draft", label: "Draft text" },
  { value: "improve", label: "Improve clarity" },
  { value: "shorten", label: "Shorten" },
  { value: "expand", label: "Expand" },
  { value: "proofread", label: "Proofread" },
  { value: "respond", label: "Answer open comments" },
  { value: "critique", label: "Critique the argument" },
];

function Editor({
  chapter,
  project,
  owner,
  edits,
  onSaved,
  onNewer,
}: {
  chapter: Shape<"ChapterDetail">;
  project: Shape<"ProjectDetail">;
  owner: boolean;
  edits: boolean;
  onSaved: () => void;
  onNewer: () => void;
}) {
  const [text, setText] = useState<string>(chapter.content ?? ""),
    [rev, setRev] = useState<number>(chapter.revision ?? 1);
  const [state, setState] = useState<"saved" | "dirty" | "saving" | "error" | "conflict">("saved"),
    [err, setErr] = useState<ApiError | null>(null);
  const [preview, setPreview] = useState(!edits),
    [side, setSide] = useState<Side>(owner ? "assist" : "comments");
  const area = useRef<HTMLTextAreaElement>(null),
    latest = useRef(text),
    saving = useRef(false),
    revision = useRef(rev);
  const [status, setStatus] = useState<string>(chapter.status);
  const stateNow = useRef(state);
  useEffect(() => {
    latest.current = text;
    stateNow.current = state;
  }, [text, state]);
  const versions = useApi(side === "versions" ? `/chapters/${chapter.id}/versions?limit=50` : null),
    comments = useApi(`/chapters/${chapter.id}/comments?limit=100`),
    refs = useApi(owner ? `/projects/${project.id}/references?limit=100` : null);

  const save = useCallback(
    async (autosave: boolean) => {
      if (saving.current) return false;
      saving.current = true;
      const sent = latest.current;
      setState("saving");
      setErr(null);
      try {
        const c = await api.patch(`/chapters/${chapter.id}`, {
          content: sent,
          base_revision: revision.current,
          autosave,
        });
        revision.current = c.revision;
        setRev(c.revision);
        setState(latest.current === sent ? "saved" : "dirty");
        if (!autosave) onSaved();
        return true;
      } catch (e) {
        setErr(e as ApiError);
        setState((e as ApiError).status === 409 ? "conflict" : "error");
        return false;
      } finally {
        saving.current = false;
      }
    },
    [chapter.id, onSaved],
  );
  /** Puts text the server has just stored on screen. */
  const adopt = (c: { content: string; revision: number }) => {
    latest.current = c.content;
    revision.current = c.revision;
    setText(c.content);
    setRev(c.revision);
    setState("saved");
    onSaved();
  };
  useEffect(() => {
    if (state !== "dirty" || !edits) return;
    const t = setTimeout(() => save(true), 2500);
    return () => clearTimeout(t);
  }, [text, state, edits, save]);
  useEffect(() => {
    if (state === "saved") return;
    const f = (e: BeforeUnloadEvent) => e.preventDefault();
    addEventListener("beforeunload", f);
    return () => removeEventListener("beforeunload", f);
  }, [state]);
  useEffect(
    () => () => {
      if (stateNow.current === "dirty") void save(true);
    },
    [save],
  );
  const edit = (t: string) => {
    latest.current = t;
    setText(t);
    setState((s) => (s === "conflict" ? s : "dirty"));
  };
  const insert = (t: string, replace = false) => {
    const el = area.current;
    const s = el?.selectionStart ?? text.length,
      e = replace ? (el?.selectionEnd ?? s) : s;
    edit(text.slice(0, s) + t + text.slice(e));
  };

  const picture = useRef<HTMLInputElement>(null);
  const addPicture = useAction(async (f: File) => {
    const fd = new FormData();
    fd.append("file", f);
    const r = await api.post(`/projects/${chapter.project_id}/images`, fd);
    insert(`\n\n${r.markdown}\n\n`);
  });
  const [action, setAction] = useState("improve"),
    [note, setNote] = useState(""),
    [sug, setSug] = useState<Shape<"SuggestionOut"> | null>(null);
  const [figures, setFigures] = useState(false);
  const assist = useAction(async () => {
    if (stateNow.current === "dirty" && !(await save(true))) return;
    const el = area.current;
    setFigures(false);
    setSug(
      await api.post(`/chapters/${chapter.id}/assist`, {
        action: action as BodyOf<`/chapters/${string}/assist`, "post">["action"],
        instruction: note,
        selection: el ? text.slice(el.selectionStart, el.selectionEnd) : "",
      }),
    );
  });
  const decide = useAction(async (accept: boolean) => {
    if (!sug) return;
    if (accept) {
      if (stateNow.current === "dirty" && !(await save(true))) return;
      const r = await api.post(`/chapters/${chapter.id}/suggestions/${sug.id}/accept`, {
        base_revision: revision.current,
        confirm_numbers: figures,
      });
      adopt(r.chapter);
    } else await api.post(`/chapters/${chapter.id}/suggestions/${sug.id}/reject`);
    setSug(null);
    setFigures(false);
  });
  const [body, setBody] = useState("");
  const comment = useAction(async (kind: "comment" | "revision" | "approve") => {
    const el = area.current;
    if (kind === "revision") await api.post(`/supervisor/chapters/${chapter.id}/request-revision`, { body });
    else if (kind === "approve") await api.post(`/supervisor/chapters/${chapter.id}/approve`, { body, revision: rev });
    else
      await api.post(`/chapters/${chapter.id}/comments`, {
        body,
        quote: el ? text.slice(el.selectionStart, el.selectionEnd).slice(0, 5000) : "",
      });
    setBody("");
    comments.reload();
    onSaved();
    if (kind !== "comment") setStatus(kind === "approve" ? "approved" : "revision_requested");
  });
  const [sending, setSending] = useState<string | null>(null);
  const submit = useAction(async (to: "draft" | "in_review", submit_note: string = "") => {
    if (stateNow.current === "dirty" && !(await save(false))) return;
    const c = await api.patch(`/chapters/${chapter.id}`, { status: to, submit_note });
    setSending(null);
    setStatus(c.status);
    onSaved();
  });
  const words = text.trim() ? text.trim().split(/\s+/).length : 0;

  return (
    <div className="grid gap-6 xl:grid-cols-[1fr_20rem]">
      <Card>
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <h2 className="mr-auto font-heading text-xl font-semibold">{chapter.title}</h2>
          <Status value={status} />
          {edits && !preview && (
            <>
              <Button
                size="sm"
                variant="outline"
                icon={ImagePlus}
                pending={addPicture.pending}
                onClick={() => picture.current?.click()}
              >
                Picture
              </Button>
              <input
                ref={picture}
                hidden
                type="file"
                accept="image/png,image/jpeg"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  e.target.value = "";
                  if (f) addPicture.run(f);
                }}
              />
            </>
          )}
          {edits && (
            <Button size="sm" variant="outline" icon={preview ? Pencil : Eye} onClick={() => setPreview(!preview)}>
              {preview ? "Edit" : "Preview"}
            </Button>
          )}
          {edits && (
            <Button size="sm" onClick={() => save(false)} disabled={state === "saving" || state === "conflict"}>
              Save version
            </Button>
          )}
          {owner && (
            <Button
              size="sm"
              variant="outline"
              pending={submit.pending}
              onClick={() => {
                submit.setError(null);
                if (status === "in_review") submit.run("draft");
                else setSending("");
              }}
            >
              {status === "in_review" ? "Withdraw from review" : "Send for review"}
            </Button>
          )}
        </div>
        <ErrorNote error={(sending === null ? submit.error : null) ?? addPicture.error} />
        <Modal open={sending !== null} onClose={() => setSending(null)} title="Send for review">
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              submit.run("in_review", sending ?? "");
            }}
          >
            <p className="text-sm text-muted-foreground">
              Your supervisors get the text as it is now. You can keep writing meanwhile.
            </p>
            <Field label="Note for your supervisors" hint="Optional">
              <Textarea rows={3} maxLength={5000} value={sending ?? ""} onChange={(e) => setSending(e.target.value)} />
            </Field>
            <ErrorNote error={submit.error} />
            <div className="flex justify-end">
              <Button type="submit" pending={submit.pending}>
                Send for review
              </Button>
            </div>
          </form>
        </Modal>
        <ErrorNote error={state === "conflict" ? null : err} retry={() => save(true)} />
        {state === "conflict" && (
          <Notice
            tone="warn"
            title="This chapter changed somewhere else"
            action={
              <Button size="sm" variant="outline" onClick={onNewer}>
                Load the newer text
              </Button>
            }
          >
            Copy anything you want to keep from this window before you load the newer text.
          </Notice>
        )}
        {preview ? (
          <div className="min-h-96 py-2">
            {text ? <Markdown text={text} /> : <p className="text-muted-foreground">Nothing written yet.</p>}
          </div>
        ) : (
          <textarea
            ref={area}
            aria-label={`${chapter.title} text`}
            value={text}
            onChange={(e) => edit(e.target.value)}
            spellCheck
            placeholder="Write here. Markdown headings, lists and tables are kept when you export."
            className="min-h-[60dvh] w-full resize-y rounded-md border border-input bg-background p-5 font-document text-[18px] leading-8 outline-none focus-visible:ring-[3px] focus-visible:ring-ring/40"
          />
        )}
        <p className="mt-2 flex justify-between text-sm text-muted-foreground">
          <span>{num(words)} words</span>
          <span role="status">
            {
              {
                saved: "All changes saved",
                dirty: "Unsaved changes",
                saving: "Saving…",
                error: "Not saved",
                conflict: "Not saved",
              }[state]
            }
          </span>
        </p>
        {sug && (
          <section className="mt-5 rounded-lg border border-primary/40 bg-primary/5 p-5">
            <div className="mb-3 flex items-center gap-2">
              <Badge tone="info">AI suggestion</Badge>
              <span className="text-sm text-muted-foreground">Not part of your chapter until you accept it.</span>
            </div>
            <Markdown text={sug.text} />
            {sug.citation_check && (
              <details className="mt-4 text-sm">
                <summary className="cursor-pointer font-medium">Citation check</summary>
                <div className="mt-3">
                  <Result data={sug.citation_check} />
                </div>
              </details>
            )}
            <Figures changes={sug.number_check} approved={figures} onChange={setFigures} />
            <ErrorNote error={decide.error} />
            <div className="mt-4 flex gap-2">
              {sug.action !== "critique" && (
                <Button
                  size="sm"
                  icon={CheckIcon}
                  disabled={!!sug.number_check && !figures && decide.error?.code !== "numbers_changed"}
                  pending={decide.pending}
                  onClick={() => decide.run(true)}
                >
                  {sug.selection ? "Replace selection" : "Add to chapter"}
                </Button>
              )}
              <Button size="sm" variant="outline" icon={X} disabled={decide.pending} onClick={() => decide.run(false)}>
                Dismiss
              </Button>
            </div>
          </section>
        )}
      </Card>
      <aside className="space-y-4">
        <div className="grid grid-cols-2 rounded-md border border-border p-1">
          {(
            [
              ...(owner ? [["assist", "Assist", Sparkles]] : []),
              ["comments", "Comments", MessageSquare],
              ["evidence", "Evidence", ShieldCheck],
              ["versions", "Versions", History],
            ] as [Side, string, LucideIcon][]
          ).map(([k, l, I]) => (
            <button
              key={k}
              type="button"
              aria-pressed={side === k}
              onClick={() => setSide(k)}
              className={cn(
                "flex flex-1 items-center justify-center gap-1.5 rounded-sm px-2 py-1.5 text-xs font-medium",
                side === k ? "bg-secondary text-secondary-foreground" : "text-muted-foreground",
              )}
            >
              <I className="size-3.5" aria-hidden />
              {l}
            </button>
          ))}
        </div>
        {side === "assist" && (
          <>
            <Card title="Writing help">
              <div className="space-y-3">
                <Select
                  aria-label="What to do"
                  options={ACTIONS}
                  value={action}
                  onChange={(e) => setAction(e.target.value)}
                />
                <Textarea
                  aria-label="Instruction"
                  rows={3}
                  placeholder="Anything it should know (optional)"
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                />
                <p className="text-xs leading-relaxed text-muted-foreground">
                  Select a passage to work on just that part. The text is sent to Anthropic&apos;s Claude.
                </p>
                <ErrorNote error={assist.error} />
                <Button className="w-full" icon={Sparkles} pending={assist.pending} onClick={() => assist.run()}>
                  Get a suggestion
                </Button>
              </div>
            </Card>
            <Card title="Cite a reference">
              <Load
                q={refs}
                rows={2}
                empty={
                  <p className="text-sm text-muted-foreground">Save references to this project to cite them here.</p>
                }
              >
                {(d) => (
                  <ul className="-mx-2 max-h-72 overflow-y-auto">
                    {items(d).map((r) => (
                      <li key={r.id}>
                        <button
                          type="button"
                          disabled={preview}
                          onClick={() => insert(citeKey(r.authors, r.year, r.title))}
                          className="flex w-full gap-2 rounded-md px-2 py-2 text-left text-sm hover:bg-muted disabled:opacity-60"
                        >
                          <Quote className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                          <span className="line-clamp-2">
                            {citeKey(r.authors, r.year)} {r.title}
                          </span>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </Load>
            </Card>
          </>
        )}
        {side === "comments" && (
          <Card title="Comments">
            <div className="space-y-3">
              <Textarea
                aria-label="Comment"
                rows={3}
                value={body}
                onChange={(e) => setBody(e.target.value)}
                placeholder={edits ? "Reply or leave a note" : "Your feedback on this chapter"}
              />
              <ErrorNote error={comment.error} />
              <div className="flex flex-wrap gap-2">
                <Button
                  size="sm"
                  disabled={!body.trim()}
                  pending={comment.pending}
                  onClick={() => comment.run("comment")}
                >
                  Comment
                </Button>
                {isReviewer(project.access) && (
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={!body.trim() || comment.pending}
                    onClick={() => comment.run("revision")}
                  >
                    Request revision
                  </Button>
                )}
                {project.access === "supervisor" && (
                  <Button size="sm" variant="outline" disabled={comment.pending} onClick={() => comment.run("approve")}>
                    Approve
                  </Button>
                )}
              </div>
              <Load q={comments} rows={2}>
                {(d) => (
                  <ul className="divide-y divide-border">
                    {items(d).map((c) => (
                      <li key={c.id} className={cn("py-3 text-sm", c.resolved && "opacity-60")}>
                        <p className="flex flex-wrap items-center gap-2">
                          <strong>{c.author_name}</strong>
                          {c.kind === "revision_request" && <Badge tone="warn">Revision</Badge>}
                          {c.kind === "approval" && <Badge tone="good">Approved</Badge>}
                        </p>
                        {c.quote && (
                          <blockquote className="mt-1 rounded bg-muted px-2 py-1 text-muted-foreground">
                            {c.quote}
                          </blockquote>
                        )}
                        <p className="mt-1 leading-relaxed whitespace-pre-wrap">{c.body}</p>
                        <p className="mt-1 flex items-center justify-between text-xs text-muted-foreground">
                          {dateTime(c.created_at)}
                          {owner && !c.resolved && (
                            <button
                              type="button"
                              className="text-link underline underline-offset-2 hover:decoration-2"
                              onClick={async () => {
                                await api
                                  .patch(`/chapters/${chapter.id}/comments/${c.id}`, { resolved: true })
                                  .catch(() => undefined);
                                comments.reload();
                              }}
                            >
                              Resolve
                            </button>
                          )}
                        </p>
                      </li>
                    ))}
                  </ul>
                )}
              </Load>
            </div>
          </Card>
        )}
        {side === "evidence" && <ChapterEvidence project={project.id} chapter={chapter.id} />}
        {side === "versions" && (
          <Card title="Version history">
            <Compare chapter={chapter.id} versions={items(versions.data)} />
            <Load
              q={versions}
              empty={<p className="text-sm text-muted-foreground">Versions appear after your first save.</p>}
            >
              {(d) => (
                <ul className="-my-3 divide-y divide-border">
                  {items(d).map((v) => (
                    <li key={v.id} className="py-3 text-sm">
                      <p className="flex items-center gap-2 font-medium">
                        Version {v.number}
                        {v.origin === "ai_assisted" && <Badge tone="info">AI assisted</Badge>}
                      </p>
                      <p className="text-muted-foreground">
                        {v.summary || (v.autosave ? "Autosave" : "")} {num(v.word_count)} words,{" "}
                        {dateTime(v.created_at)}
                      </p>
                      {edits && (
                        <Confirm
                          variant="outline"
                          label="Restore"
                          title={`Restore version ${v.number}?`}
                          body="Your current text stays in the history, so you can come back to it."
                          onConfirm={async () => {
                            adopt(
                              await api.post(`/chapters/${chapter.id}/versions/${v.number}/restore`, {
                                base_revision: revision.current,
                              }),
                            );
                            versions.reload();
                          }}
                        />
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </Load>
          </Card>
        )}
      </aside>
    </div>
  );
}

const PART: Record<string, string> = {
  added: "bg-success/15 text-success-text underline decoration-2 underline-offset-2",
  removed: "bg-destructive/10 text-destructive-text line-through",
};
/** Two versions side by side in one text. Added and removed words are also underlined and struck through. */
function Compare({ chapter, versions }: { chapter: string; versions: Shape<"VersionSummary">[] }) {
  const [open, setOpen] = useState(false),
    [a, setA] = useState(""),
    [b, setB] = useState(""),
    before = a || String(versions[1]?.number ?? versions[0]?.number ?? "");
  const q = useApi(open && before ? `/chapters/${chapter}/compare${qs({ before, after: b })}` : null),
    names = versions.map((v) => ({ value: String(v.number), label: `Version ${v.number}, ${dateTime(v.created_at)}` }));
  if (!versions.length) return null;
  return (
    <>
      <Button size="sm" variant="outline" className="mb-4" onClick={() => setOpen(true)}>
        Compare versions
      </Button>
      <Modal wide open={open} onClose={() => setOpen(false)} title="Compare versions">
        <div className="mb-4 grid gap-3 sm:grid-cols-2">
          <Field label="Earlier">
            <Select options={names} value={before} onChange={(e) => setA(e.target.value)} />
          </Field>
          <Field label="Later">
            <Select
              placeholder="The text as it is now"
              options={names}
              value={b}
              onChange={(e) => setB(e.target.value)}
            />
          </Field>
        </div>
        <Load q={q}>
          {(d) => (
            <>
              <p className="mb-3 text-sm text-muted-foreground">
                {num(d.words_added)} words added, {num(d.words_removed)} removed.
              </p>
              {d.numbers && (
                <div className="mb-3">
                  <Notice tone="warn" title="Figures changed">
                    {[
                      d.numbers.removed.length ? `No longer there: ${d.numbers.removed.join(", ")}.` : "",
                      d.numbers.added.length ? `New: ${d.numbers.added.join(", ")}.` : "",
                      d.numbers.reordered ? "The same figures stand in another order." : "",
                    ].join(" ")}
                  </Notice>
                </div>
              )}
              <div
                className="max-h-[50dvh] space-y-3 overflow-y-auto font-document leading-relaxed"
                tabIndex={0}
                role="region"
                aria-label="Differences"
              >
                {d.blocks.map((x, i) => (
                  <p key={i} className="whitespace-pre-wrap">
                    {x.parts.map((t, n) =>
                      t.op === "same" ? (
                        t.text
                      ) : t.op === "added" ? (
                        <ins key={n} className={PART.added}>
                          {t.text}
                        </ins>
                      ) : (
                        <del key={n} className={PART.removed}>
                          {t.text}
                        </del>
                      ),
                    )}
                  </p>
                ))}
              </div>
            </>
          )}
        </Load>
      </Modal>
    </>
  );
}

export default function ThesisEditor({ params }: { params: Promise<{ projectId: string }> }) {
  const { projectId } = use(params);
  const p = useApi(`/projects/${projectId}`),
    ch = useApi(`/projects/${projectId}/chapters?limit=100`);
  const [cur, setCur] = useState<string | null>(null),
    [add, setAdd] = useState(false),
    [title, setTitle] = useState(""),
    [check, setCheck] = useState<Shape<"ThesisCheck"> | null>(null);
  const list = items(ch.data);
  const id = cur ?? list[0]?.id ?? null;
  const full = useApi(id ? `/chapters/${id}` : null);
  const exp = useAction((format: string) =>
    api.download(`/projects/${projectId}/thesis/export?format=${format}`, `thesis.${format}`),
  );
  const create = useAction(async () => {
    const c = await api.post(`/projects/${projectId}/chapters`, { title, kind: "custom" });
    setAdd(false);
    setTitle("");
    ch.reload();
    setCur(c.id);
  });
  const consistency = useAction(async () => setCheck(await api.get(`/projects/${projectId}/thesis/check`)));
  const [nonce, setNonce] = useState(0);
  const { reload: refresh } = ch;
  const newer = async () => {
    try {
      full.setData(await api.get(`/chapters/${id}`));
      setNonce((n) => n + 1);
    } catch {
      full.reload();
    }
  };
  return (
    <Load page={{ href: "/thesis", label: "Thesis Studio" }} q={p}>
      {(proj) => {
        const owner = proj.access === "owner",
          edits = owner || proj.access === "editor";
        return (
          <>
            <PageHeader
              back={
                owner
                  ? { href: "/thesis", label: "Thesis Studio" }
                  : isReviewer(proj.access)
                    ? { href: `/supervisor/${projectId}`, label: "Student project" }
                    : { href: `/collaboration/${projectId}`, label: "Team project" }
              }
              title={proj.title}
              actions={
                <>
                  {owner ? (
                    <LinkButton variant="outline" icon={ListChecks} href={`/thesis/${projectId}/review`}>
                      Review the thesis
                    </LinkButton>
                  ) : (
                    <Button
                      variant="outline"
                      icon={ListChecks}
                      pending={consistency.pending}
                      onClick={() => consistency.run()}
                    >
                      Check consistency
                    </Button>
                  )}
                  <Button variant="outline" icon={Download} pending={exp.pending} onClick={() => exp.run("docx")}>
                    Word
                  </Button>
                  <Button variant="outline" icon={Download} pending={exp.pending} onClick={() => exp.run("pdf")}>
                    PDF
                  </Button>
                </>
              }
            />
            <div className="mb-4 space-y-2">
              <ErrorNote error={exp.error} />
              <ErrorNote error={consistency.error} />
            </div>
            <Load
              q={ch}
              empty={
                <Card>
                  <Empty
                    title="No chapters yet"
                    action={
                      owner && (
                        <Button icon={Plus} onClick={() => setAdd(true)}>
                          Add a chapter
                        </Button>
                      )
                    }
                  />
                </Card>
              }
            >
              {() => (
                <>
                  <nav aria-label="Chapters" className="mb-5 flex flex-wrap gap-1.5">
                    {list.map((c, i) => (
                      <button
                        key={c.id}
                        type="button"
                        aria-current={c.id === id ? "true" : undefined}
                        onClick={() => setCur(c.id)}
                        className={cn(
                          "shrink-0 rounded-md border px-3 py-2 text-left text-sm",
                          c.id === id
                            ? "border-primary bg-primary/10 font-medium"
                            : "border-border bg-card hover:bg-muted",
                        )}
                      >
                        {i + 1}. {c.title}
                        <span className="block text-xs font-normal text-muted-foreground">
                          {num(c.word_count)} words · {label(c.status)}
                        </span>
                      </button>
                    ))}
                    {owner && (
                      <Button variant="ghost" icon={Plus} onClick={() => setAdd(true)}>
                        Add
                      </Button>
                    )}
                  </nav>
                  {full.error ? (
                    <ErrorNote error={full.error} retry={full.reload} />
                  ) : full.data && full.data.id === id ? (
                    <Editor
                      key={`${id}-${nonce}`}
                      chapter={full.data}
                      project={proj}
                      owner={owner}
                      edits={edits}
                      onSaved={refresh}
                      onNewer={newer}
                    />
                  ) : (
                    <Skeleton rows={6} />
                  )}
                </>
              )}
            </Load>
            <Modal open={add} onClose={() => setAdd(false)} title="Add a chapter">
              <form
                className="space-y-4"
                onSubmit={(e) => {
                  e.preventDefault();
                  create.run();
                }}
              >
                <Field label="Title">
                  <Input autoFocus required value={title} onChange={(e) => setTitle(e.target.value)} />
                </Field>
                <ErrorNote error={create.error} />
                <div className="flex justify-end">
                  <Button type="submit" pending={create.pending}>
                    Add chapter
                  </Button>
                </div>
              </form>
            </Modal>
            <Modal wide open={!!check} onClose={() => setCheck(null)} title="Consistency check">
              <Result data={check} />
            </Modal>
          </>
        );
      }}
    </Load>
  );
}
