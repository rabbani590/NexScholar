"use client";
import { use, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { CalendarRange, Download, FileUp, FolderKanban, MessageSquare, PenLine, Plus, Trash2 } from "lucide-react";
import { type AnswerOf, api, type BodyOf, items, type Shape, useAction, useApi } from "@/components/app/client";
import {
  Badge,
  Button,
  Card,
  Confirm,
  Empty,
  ErrorNote,
  Field,
  IconButton,
  Input,
  LinkButton,
  Load,
  Modal,
  Notice,
  PageHeader,
  Pager,
  Select,
  Status,
  Table,
  Tabs,
  Textarea,
} from "@/components/app/kit";
import { ACCESS, History } from "@/components/app/together";
import { useMe } from "@/components/app/session";
import { bytes, date, dateTime } from "@/components/app/format";
import { cn } from "@/lib/utils";

type Team = AnswerOf<`/projects/${string}/team`>;
type Role = "editor" | "viewer";

const ROLES = [
  { value: "editor", label: "Editor: writes and uploads" },
  { value: "viewer", label: "Viewer: reads and discusses" },
];

function Members({ id, d, reload }: { id: string; d: Team; reload: () => void }) {
  const { me } = useMe(),
    router = useRouter(),
    [f, setF] = useState({ email: "", role: "editor" as Role }),
    [mail, setMail] = useState(""),
    owner = d.access === "owner";
  const add = useAction(async () => {
    setMail("");
    const r = await api.post(`/projects/${id}/team`, f);
    setF({ ...f, email: "" });
    setMail(r.email_delivery);
    reload();
  });
  const role = useAction(async (m: string, r: Role) => {
    await api.patch(`/projects/${id}/team/${m}`, { role: r });
    reload();
  });
  return (
    <Card
      title="Team"
      description={
        owner
          ? "An editor can change chapters, notes and references and add files. Only you can invite, submit, delete and use AI on the thesis."
          : undefined
      }
    >
      {owner && (
        <>
          <form
            className="grid gap-3 sm:grid-cols-[1fr_16rem_auto]"
            onSubmit={(e) => {
              e.preventDefault();
              add.run();
            }}
          >
            <Input
              type="email"
              required
              aria-label="Email"
              placeholder="colleague@university.edu"
              value={f.email}
              onChange={(e) => setF({ ...f, email: e.target.value })}
            />
            <Select
              aria-label="Role"
              options={ROLES}
              value={f.role}
              onChange={(e) => setF({ ...f, role: e.target.value as Role })}
            />
            <Button type="submit" pending={add.pending}>
              Invite
            </Button>
          </form>
          <div className="my-3">
            <ErrorNote error={add.error ?? role.error} />
            {mail && (
              <Notice tone={/fail|not_conf/.test(mail) ? "warn" : "good"}>
                {/fail|not_conf/.test(mail)
                  ? "The invitation is saved, but no email could be sent. Ask them to sign in with this address and open Research Collaboration."
                  : "Invited. They get access once they accept."}
              </Notice>
            )}
          </div>
        </>
      )}
      <ul className="divide-y divide-border text-sm">
        <li className="flex items-center gap-3 py-3">
          <span className="flex-1 font-medium">{d.owner.name}</span>
          <Badge>Owner</Badge>
        </li>
        {items(d).map((m) => (
          <li key={m.id} className="flex flex-wrap items-center gap-3 py-3">
            <span className="min-w-40 flex-1">
              <span className="font-medium">{m.name ?? m.invited_email}</span>
              {m.status === "active" && <span className="block text-muted-foreground">Since {date(m.joined_at)}</span>}
            </span>
            {m.status === "invited" && <Status value="invited" />}
            {owner ? (
              <Select
                aria-label={`Role of ${m.name ?? m.invited_email}`}
                className="w-32"
                options={[
                  { value: "editor", label: "Editor" },
                  { value: "viewer", label: "Viewer" },
                ]}
                value={m.role}
                onChange={(e) => role.run(m.id, e.target.value as Role)}
              />
            ) : (
              <Badge>{ACCESS[m.role]}</Badge>
            )}
            {(owner || m.user_id === me.id) && (
              <Confirm
                label={owner ? "Remove" : "Leave"}
                title={owner ? "Remove this person?" : "Leave this project?"}
                body="Access ends at once. What was written stays in the project."
                onConfirm={async () => {
                  await api.del(`/projects/${id}/team/${m.id}`);
                  if (owner) reload();
                  else router.push("/collaboration");
                }}
              />
            )}
          </li>
        ))}
      </ul>
    </Card>
  );
}

function Discussions({ id, owner }: { id: string; owner: boolean }) {
  const { me } = useMe(),
    base = `/projects/${id}/discussions` as const,
    [offset, setOffset] = useState(0),
    q = useApi(`${base}?limit=25&offset=${offset}`),
    [cur, setCur] = useState<string | null>(null),
    one = useApi(cur ? `${base}/${cur}` : null),
    [f, setF] = useState<BodyOf<`/projects/${string}/discussions`, "post"> | null>(null),
    [body, setBody] = useState("");
  const open = useAction(async () => {
    if (!f) return;
    const d = await api.post(base, f);
    setF(null);
    q.reload();
    setCur(d.id);
  });
  const reply = useAction(async () => {
    await api.post(`${base}/${cur}/posts`, { body });
    setBody("");
    one.reload();
    q.reload();
  });
  const close = useAction(async (closed: boolean) => {
    await api.patch(`${base}/${cur}`, { closed });
    one.reload();
    q.reload();
  });
  return (
    <div className="grid gap-6 lg:grid-cols-[22rem_1fr]">
      <Card
        flush
        title="Discussions"
        className="self-start"
        actions={
          <Button
            size="sm"
            icon={Plus}
            onClick={() => {
              open.setError(null);
              setF({ title: "", body: "", audience: "team" });
            }}
          >
            New
          </Button>
        }
      >
        <Load q={q} empty={<Empty icon={MessageSquare} title="No discussions yet" />}>
          {(d) => (
            <>
              <ul className="divide-y divide-border border-t border-border">
                {items(d).map((x) => (
                  <li key={x.id}>
                    <button
                      type="button"
                      aria-current={x.id === cur ? "true" : undefined}
                      onClick={() => {
                        setCur(x.id);
                        setBody("");
                      }}
                      className={cn(
                        "w-full px-5 py-3.5 text-left text-sm outline-none hover:bg-muted/40 focus-visible:bg-muted",
                        x.id === cur && "bg-muted/60",
                      )}
                    >
                      <span className="block font-medium">{x.title}</span>
                      <span className="text-muted-foreground">
                        {x.posts} {x.posts === 1 ? "message" : "messages"}, {date(x.last_post_at)}
                        {x.audience === "all" && ", with supervisors"}
                        {x.closed && ", closed"}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
              <Pager total={d.total} limit={25} offset={offset} onChange={setOffset} />
            </>
          )}
        </Load>
      </Card>
      {!cur ? (
        <Card>
          <p className="text-sm text-muted-foreground">Choose a discussion to read it.</p>
        </Card>
      ) : (
        <Load q={one}>
          {(d) => (
            <Card
              title={d.title}
              description={d.audience === "all" ? "Seen by the team and the supervisors." : "Seen by the team only."}
              actions={
                <>
                  {(owner || d.author_id === me.id) && (
                    <Button size="sm" variant="outline" pending={close.pending} onClick={() => close.run(!d.closed)}>
                      {d.closed ? "Open again" : "Close"}
                    </Button>
                  )}
                  {owner && (
                    <Confirm
                      label="Delete"
                      title="Delete this discussion?"
                      body="All its messages are deleted."
                      onConfirm={async () => {
                        await api.del(`${base}/${d.id}`);
                        setCur(null);
                        q.reload();
                      }}
                    />
                  )}
                </>
              }
            >
              <ul className="-mt-2 divide-y divide-border">
                {items(d).map((p) => (
                  <li key={p.id} className="py-3 text-sm">
                    <p className="flex flex-wrap items-center gap-2">
                      <strong>{p.author_name}</strong>
                      <span className="text-muted-foreground">
                        {dateTime(p.created_at)}
                        {p.edited_at && ", edited"}
                      </span>
                      {(p.author_id === me.id || owner) && (
                        <span className="ml-auto">
                          <Confirm
                            iconOnly
                            icon={Trash2}
                            label="Delete message"
                            title="Delete this message?"
                            body={p.body.slice(0, 200)}
                            confirmLabel="Delete"
                            onConfirm={async () => {
                              await api.del(`${base}/${d.id}/posts/${p.id}`);
                              one.reload();
                            }}
                          />
                        </span>
                      )}
                    </p>
                    <p className="mt-1 leading-relaxed whitespace-pre-wrap">{p.body}</p>
                  </li>
                ))}
              </ul>
              {d.closed ? (
                <p className="mt-3 text-sm text-muted-foreground">This discussion is closed.</p>
              ) : (
                <form
                  className="mt-4 space-y-3"
                  onSubmit={(e) => {
                    e.preventDefault();
                    reply.run();
                  }}
                >
                  <Textarea
                    aria-label="Your message"
                    required
                    rows={3}
                    value={body}
                    onChange={(e) => setBody(e.target.value)}
                  />
                  <ErrorNote error={reply.error ?? close.error} />
                  <Button type="submit" size="sm" pending={reply.pending}>
                    Reply
                  </Button>
                </form>
              )}
            </Card>
          )}
        </Load>
      )}
      <Modal open={!!f} onClose={() => setF(null)} title="New discussion">
        {f && (
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              open.run();
            }}
          >
            <Field label="Subject">
              <Input required maxLength={300} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} />
            </Field>
            <Field label="Message">
              <Textarea required rows={5} value={f.body} onChange={(e) => setF({ ...f, body: e.target.value })} />
            </Field>
            <Field label="Who can read it">
              <Select
                options={[
                  { value: "team", label: "The team" },
                  { value: "all", label: "The team and the supervisors" },
                ]}
                value={f.audience}
                onChange={(e) => setF({ ...f, audience: e.target.value as "team" | "all" })}
              />
            </Field>
            <ErrorNote error={open.error} />
            <div className="flex justify-end">
              <Button type="submit" pending={open.pending}>
                Open discussion
              </Button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}

function Library({ id, access }: { id: string; access: string }) {
  const base = `/projects/${id}/library` as const,
    q = useApi(`${base}?limit=100`),
    edit = access === "owner" || access === "editor",
    input = useRef<HTMLInputElement>(null),
    target = useRef<string | null>(null),
    [all, setAll] = useState<string | null>(null);
  const put = useAction(async (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("project_id", id);
    const doc = await api.post("/documents", fd);
    await api.post(target.current ? `${base}/${target.current}/versions` : base, { document_id: doc.id });
    q.reload();
  });
  const get = useAction((v: Shape<"FileVersion">) => api.download(`/documents/${v.document_id}/download`, v.filename));
  const choose = (to: string | null) => {
    target.current = to;
    input.current?.click();
  };
  const line = (v: Shape<"FileVersion">) =>
    `Version ${v.number}, ${bytes(v.size_bytes)}, ${v.author}, ${date(v.created_at)}`;
  return (
    <Card
      title="Shared library"
      description="Files the whole team can open. A new version keeps the earlier ones."
      actions={
        edit && (
          <Button size="sm" icon={FileUp} pending={put.pending} onClick={() => choose(null)}>
            Add a file
          </Button>
        )
      }
    >
      <input
        ref={input}
        type="file"
        hidden
        accept=".pdf,.docx,.xlsx,.csv,.pptx,.txt"
        onChange={(e) => {
          const x = e.target.files?.[0];
          e.target.value = "";
          if (x) put.run(x);
        }}
      />
      <ErrorNote error={put.error ?? get.error} />
      <Load
        q={q}
        empty={
          <Empty title="No files yet">Files you upload elsewhere stay private until you add them to a project.</Empty>
        }
      >
        {(d) => (
          <ul className="-my-3 divide-y divide-border">
            {items(d).map((f) => (
              <li key={f.id} className="py-3 text-sm">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="min-w-48 flex-1">
                    <span className="block font-medium">{f.name}</span>
                    {f.versions[0] ? (
                      <span className="text-muted-foreground">{line(f.versions[0])}</span>
                    ) : (
                      <span className="text-muted-foreground">Its files were deleted.</span>
                    )}
                  </span>
                  {f.versions[0] && (
                    <IconButton label={`Download ${f.name}`} icon={Download} onClick={() => get.run(f.versions[0])} />
                  )}
                  {edit && (
                    <Button size="sm" variant="outline" disabled={put.pending} onClick={() => choose(f.id)}>
                      New version
                    </Button>
                  )}
                  {f.versions.length > 1 && (
                    <Button
                      size="sm"
                      variant="ghost"
                      aria-expanded={all === f.id}
                      onClick={() => setAll(all === f.id ? null : f.id)}
                    >
                      {f.versions.length} versions
                    </Button>
                  )}
                  {access === "owner" && (
                    <Confirm
                      iconOnly
                      icon={Trash2}
                      label={`Take out ${f.name}`}
                      title="Take this out of the library?"
                      body="The files stay among the project's documents."
                      confirmLabel="Take out"
                      onConfirm={async () => {
                        await api.del(`${base}/${f.id}`);
                        q.reload();
                      }}
                    />
                  )}
                </div>
                {all === f.id && (
                  <ul className="mt-2 space-y-1 pl-4">
                    {f.versions.slice(1).map((v) => (
                      <li key={v.id} className="flex items-center gap-2 text-muted-foreground">
                        {line(v)}
                        <IconButton label={`Download version ${v.number}`} icon={Download} onClick={() => get.run(v)} />
                      </li>
                    ))}
                  </ul>
                )}
              </li>
            ))}
          </ul>
        )}
      </Load>
    </Card>
  );
}

function Contributions({ id }: { id: string }) {
  const q = useApi(`/projects/${id}/contributions`);
  return (
    <Card
      flush
      title="Contributions"
      description="Counts of what was recorded here. They do not measure ideas, and they do not decide authorship."
    >
      <Load q={q} empty={<Empty title="Nothing recorded yet" />}>
        {(d) => (
          <Table
            caption="Contributions"
            rows={items(d)}
            columns={[
              { key: "name", label: "Person" },
              { key: "chapter_versions", label: "Chapter versions", align: "right" },
              { key: "tasks_done", label: "Tasks done", align: "right" },
              { key: "files", label: "Files", align: "right" },
              { key: "references", label: "References", align: "right" },
              { key: "posts", label: "Messages", align: "right" },
            ]}
          />
        )}
      </Load>
    </Card>
  );
}

const TABS = [
  ["discussions", "Discussions"],
  ["library", "Shared library"],
  ["members", "Team"],
  ["contributions", "Contributions"],
  ["history", "History"],
].map(([id, label]) => ({ id, label }));
export default function Team({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params),
    q = useApi(`/projects/${id}/team`),
    [tab, setTab] = useState<string | null>(null);
  return (
    <Load page={{ href: "/collaboration", label: "Research Collaboration" }} q={q}>
      {(d) => {
        const owner = d.access === "owner",
          at = tab ?? (d.total ? "discussions" : "members");
        return (
          <>
            <PageHeader
              back={{ href: "/collaboration", label: "Research Collaboration" }}
              title={d.project.title}
              description={
                owner
                  ? undefined
                  : `Project of ${d.owner.name}. You are ${d.access === "editor" ? "an editor" : ACCESS[d.access]?.toLowerCase() === "viewer" ? "a viewer" : "a supervisor"}.`
              }
              actions={
                <>
                  <LinkButton variant="outline" icon={PenLine} href={`/thesis/${id}`}>
                    Chapters
                  </LinkButton>
                  <LinkButton variant="outline" icon={CalendarRange} href={`/planner/${id}`}>
                    Plan and tasks
                  </LinkButton>
                  <LinkButton variant="outline" icon={FolderKanban} href={`/projects/${id}`}>
                    Project
                  </LinkButton>
                </>
              }
            />
            <Tabs tabs={TABS} value={at} onChange={setTab} />
            {at === "members" && <Members id={id} d={d} reload={q.reload} />}
            {at === "discussions" && <Discussions id={id} owner={owner} />}
            {at === "library" && <Library id={id} access={d.access} />}
            {at === "contributions" && <Contributions id={id} />}
            {at === "history" && <History project={id} owner={owner} />}
          </>
        );
      }}
    </Load>
  );
}
