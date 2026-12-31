"use client";
import { use, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import {
  Archive,
  ArchiveRestore,
  CalendarRange,
  Handshake,
  PenLine,
  Pencil,
  Plus,
  Sparkles,
  Trash2,
} from "lucide-react";
import {
  type AnswerOf,
  api,
  ApiError,
  type BodyOf,
  items,
  type Shape,
  useAction,
  useApi,
} from "@/components/app/client";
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
  LinkButton,
  Load,
  Modal,
  Notice,
  PageHeader,
  Select,
  Status,
  Tabs,
  Textarea,
} from "@/components/app/kit";
import { Markdown } from "@/components/app/markdown";
import { MILESTONE_STATUSES, PROJECT_STATUSES } from "@/components/app/project-fields";
import { DocumentList } from "@/components/app/documents";
import { ACCESS, History, isReviewer, Reports, Submissions } from "@/components/app/together";
import { date, dateTime, fromLines, label, personName, toLines, toPerson, type Person } from "@/components/app/format";

type FieldDef = {
  name: string;
  label: string;
  type?: "text" | "area" | "date" | "number" | "select" | "check" | "lines" | "people";
  required?: boolean;
  options?: { value: string; label: string }[];
  hint?: string;
};
const blank = (fields: FieldDef[]) =>
  Object.fromEntries(
    fields.map((f) => [f.name, f.type === "check" ? false : f.type === "select" ? f.options![0].value : ""]),
  );
type Kind = "references" | "notes" | "findings" | "milestones";
type RowOf<K extends Kind> = AnswerOf<`/projects/${string}/${K}`>["items"][number];
type Values = Record<string, string | boolean>;
function pack(fields: FieldDef[], v: Values) {
  return Object.fromEntries(
    fields.map((f) => [
      f.name,
      f.type === "lines"
        ? fromLines(String(v[f.name]))
        : f.type === "people"
          ? fromLines(String(v[f.name])).map(toPerson)
          : f.type === "number"
            ? v[f.name] === ""
              ? null
              : Number(v[f.name])
            : f.type === "date"
              ? v[f.name] || null
              : v[f.name],
    ]),
  );
}
function unpack(fields: FieldDef[], row: object): Values {
  const r = row as Record<string, string | null | undefined>;
  return Object.fromEntries(
    fields.map((f) => [
      f.name,
      f.type === "lines"
        ? toLines(r[f.name] as unknown as string[])
        : f.type === "people"
          ? ((r[f.name] ?? []) as Person[])
              .map((p: Person) => (p.given ? `${p.family}, ${p.given}` : p.family))
              .join("\n")
          : f.type === "check"
            ? !!r[f.name]
            : (r[f.name] ?? ""),
    ]),
  );
}

