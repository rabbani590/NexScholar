/* eslint-disable @typescript-eslint/no-explicit-any */
"use client";
import { Suspense, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  ArrowUp,
  BookmarkPlus,
  Check,
  Copy,
  Download,
  FileText,
  History,
  Paperclip,
  Pencil,
  Plus,
  Search,
  Sparkles,
  Square,
  Trash2,
  Wrench,
  X,
} from "lucide-react";
import { api, ApiError, items, qs, streamPost, useApi } from "@/components/app/client";
import {
  Badge,
  Button,
  Check as CheckBox,
  Confirm,
  ErrorNote,
  IconButton,
  Input,
  Load,
  Modal,
  Notice,
  Select,
  Skeleton,
  usePageTitle,
} from "@/components/app/kit";
import { Markdown } from "@/components/app/markdown";
import { useProjects } from "@/components/app/session";
import { bytes, cx, label, money } from "@/components/app/format";

type Named = { id: string; name: string };
type Tool = { id: string; title: string; status: string; summary?: string };
type Msg = {
  id: string;
  role: "user" | "assistant";
  content: string;
  status: "complete" | "running" | "stopping" | "stopped" | "failed";
  route?: { skills: Named[]; disciplines: Named[]; reason?: string } | null;
  tools: Tool[];
  citations: { doi: string; status: string; url: string; title: string | null }[];
  warnings: string[];
  attachments: { document_id: string; name: string }[];
  files: { id: string; path: string; size: number }[];
  usage?: { cost_usd: number } | null;
  error?: { code: string; message: string } | null;
  finding_id?: string | null;
  demo?: boolean;
};
const blank = (id: string, role: Msg["role"], content = ""): Msg => ({
  id,
  role,
  content,
  status: role === "user" ? "complete" : "running",
  tools: [],
  citations: [],
  warnings: [],
  attachments: [],
  files: [],
});
const errorOf = (e: { code: string; message: string }) => new ApiError(0, e.code, e.message);

const CITE: Record<string, { text: string; tone: "good" | "warn" | "bad" | "neutral" }> = {
  sourced: { text: "From a source in this chat", tone: "good" },
  verified: { text: "Verified", tone: "good" },
  resolved: { text: "Exists, check it matches", tone: "warn" },
  mismatch: { text: "Does not match", tone: "bad" },
  not_found: { text: "Not in the registries", tone: "bad" },
  retracted: { text: "Retracted", tone: "bad" },
  unverified: { text: "Not checked", tone: "warn" },
};