/** List, add, edit and delete for one kind of project record. */
function Records<K extends Kind>({
  project,
  kind,
  noun,
  fields,
  render,
  owner,
  editor,
  empty,
}: {
  project: string;
  kind: K;
  noun: string;
  fields: FieldDef[];
  render: (r: RowOf<K>, reload: () => void) => React.ReactNode;
  owner: boolean;
  editor?: boolean;
  empty: string;
}) {
  const base = `/projects/${project}/${kind as Kind}` as const;
  const q = useApi(`${base}?limit=100`),
    edits = owner || !!editor;
  const [edit, setEdit] = useState<{ id?: string; v: Values } | null>(null);
  const save = useAction(async () => {
    if (!edit) return;
    const b = pack(fields, edit.v) as never; // The fields of each kind are listed where it is shown.
    if (edit.id) await api.patch(`${base}/${edit.id}`, b);
    else await api.post(base, b);
    setEdit(null);
    q.reload();
  });
  const set = (n: string, x: string | boolean) => edit && setEdit({ ...edit, v: { ...edit.v, [n]: x } });
  return (
    <Card
      title={label(kind)}
      actions={
        edits && (
          <Button
            size="sm"
            icon={Plus}
            onClick={() => {
              save.setError(null);
              setEdit({ v: blank(fields) });
            }}
          >
            Add {noun}
          </Button>
        )
      }
    >
      <Load q={q} empty={<Empty title={`No ${kind} yet`}>{empty}</Empty>}>
        {(d) => (
          <ul className="-my-4 divide-y divide-border">
            {items(d).map((r) => (
              <li key={r.id} className="flex items-start gap-3 py-4">
                <div className="min-w-0 flex-1">{render(r as RowOf<K>, q.reload)}</div>
                {edits && (
                  <div className="flex">
                    <IconButton
                      label={`Edit ${noun}`}
                      icon={Pencil}
                      onClick={() => {
                        save.setError(null);
                        setEdit({ id: r.id, v: unpack(fields, r) });
                      }}
                    />
                    {owner && (
                      <Confirm
                        iconOnly
                        icon={Trash2}
                        label={`Delete ${noun}`}
                        title={`Delete this ${noun}?`}
                        body={r.title}
                        confirmLabel="Delete"
                        onConfirm={async () => {
                          await api.del(`${base}/${r.id}`);
                          q.reload();
                        }}
                      />
                    )}
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </Load>
      <Modal open={!!edit} onClose={() => setEdit(null)} title={edit?.id ? `Edit ${noun}` : `Add ${noun}`} wide>
        {edit && (
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              save.run();
            }}
          >
            {fields.map((f) =>
              f.type === "check" ? (
                <Check
                  key={f.name}
                  label={f.label}
                  checked={!!edit.v[f.name]}
                  onChange={(e) => set(f.name, e.target.checked)}
                />
              ) : (
                <Field key={f.name} label={f.label} hint={f.hint}>
                  {f.type === "area" || f.type === "lines" || f.type === "people" ? (
                    <Textarea
                      rows={f.type === "area" ? 6 : 3}
                      required={f.required}
                      value={String(edit.v[f.name])}
                      onChange={(e) => set(f.name, e.target.value)}
                    />
                  ) : f.type === "select" ? (
                    <Select
                      options={f.options!}
                      value={String(edit.v[f.name])}
                      onChange={(e) => set(f.name, e.target.value)}
                    />
                  ) : (
                    <Input
                      type={f.type ?? "text"}
                      required={f.required}
                      value={String(edit.v[f.name])}
                      onChange={(e) => set(f.name, e.target.value)}
                    />
                  )}
                </Field>
              ),
            )}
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

function Overview({ p, owner, reload }: { p: Shape<"ProjectDetail">; owner: boolean; reload: () => void }) {
  const init = () => ({
    title: p.title,
    domain: p.domain ?? "",
    status: p.status,
    abstract: p.abstract ?? "",
    methodology: p.methodology ?? "",
    objectives: toLines(p.objectives),
    questions: toLines(p.questions),
    hypotheses: toLines(p.hypotheses),
    share_progress: !!p.share_progress,
  });
  const [f, setF] = useState(init),
    [saved, setSaved] = useState(false);
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- the form follows the saved record
    setF(init());
  }, [p.updated_at]); // eslint-disable-line react-hooks/exhaustive-deps
  const save = useAction(async () => {
    await api.patch(`/projects/${p.id}`, {
      ...f,
      status: f.status as BodyOf<`/projects/${string}`, "patch">["status"],
      objectives: fromLines(f.objectives),
      questions: fromLines(f.questions),
      hypotheses: fromLines(f.hypotheses),
    });
    setSaved(true);
    reload();
  });
  const bind = (k: keyof ReturnType<typeof init>) => ({
    value: String(f[k]),
    disabled: !owner,
    onChange: (e: { target: { value: string } }) => {
      setSaved(false);
      setF({ ...f, [k]: e.target.value });
    },
  });
  return (
    <Card>
      <form
        className="space-y-5"
        onSubmit={(e) => {
          e.preventDefault();
          save.run();
        }}
      >
        <div className="grid gap-4 sm:grid-cols-[1fr_14rem_10rem]">
          <Field label="Title">
            <Input required {...bind("title")} />
          </Field>
          <Field label="Research domain">
            <Input {...bind("domain")} />
          </Field>
          <Field label="Status">
            <Select options={PROJECT_STATUSES} {...bind("status")} />
          </Field>
        </div>
        <Field label="Abstract">
          <Textarea rows={5} {...bind("abstract")} />
        </Field>
        <div className="grid gap-4 lg:grid-cols-3">
          <Field label="Research objectives" hint="One per line">
            <Textarea rows={6} {...bind("objectives")} />
          </Field>
          <Field label="Research questions" hint="One per line">
            <Textarea rows={6} {...bind("questions")} />
          </Field>
          <Field label="Hypotheses" hint="One per line">
            <Textarea rows={6} {...bind("hypotheses")} />
          </Field>
        </div>
        <Field label="Methodology">
          <Textarea rows={6} {...bind("methodology")} />
        </Field>
        {owner && (
          <Check
            label="Let the administrators of my university or department see my progress figures. They never see the text."
            checked={f.share_progress}
            onChange={(e) => {
              setSaved(false);
              setF({ ...f, share_progress: e.target.checked });
            }}
          />
        )}
        <ErrorNote error={save.error} />
        {owner && (
          <div className="flex items-center justify-end gap-3">
            {saved && (
              <span role="status" className="text-sm text-muted-foreground">
                Saved
              </span>
            )}
            <Button type="submit" pending={save.pending}>
              Save changes
            </Button>
          </div>
        )}
      </form>
    </Card>
  );
}

function Supervision({ id, owner, access }: { id: string; owner: boolean; access: string }) {
  const q = useApi(owner ? `/projects/${id}/supervisors` : null),
    fb = useApi(`/projects/${id}/feedback`);
  const [email, setEmail] = useState(""),
    [role, setRole] = useState("supervisor");
  const [mail, setMail] = useState("");
  const add = useAction(async () => {
    const r = await api.post(`/projects/${id}/supervisors`, { email, role: role as "supervisor" | "co_supervisor" });
    setEmail("");
    setMail(r.email_delivery);
    q.reload();
  });
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      {owner && (
        <Card
          title="Who can see this project"
          description="A supervisor sees nothing until you invite them here. You can remove access at any time. A co-supervisor can comment and ask for a revision, but not approve."
        >
          <form
            className="grid gap-2 sm:grid-cols-[1fr_auto]"
            onSubmit={(e) => {
              e.preventDefault();
              add.run();
            }}
          >
            <Input
              type="email"
              required
              className="sm:col-span-2"
              aria-label="Supervisor email"
              placeholder="supervisor@university.edu"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
            <Select
              aria-label="Role"
              options={[
                { value: "supervisor", label: "Supervisor" },
                { value: "co_supervisor", label: "Co-supervisor" },
              ]}
              value={role}
              onChange={(e) => setRole(e.target.value)}
            />
            <Button type="submit" pending={add.pending}>
              Give access
            </Button>
          </form>
          <div className="my-3">
            <ErrorNote error={add.error} />
            {mail && (
              <Notice tone={/fail|not_conf/.test(mail) ? "warn" : "good"}>
                {/fail|not_conf/.test(mail)
                  ? "The invitation is saved, but no email could be sent. Ask your supervisor to sign in with this address and open Supervisor Collaboration."
                  : "Invited. They will get access once they accept."}
              </Notice>
            )}
          </div>
          <Load q={q} empty={<p className="text-sm text-muted-foreground">Nobody else has access.</p>}>
            {(d) => (
              <ul className="divide-y divide-border">
                {items(d).map((s) => (
                  <li key={s.id} className="flex items-center gap-3 py-3 text-sm">
                    <span className="min-w-0 flex-1 truncate">
                      {s.supervisor_name ?? s.invited_email}
                      <span className="block text-muted-foreground">{ACCESS[s.role]}</span>
                    </span>
                    <Status value={s.status} />
                    {["invited", "active"].includes(s.status) && (
                      <Confirm
                        label="Remove"
                        title="Remove access?"
                        body="They will no longer see this project or its chapters."
                        onConfirm={async () => {
                          await api.del(`/projects/${id}/supervisors/${s.id}`);
                          q.reload();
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
      <Card title="Supervisor feedback">
        <Load
          q={fb}
          empty={
            <Empty title="No feedback yet">
              Comments on the project appear here. Comments on a chapter appear beside that chapter.
            </Empty>
          }
        >
          {(d) => (
            <ul className="-my-4 divide-y divide-border">
              {items(d).map((f) => (
                <li key={f.id} className="py-4">
                  <div className="mb-1.5 flex flex-wrap items-center gap-2 text-sm">
                    <strong>{f.author_name}</strong>
                    <Badge>{label(f.area)}</Badge>
                    {f.kind === "revision_request" && <Badge tone="warn">Revision requested</Badge>}
                    {f.resolved && <Badge tone="good">Resolved</Badge>}
                    <span className="text-muted-foreground">{dateTime(f.created_at)}</span>
                  </div>
                  <p className="text-sm leading-relaxed whitespace-pre-wrap">{f.body}</p>
                  {owner && !f.resolved && (
                    <Button
                      size="sm"
                      variant="ghost"
                      className="mt-1 -ml-3"
                      onClick={async () => {
                        await api.patch(`/projects/${id}/feedback/${f.id}`, { resolved: true }).catch(() => {});
                        fb.reload();
                      }}
                    >
                      Mark as resolved
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Load>
      </Card>
      <Submissions project={id} />
      <Reports project={id} access={access} />
    </div>
  );
}

const tabs = [
  "overview",
  "literature",
  "documents",
  "notes",
  "findings",
  "conversations",
  "milestones",
  "supervision",
  "history",
].map((id) => ({ id, label: label(id) }));

export default function Project({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const router = useRouter();
  const q = useApi(`/projects/${id}`);
  const sp = useSearchParams(),
    [tab, setTab] = useState(sp.get("tab") ?? "overview");
  const [err, setErr] = useState<ApiError | null>(null);
  const chats = useApi(tab === "conversations" ? `/conversations?project_id=${id}&limit=100` : null);
  return (
    <Load page={{ href: "/projects", label: "Projects" }} q={q}>
      {(p) => {
        const owner = p.access === "owner",
          editor = p.access === "editor",
          reviewer = isReviewer(p.access),
          home = owner
            ? { href: "/projects", label: "Projects" }
            : reviewer
              ? { href: "/supervisor", label: "Supervisor Collaboration" }
              : { href: `/collaboration/${id}`, label: "Research Collaboration" };
        const archived = p.status === "archived";
        return (
          <>
            <PageHeader
              back={home}
              title={p.title}
              description={p.domain}
              actions={
                owner && (
                  <>
                    <LinkButton href={`/assistant?project=${id}`} icon={Sparkles}>
                      Ask about this project
                    </LinkButton>
                    <LinkButton href={`/thesis/${id}`} variant="outline" icon={PenLine}>
                      Thesis
                    </LinkButton>
                    <LinkButton href={`/planner/${id}`} variant="outline" icon={CalendarRange}>
                      Plan
                    </LinkButton>
                    <LinkButton href={`/collaboration/${id}`} variant="outline" icon={Handshake}>
                      Team
                    </LinkButton>
                    <Button
                      variant="outline"
                      icon={archived ? ArchiveRestore : Archive}
                      onClick={async () => {
                        try {
                          await api.patch(`/projects/${id}`, { status: archived ? "active" : "archived" });
                          q.reload();
                        } catch (e) {
                          setErr(e as ApiError);
                        }
                      }}
                    >
                      {archived ? "Restore" : "Archive"}
                    </Button>
                    <Confirm
                      size="md"
                      icon={Trash2}
                      label="Delete"
                      title="Delete this project?"
                      body={
                        <>
                          This permanently deletes <strong>{p.title}</strong>, with its notes, milestones, findings,
                          references and thesis chapters. Archive it instead if you may need it again.
                        </>
                      }
                      confirmLabel="Delete permanently"
                      onConfirm={async () => {
                        await api.del(`/projects/${id}`);
                        router.push("/projects");
                      }}
                    />
                  </>
                )
              }
            />
            <ErrorNote error={err} />
            {!owner && (
              <div className="mb-6">
                <Notice>
                  {reviewer
                    ? `You are viewing this project as a ${ACCESS[p.access].toLowerCase()}.`
                    : editor
                      ? "You work on this project as an editor. The owner decides about access, submission and deletion."
                      : "You can read this project."}
                </Notice>
              </div>
            )}
            <Tabs
              tabs={tabs.filter(
                (t) =>
                  owner ||
                  (t.id === "supervision" ? reviewer : t.id === "documents" ? !reviewer : t.id !== "conversations"),
              )}
              value={tab}
              onChange={setTab}
            />
            {tab === "overview" && <Overview p={p} owner={owner} reload={q.reload} />}
            {tab === "documents" && <DocumentList projectId={id} />}
            {tab === "literature" && (
              <Records
                key="r"
                project={id}
                kind="references"
                noun="reference"
                owner={owner}
                editor={editor}
                empty="Save papers from the literature search, or add one by hand."
                fields={[
                  { name: "title", label: "Title", required: true },
                  { name: "authors", label: "Authors", type: "people", hint: "One per line, as Family, Given" },
                  { name: "year", label: "Year", type: "number" },
                  { name: "venue", label: "Journal or venue" },
                  { name: "volume", label: "Volume" },
                  { name: "issue", label: "Issue" },
                  { name: "pages", label: "Pages" },
                  { name: "publisher", label: "Publisher" },
                  { name: "doi", label: "DOI" },
                  { name: "url", label: "Link" },
                  { name: "notes", label: "Your notes", type: "area" },
                ]}
                render={(r) => (
                  <>
                    <p className="font-medium">{r.title}</p>
                    <p className="mt-1 text-sm text-muted-foreground">
                      {[r.authors.map(personName).join(", "), r.year, r.venue].filter(Boolean).join(" · ")}
                    </p>
                    <p className="mt-1.5 flex flex-wrap items-center gap-2 text-sm">
                      <Status value={r.verification_status} />
                      {r.doi && (
                        <a
                          className="underline underline-offset-2"
                          href={`https://doi.org/${r.doi}`}
                          target="_blank"
                          rel="noopener noreferrer"
                        >
                          {r.doi}
                        </a>
                      )}
                      <span className="text-muted-foreground">
                        {r.source && r.source !== "manual" ? `From ${r.source}` : ""}
                        {r.retrieved_at ? `, ${date(r.retrieved_at)}` : ""}
                      </span>
                    </p>
                    {r.notes && <p className="mt-2 text-sm whitespace-pre-wrap">{r.notes}</p>}
                  </>
                )}
              />
            )}
            {tab === "notes" && (
              <Records
                key="n"
                project={id}
                kind="notes"
                noun="note"
                owner={owner}
                editor={editor}
                empty="Keep reading notes, meeting notes and ideas here."
                fields={[
                  { name: "title", label: "Title", required: true },
                  { name: "content", label: "Note", type: "area" },
                  ...(owner
                    ? [
                        { name: "shared_with_supervisors", label: "Share with my supervisors", type: "check" as const },
                        { name: "shared_with_team", label: "Share with my team", type: "check" as const },
                      ]
                    : []),
                ]}
                render={(r) => (
                  <>
                    <p className="flex flex-wrap items-center gap-2 font-medium">
                      {r.title}
                      {r.shared_with_supervisors && <Badge>Shared with supervisors</Badge>}
                      {r.shared_with_team && <Badge>Shared with the team</Badge>}
                    </p>
                    <div className="mt-2">
                      <Markdown text={r.content ?? ""} />
                    </div>
                    <p className="mt-2 text-xs text-muted-foreground">{dateTime(r.updated_at)}</p>
                  </>
                )}
              />
            )}
            {tab === "findings" && (
              <Records
                key="f"
                project={id}
                kind="findings"
                noun="finding"
                owner={owner}
                editor={editor}
                empty="Record a result yourself, or save one from the assistant or a statistical analysis."
                fields={[
                  { name: "title", label: "Title", required: true },
                  { name: "content", label: "Details", type: "area" },
                ]}
                render={(r) => (
                  <>
                    <p className="flex flex-wrap items-center gap-2 font-medium">
                      {r.title}
                      <Badge tone={r.origin === "ai" ? "info" : r.origin === "computation" ? "info" : "neutral"}>
                        {r.origin === "ai"
                          ? "AI suggestion"
                          : r.origin === "computation"
                            ? "Computed"
                            : "Written by the researcher"}
                      </Badge>
                    </p>
                    <div className="mt-2">
                      <Markdown text={r.content ?? ""} />
                    </div>
                  </>
                )}
              />
            )}
            {tab === "milestones" && (
              <Records
                key="m"
                project={id}
                kind="milestones"
                noun="milestone"
                owner={owner}
                editor={editor}
                empty="Plan the steps to submission with dates."
                fields={[
                  { name: "title", label: "Title", required: true },
                  { name: "description", label: "Description", type: "area" },
                  { name: "due_date", label: "Due", type: "date" },
                  { name: "status", label: "Status", type: "select", options: MILESTONE_STATUSES },
                ]}
                render={(r) => {
                  const late = r.due_date && r.status !== "done" && new Date(r.due_date + "T23:59:59") < new Date();
                  return (
                    <>
                      <p className="flex flex-wrap items-center gap-2 font-medium">
                        {r.title}
                        <Badge
                          tone={
                            r.status === "done"
                              ? "good"
                              : late
                                ? "bad"
                                : r.status === "in_progress"
                                  ? "warn"
                                  : "neutral"
                          }
                        >
                          {late
                            ? "Overdue"
                            : (MILESTONE_STATUSES.find((s) => s.value === r.status)?.label ?? label(r.status))}
                        </Badge>
                      </p>
                      {r.description && (
                        <p className="mt-1 text-sm whitespace-pre-wrap text-muted-foreground">{r.description}</p>
                      )}
                      {r.due_date && <p className="mt-1 text-sm text-muted-foreground">Due {date(r.due_date)}</p>}
                    </>
                  );
                }}
              />
            )}
            {tab === "conversations" && (
              <Card title="Conversations">
                <Load
                  q={chats}
                  empty={
                    <Empty
                      title="No conversations yet"
                      action={<LinkButton href={`/assistant?project=${id}`}>Start one</LinkButton>}
                    />
                  }
                >
                  {(d) => (
                    <ul className="-my-3 divide-y divide-border">
                      {items(d).map((c) => (
                        <li key={c.id}>
                          <Link
                            className="flex justify-between gap-4 py-3 text-sm hover:text-primary"
                            href={`/assistant?c=${c.id}`}
                          >
                            <span className="truncate">{c.title}</span>
                            <span className="text-muted-foreground">{date(c.last_message_at)}</span>
                          </Link>
                        </li>
                      ))}
                    </ul>
                  )}
                </Load>
              </Card>
            )}
            {tab === "supervision" && <Supervision id={id} owner={owner} access={p.access} />}
            {tab === "history" && <History project={id} owner={owner} />}
          </>
        );
      }}
    </Load>
  );
}