function Bubble({ m, cid, project, demoOn }: { m: Msg; cid: string | null; project: string; demoOn: boolean }) {
  const [copied, setCopied] = useState(false),
    [saved, setSaved] = useState(!!m.finding_id),
    [err, setErr] = useState<ApiError | null>(null);
  if (m.role === "user")
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-xl rounded-br-sm bg-accent px-4 py-3 text-[15px] leading-relaxed break-words whitespace-pre-wrap text-accent-foreground">
          {m.content}
          {!!m.attachments.length && (
            <span className="mt-2 flex flex-wrap gap-1.5 text-xs">
              {m.attachments.map((a) => (
                <span key={a.document_id} className="flex items-center gap-1">
                  <FileText className="size-3.5" aria-hidden />
                  {a.name}
                </span>
              ))}
            </span>
          )}
        </div>
      </div>
    );
  const live = m.status === "running" || m.status === "stopping";
  return (
    <article aria-busy={live}>
      {(m.demo || (live && demoOn)) && (
        <p className="mb-3">
          <Badge tone="warn">Demo reply, not real research</Badge>
        </p>
      )}
      {m.route && (
        <div className="mb-3 flex flex-wrap gap-1.5" title={m.route.reason}>
          {m.route.skills.map((s) => (
            <Badge key={s.id} tone="info">
              {s.name}
            </Badge>
          ))}
          {m.route.disciplines.map((s) => (
            <Badge key={s.id}>{s.name}</Badge>
          ))}
        </div>
      )}
      {!!m.tools.length && (
        <ul className="mb-4 space-y-1 text-sm text-muted-foreground">
          {m.tools.map((t, i) => (
            <li key={t.id ?? i} className="flex items-start gap-2">
              <Wrench className="mt-1 size-3.5 shrink-0" aria-hidden />
              <span>
                {t.title}
                {t.summary && t.status !== "started" ? `: ${t.summary}` : ""}
              </span>
              {t.status === "started" ? (
                <span className="animate-pulse">working</span>
              ) : /err|fail/.test(t.status) ? (
                <span className="text-destructive-text">failed</span>
              ) : (
                <Check className="mt-1 size-3.5 shrink-0 text-success-text" aria-label="done" />
              )}
            </li>
          ))}
        </ul>
      )}
      {m.content ? (
        <Markdown text={m.content} />
      ) : live ? (
        <p className="animate-pulse text-sm text-muted-foreground">Working on your question…</p>
      ) : null}
      {!!m.warnings.length && (
        <div className="mt-4">
          <Notice tone="warn" title="Check before you use this">
            <ul className="mt-1 space-y-1">
              {m.warnings.map((w) => (
                <li key={w}>{w}</li>
              ))}
            </ul>
          </Notice>
        </div>
      )}
      {!!m.citations.length && (
        <section className="mt-4 rounded-lg border border-border p-4 text-sm">
          <h3 className="mb-2 font-semibold">References checked</h3>
          <ul className="space-y-2">
            {m.citations.map((c) => {
              const x = CITE[c.status] ?? { text: label(c.status), tone: "neutral" as const };
              return (
                <li key={c.doi} className="flex flex-wrap items-center gap-2">
                  <a
                    href={`https://doi.org/${c.doi}`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="break-all text-link underline underline-offset-2 hover:decoration-2"
                  >
                    {c.title ?? c.doi}
                  </a>
                  <Badge tone={x.tone}>{x.text}</Badge>
                </li>
              );
            })}
          </ul>
        </section>
      )}
      {!!m.files.length && (
        <ul className="mt-4 flex flex-wrap gap-2">
          {m.files.map((f) => (
            <li key={f.id}>
              <Button
                size="sm"
                variant="outline"
                icon={Download}
                onClick={() =>
                  api.download(`/conversations/${cid}/files/${f.id}`, f.path.split("/").pop() ?? "file").catch(setErr)
                }
              >
                {f.path.split("/").pop()} ({bytes(f.size)})
              </Button>
            </li>
          ))}
        </ul>
      )}
      {m.status === "stopped" && <p className="mt-3 text-sm text-muted-foreground">This answer was stopped.</p>}
      {m.error && (
        <div className="mt-3">
          <ErrorNote error={errorOf(m.error)} />
        </div>
      )}
      {!live && m.content && (
        <div className="mt-2 flex flex-wrap items-center gap-1">
          <IconButton
            label={copied ? "Copied" : "Copy"}
            icon={copied ? Check : Copy}
            onClick={async () => {
              await navigator.clipboard.writeText(m.content);
              setCopied(true);
              setTimeout(() => setCopied(false), 1500);
            }}
          />
          {project && cid && !m.demo && (
            <Button
              size="sm"
              variant="ghost"
              icon={saved ? Check : BookmarkPlus}
              disabled={saved}
              onClick={async () => {
                setErr(null);
                try {
                  await api.post(`/conversations/${cid}/messages/${m.id}/save`);
                  setSaved(true);
                } catch (e) {
                  setErr(e as ApiError);
                }
              }}
            >
              {saved ? "Saved to findings" : "Save to findings"}
            </Button>
          )}
          {m.usage && <span className="ml-auto text-xs text-muted-foreground">{money(m.usage.cost_usd)}</span>}
        </div>
      )}
      {err && <ErrorNote error={err} />}
    </article>
  );
}

function Assistant() {
  const router = useRouter(),
    sp = useSearchParams();
  const cid = sp.get("c");
  const [term, setTerm] = useState(""),
    [find, setFind] = useState("");
  useEffect(() => {
    const t = setTimeout(() => setFind(term), 250);
    return () => clearTimeout(t);
  }, [term]);
  const list = useApi(`/conversations${qs({ q: find, limit: 50 })}`);
  const ai = useApi("/ai/status"),
    skills = useApi("/skills"),
    projects = useProjects();
  const [skill, setSkill] = useState(sp.get("skill") ?? ""),
    [project, setProject] = useState(sp.get("project") ?? "");
  const docs = useApi(`/documents${qs({ project_id: project, limit: 100 })}`);
  const [text, setText] = useState(sp.get("prompt") ?? ""),
    [attached, setAttached] = useState<string[]>([]);
  const [msgs, setMsgs] = useState<Msg[]>([]),
    [busy, setBusy] = useState(false),
    [loadErr, setLoadErr] = useState<ApiError | null>(null),
    [loading, setLoading] = useState(false);
  const [picker, setPicker] = useState(false),
    [drawer, setDrawer] = useState(false),
    [rename, setRename] = useState<any>(null),
    [upErr, setUpErr] = useState<ApiError | null>(null),
    [uploading, setUploading] = useState(false);
  const abort = useRef<AbortController | null>(null),
    created = useRef<string | null>(null),
    end = useRef<HTMLDivElement>(null),
    stick = useRef(true);
  const [title, setTitle] = useState(""),
    [consent, setConsent] = useState(false),
    [online, setOnline] = useState(true);
  usePageTitle(title || "AI assistant");
  const { reload: recheck } = ai;
  useEffect(() => {
    addEventListener("focus", recheck);
    return () => removeEventListener("focus", recheck);
  }, [recheck]);
  const waiting = !busy && ["running", "stopping"].includes(msgs[msgs.length - 1]?.status);
  useEffect(() => {
    // an answer that was still being written when this page opened
    if (!waiting || !cid) return;
    const t = setInterval(() => {
      api
        .get(`/conversations/${cid}/messages?limit=500`)
        .then((m) => setMsgs(items(m)))
        .catch(() => undefined);
    }, 3000);
    return () => clearInterval(t);
  }, [waiting, cid]);

  useEffect(() => {
    if (cid && created.current === cid) return; // just created here; messages are already on screen
    created.current = null;
    abort.current?.abort();
    setMsgs([]);
    setLoadErr(null);
    setTitle("");
    if (!cid) return;
    let live = true;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- switching conversation resets the screen
    setLoading(true);
    Promise.all([api.get(`/conversations/${cid}`), api.get(`/conversations/${cid}/messages?limit=500`)])
      .then(
        ([c, m]) => {
          if (!live) return;
          setTitle(c.title ?? "");
          setProject(c.project_id ?? "");
          setSkill(c.skill_ids?.[0] ?? "");
          setConsent(!!c.documents_consent_at);
          setOnline(c.external_lookups !== false);
          setMsgs(items(m));
        },
        (e) => live && setLoadErr(e),
      )
      .finally(() => live && setLoading(false));
    return () => {
      live = false;
    };
  }, [cid]);
  useEffect(() => () => abort.current?.abort(), []);
  useEffect(() => {
    if (stick.current) end.current?.scrollIntoView({ block: "end" });
  }, [msgs]);
  useEffect(() => {
    const f = () => {
      stick.current = innerHeight + scrollY >= document.body.scrollHeight - 160;
    };
    addEventListener("scroll", f, { passive: true });
    return () => removeEventListener("scroll", f);
  }, []);

  const patch = (f: (m: Msg) => Msg) => setMsgs((all) => all.map((m, i) => (i === all.length - 1 ? f(m) : m)));
  const running = busy || waiting;

  const send = async () => {
    const q = text.trim();
    if (!q || running) return;
    if (attached.length && !consent) {
      setPicker(true);
      return;
    }
    const docIds = attached,
      ctl = new AbortController();
    abort.current = ctl;
    const list0 = items(docs.data);
    setBusy(true);
    setUpErr(null);
    setText("");
    setAttached([]);
    stick.current = true;
    const stamp = Date.now(),
      before = msgs;
    setMsgs((m) => [
      ...m,
      {
        ...blank(`u${stamp}`, "user", q),
        attachments: docIds.map((d) => ({
          document_id: d,
          name: list0.find((x) => x.id === d)?.filename ?? "Document",
        })),
      },
      blank(`a${stamp}`, "assistant"),
    ]);
    let id = cid,
      begun = false,
      ended = false;
    try {
      if (!id) {
        const c = await api.post("/conversations", {
          title: q.replace(/\s+/g, " ").slice(0, 78),
          project_id: project || null,
          skill_ids: skill ? [skill] : [],
          external_lookups: online,
        });
        id = c.id as string;
        created.current = id;
        setTitle(c.title);
        router.replace(`/assistant?c=${id}`, { scroll: false });
      }
      await streamPost(
        `/conversations/${id}/messages`,
        {
          content: q,
          skill_ids: skill ? [skill] : null,
          document_ids: docIds,
          document_consent: consent,
          external_lookups: online,
        },
        ({ event, data }) => {
          if (ctl.signal.aborted) return;
          if (event === "start") {
            begun = true;
            patch((m) => ({ ...m, id: data.message_id }));
          } else if (event === "route") patch((m) => ({ ...m, route: data }));
          else if (event === "tool")
            patch((m) => {
              const i = m.tools.findIndex((t) => t.id === data.id);
              return {
                ...m,
                tools: i < 0 ? [...m.tools, data] : m.tools.map((t, j) => (j === i ? { ...t, ...data } : t)),
              };
            });
          else if (event === "delta") patch((m) => ({ ...m, content: m.content + data.text }));
          else if (event === "done") {
            ended = true;
            if (data) patch(() => data);
          } else if (event === "error") {
            ended = true;
            patch((m) => ({
              ...m,
              status: "failed",
              content: data.code === "ai_refused" ? "" : m.content,
              error: data,
            }));
          }
        },
        ctl.signal,
      );
      // The answer goes on being written on the server, so a lost connection is followed by reading the stored one.
      if (!ended && !ctl.signal.aborted) setMsgs(items(await api.get(`/conversations/${id}/messages?limit=500`)));
    } catch (e) {
      if (ctl.signal.aborted) return;
      const err =
        e instanceof ApiError ? e : new ApiError(0, "stream", "The connection was lost before the answer finished.");
      if (begun && id) {
        try {
          setMsgs(items(await api.get(`/conversations/${id}/messages?limit=500`)));
          return;
        } catch {
          /* still offline */
        }
        patch((m) => ({ ...m, status: "failed", error: err }));
      } else {
        setMsgs(before);
        setText(q);
        setAttached(docIds);
        setUpErr(err);
      } // refused before anything was stored
    } finally {
      if (abort.current === ctl) setBusy(false);
      list.reload();
    }
  };
  const stopAnswer = async () => {
    try {
      await api.post(`/conversations/${cid}/stop`);
    } catch (e) {
      setUpErr(e as ApiError);
    }
  };

  const upload = async (files: FileList | null) => {
    if (!files?.length) return;
    setUploading(true);
    setUpErr(null);
    try {
      for (const f of Array.from(files)) {
        const fd = new FormData();
        fd.append("file", f);
        if (project) fd.append("project_id", project);
        const d = await api.post("/documents", fd);
        const id = d.id ?? items(d)[0]?.id;
        if (id) setAttached((a) => [...a, id]);
      }
      docs.reload();
    } catch (e) {
      setUpErr(e as ApiError);
    } finally {
      setUploading(false);
    }
  };
  const fresh = () => {
    setDrawer(false);
    setSkill("");
    setConsent(false);
    abort.current?.abort();
    router.push("/assistant");
    if (!cid) setMsgs([]);
  };
  const exportAll = (format: string) => {
    setUpErr(null);
    api.download(`/conversations/${cid}/export?format=${format}`, `conversation.${format}`).catch(setUpErr);
  };

  const historyPane = (
    <>
      <Button className="w-full" icon={Plus} onClick={fresh}>
        New chat
      </Button>
      <div className="relative my-3">
        <Search className="absolute top-3 left-3 size-4 text-muted-foreground" aria-hidden />
        <Input
          aria-label="Search conversations"
          placeholder="Search history"
          className="pl-9"
          value={term}
          onChange={(e) => setTerm(e.target.value)}
        />
      </div>
      <Load
        q={list}
        empty={
          <p className="px-2 py-4 text-sm text-muted-foreground">
            {find ? "Nothing matches." : "Your conversations will be listed here."}
          </p>
        }
      >
        {(d) => (
          <ul className="space-y-0.5">
            {items(d).map((c) => (
              <li
                key={c.id}
                className={cx("group flex items-center rounded-lg", c.id === cid ? "bg-muted" : "hover:bg-muted/60")}
              >
                <button
                  type="button"
                  className="min-w-0 flex-1 truncate rounded-lg px-3 py-2 text-left text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  onClick={() => {
                    setDrawer(false);
                    router.push(`/assistant?c=${c.id}`);
                  }}
                >
                  {c.title || "Untitled conversation"}
                </button>
                <span
                  className={cx(
                    "flex",
                    c.id !== cid && "opacity-0 group-focus-within:opacity-100 group-hover:opacity-100",
                  )}
                >
                  <IconButton label="Rename" icon={Pencil} className="size-7" onClick={() => setRename({ ...c })} />
                  <Confirm
                    iconOnly
                    icon={Trash2}
                    label="Delete"
                    title="Delete this conversation?"
                    body="Its messages are removed for good."
                    onConfirm={async () => {
                      await api.del(`/conversations/${c.id}`);
                      if (c.id === cid) router.push("/assistant");
                      list.reload();
                    }}
                  />
                </span>
              </li>
            ))}
          </ul>
        )}
      </Load>
    </>
  );
  const docList = items(docs.data);

  return (
    <div className="flex gap-8">
      <aside className="sticky top-24 hidden max-h-[calc(100dvh-8rem)] w-64 shrink-0 self-start overflow-y-auto xl:block">
        {historyPane}
      </aside>
      <div className="mx-auto flex min-h-[calc(100dvh-8rem)] w-full max-w-3xl min-w-0 flex-col">
        <div className="mb-4 flex items-center gap-2">
          <h1 className="min-w-0 flex-1 truncate font-heading text-xl font-semibold">
            {title || "AI research assistant"}
          </h1>
          <IconButton label="Conversations" icon={History} className="xl:hidden" onClick={() => setDrawer(true)} />
          {msgs.length > 0 && cid && (
            <Select
              aria-label="Export conversation"
              className="h-9 w-auto text-sm"
              placeholder="Export"
              value=""
              options={[
                { value: "docx", label: "Word" },
                { value: "pdf", label: "PDF" },
                { value: "md", label: "Markdown" },
              ]}
              onChange={(e) => e.target.value && exportAll(e.target.value)}
            />
          )}
        </div>
        <div className="flex-1 space-y-8 pb-8" aria-live="off">
          {ai.data?.demo ? (
            <Notice tone="warn" title="Demo mode">
              Replies here are samples that show how the assistant works. They are not research and must not be used or
              cited. Real answers start once an administrator adds a Claude API key.
            </Notice>
          ) : (
            ai.data &&
            !ai.data.configured && (
              <Notice tone="warn" title="The assistant is not switched on yet">
                {ai.data.message}
              </Notice>
            )
          )}
          {loading ? (
            <Skeleton rows={5} />
          ) : loadErr ? (
            <ErrorNote error={loadErr} />
          ) : !msgs.length ? (
            <div className="py-10">
              <Sparkles className="mb-4 size-7 text-primary" strokeWidth={1.5} aria-hidden />
              <p className="font-heading text-2xl font-semibold">What are you working on?</p>
              <p className="mt-2 max-w-xl text-muted-foreground">
                Ask in your own words. NexScholar picks the research skills that fit, or you can choose one below. Link
                a project so it knows your questions and methods.
              </p>
              {skill && (
                <div className="mt-6 grid gap-2">
                  {(items(skills.data).find((s) => s.id === skill)?.example_prompts ?? [])
                    .slice(0, 4)
                    .map((p: any, i: number) => (
                      <button
                        key={i}
                        type="button"
                        onClick={() => setText(p)}
                        className="rounded-lg border border-border bg-card px-4 py-3 text-left text-sm hover:border-primary"
                      >
                        {p}
                      </button>
                    ))}
                </div>
              )}
            </div>
          ) : (
            msgs.map((m, i) => <Bubble key={i + m.status} m={m} cid={cid} project={project} demoOn={!!ai.data?.demo} />)
          )}
          <div ref={end} />
        </div>
        <div className="sticky bottom-0 bg-background pt-2 pb-4">
          <ErrorNote error={upErr} />
          <form
            onSubmit={(e) => {
              e.preventDefault();
              send();
            }}
            className="rounded-lg border border-border bg-card shadow-card p-3 shadow-sm focus-within:ring-2 focus-within:ring-ring"
          >
            {!!attached.length && (
              <ul className="mb-2 flex flex-wrap gap-1.5">
                {attached.map((id) => (
                  <li key={id} className="flex items-center gap-1.5 rounded-md bg-muted py-1 pr-1 pl-2 text-xs">
                    <FileText className="size-3.5" aria-hidden />
                    <span className="max-w-44 truncate">
                      {docList.find((d) => d.id === id)?.filename ?? "Document"}
                    </span>
                    <button
                      type="button"
                      aria-label="Remove document"
                      onClick={() => setAttached((a) => a.filter((x) => x !== id))}
                      className="rounded p-0.5 hover:bg-background"
                    >
                      <X className="size-3" />
                    </button>
                  </li>
                ))}
              </ul>
            )}
            <div className="flex items-end gap-2">
              <textarea
                aria-label="Message"
                rows={3}
                value={text}
                placeholder="Ask about your research"
                onChange={(e) => setText(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                    e.preventDefault();
                    send();
                  }
                }}
                className="max-h-60 w-full resize-none bg-transparent px-1 text-[15px] leading-relaxed outline-none placeholder:text-muted-foreground/70"
              />
              {running ? (
                <Button size="sm" variant="outline" icon={Square} disabled={!cid} onClick={stopAnswer}>
                  Stop
                </Button>
              ) : (
                <button
                  type="submit"
                  aria-label="Send"
                  disabled={!text.trim()}
                  className="inline-flex size-9 items-center justify-center rounded-lg bg-primary text-primary-foreground outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:opacity-40"
                >
                  <ArrowUp className="size-4" />
                </button>
              )}
            </div>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <IconButton label="Attach documents" icon={Paperclip} onClick={() => setPicker(true)} />
              <Select
                aria-label="Skill"
                className="h-9 w-0 min-w-28 flex-1 text-sm sm:w-auto sm:max-w-56 sm:flex-none"
                placeholder="Choose skills for me"
                options={items(skills.data)
                  .filter((s) => s.available)
                  .map((s) => ({ value: s.id, label: s.name }))}
                value={skill}
                onChange={(e) => setSkill(e.target.value)}
              />
              <Select
                aria-label="Project"
                className="h-9 w-0 min-w-28 flex-1 text-sm sm:w-auto sm:max-w-56 sm:flex-none"
                placeholder="No project"
                options={projects.options}
                value={project}
                disabled={busy}
                onChange={async (e) => {
                  const v = e.target.value;
                  setProject(v);
                  if (cid) {
                    try {
                      await api.patch(`/conversations/${cid}`, { project_id: v || null });
                    } catch (x) {
                      setUpErr(x as ApiError);
                    }
                  }
                }}
              />
              <label
                className="flex items-center gap-1.5 text-xs text-muted-foreground"
                title="Look up papers and DOIs in academic indexes while answering"
              >
                <input
                  type="checkbox"
                  className="size-3.5 accent-primary"
                  checked={online}
                  onChange={(e) => setOnline(e.target.checked)}
                />
                Search indexes
              </label>
            </div>
          </form>
          <p className="mt-2 text-center text-xs text-muted-foreground">
            Check important claims against the original source before you rely on them.
          </p>
        </div>
      </div>
      <Modal open={drawer} onClose={() => setDrawer(false)} title="Conversations">
        {historyPane}
      </Modal>
      <Modal open={!!rename} onClose={() => setRename(null)} title="Rename conversation">
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            try {
              await api.patch(`/conversations/${rename.id}`, { title: rename.title });
              if (rename.id === cid) setTitle(rename.title);
              setRename(null);
              list.reload();
            } catch (x) {
              setRename({ ...rename, err: x });
            }
          }}
        >
          <Input
            aria-label="Title"
            autoFocus
            required
            maxLength={200}
            value={rename?.title ?? ""}
            onChange={(e) => setRename({ ...rename, title: e.target.value })}
          />
          <div className="mt-3">
            <ErrorNote error={rename?.err} />
          </div>
          <div className="mt-5 flex justify-end">
            <Button type="submit">Save</Button>
          </div>
        </form>
      </Modal>
      <Modal open={picker} onClose={() => setPicker(false)} title="Attach documents">
        <div className="rounded-lg bg-muted p-4">
          <CheckBox
            checked={consent}
            onChange={(e) => setConsent(e.target.checked)}
            label="Send the documents I attach in this conversation to Anthropic's Claude so it can read them."
          />
        </div>
        <label className="my-4 flex cursor-pointer items-center justify-center rounded-lg border border-dashed border-border px-4 py-6 text-sm hover:bg-muted">
          {uploading ? "Uploading…" : "Upload PDF, Word, Excel, CSV, PowerPoint or text"}
          <input
            type="file"
            multiple
            className="sr-only"
            accept=".pdf,.docx,.xlsx,.csv,.pptx,.txt"
            disabled={uploading}
            onChange={(e) => {
              upload(e.target.files);
              e.target.value = "";
            }}
          />
        </label>
        <ErrorNote error={upErr} />
        <ul className="mt-3 max-h-64 space-y-1 overflow-y-auto">
          {docList.map((d) => (
            <li key={d.id}>
              <label className="flex items-center gap-3 rounded-lg px-2 py-2 text-sm hover:bg-muted">
                <input
                  type="checkbox"
                  className="size-4 accent-primary"
                  checked={attached.includes(d.id)}
                  onChange={(e) => setAttached((a) => (e.target.checked ? [...a, d.id] : a.filter((x) => x !== d.id)))}
                />
                <span className="truncate">{d.filename ?? d.title}</span>
              </label>
            </li>
          ))}
        </ul>
        <div className="mt-5 flex justify-end">
          <Button disabled={!!attached.length && !consent} onClick={() => setPicker(false)}>
            Done
          </Button>
        </div>
      </Modal>
    </div>
  );
}
export default function Page() {
  return (
    <Suspense fallback={<Skeleton rows={5} />}>
      <Assistant />
    </Suspense>
  );
}
