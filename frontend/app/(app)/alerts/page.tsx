"use client";
import type { Shape } from "@/lib/routes";
import { useState } from "react";
import { useSearchParams } from "next/navigation";
import { BellPlus, BellRing, BookmarkPlus, CheckCheck, RefreshCw, Trash2 } from "lucide-react";
import { api, items, qs, useAction, useApi } from "@/components/app/client";
import {
  Badge,
  Button,
  Card,
  Check,
  Confirm,
  Empty,
  ErrorNote,
  Field,
  Input,
  Load,
  Modal,
  Notice,
  PageHeader,
  Pager,
  Select,
  Tabs,
} from "@/components/app/kit";
import { cn as cx } from "@/lib/utils";
import { useProjects } from "@/components/app/session";
import { dateTime, label, num } from "@/components/app/format";

const TONE: Record<string, "neutral" | "good" | "warn" | "bad" | "info"> = {
  retraction: "bad",
  correction: "warn",
  emerging: "info",
};
const KINDS = [
  { value: "topic", label: "A topic" },
  { value: "paper", label: "One paper" },
  { value: "references", label: "References and saved papers" },
];
type Want = Shape<"WatchOut">["wants"][number];
const WANTS: Record<string, { key: Want; label: string }[]> = {
  topic: [
    { key: "paper", label: "New papers" },
    { key: "dataset", label: "New datasets" },
    { key: "emerging", label: "Emerging topics (looked at once in four weeks)" },
  ],
  paper: [
    { key: "citation", label: "New works that cite it" },
    { key: "notice", label: "Corrections and retractions" },
  ],
  references: [{ key: "notice", label: "Corrections and retractions" }],
};
const OFTEN = [
  { value: "daily", label: "Every day" },
  { value: "weekly", label: "Every week" },
  { value: "monthly", label: "Every month" },
];

function Wants({ kind, value, onChange }: { kind: string; value: Want[]; onChange: (v: Want[]) => void }) {
  return (
    <fieldset className="space-y-2">
      <legend className="mb-1.5 text-sm font-medium">Tell me about</legend>
      {WANTS[kind].map((w) => (
        <Check
          key={w.key}
          label={w.label}
          checked={value.includes(w.key)}
          onChange={(e) => onChange(e.target.checked ? [...value, w.key] : value.filter((k) => k !== w.key))}
        />
      ))}
    </fieldset>
  );
}

function NewWatch({ topic, project, done }: { topic: string; project: string; done: () => void }) {
  const projects = useProjects(),
    [f, setF] = useState({
      kind: "topic",
      query: topic,
      doi: "",
      project_id: project,
      frequency: "weekly",
      email: true,
    }),
    [wants, setWants] = useState(WANTS.topic.map((w) => w.key)),
    set = (k: string) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const save = useAction(async () => {
    await api.post("/alerts/watches", {
      ...f,
      kind: f.kind as Shape<"WatchIn">["kind"],
      frequency: f.frequency as Shape<"WatchIn">["frequency"],
      doi: f.kind === "paper" ? f.doi : null,
      query: f.kind === "topic" ? f.query : "",
      project_id: f.project_id || null,
      wants,
    });
    done();
  });
  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        save.run();
      }}
    >
      <Field label="What do you want to watch?">
        <Select
          options={KINDS}
          value={f.kind}
          onChange={(e) => {
            setF({ ...f, kind: e.target.value });
            setWants(WANTS[e.target.value].map((w) => w.key));
          }}
        />
      </Field>
      {f.kind === "topic" && (
        <Field label="Topic" hint="Use the words that papers use. These words are sent to OpenAlex.">
          <Input required minLength={3} maxLength={300} value={f.query} onChange={set("query")} />
        </Field>
      )}
      {f.kind === "paper" && (
        <Field label="DOI" hint="The DOI is sent to OpenAlex and Crossref.">
          <Input required placeholder="10.1000/abc" value={f.doi} onChange={set("doi")} />
        </Field>
      )}
      <Field
        label="Project"
        hint={
          f.kind === "references"
            ? "Without a project, all your saved papers are watched. Their DOIs are sent to OpenAlex and Crossref."
            : "Papers that the project already holds are left out."
        }
      >
        <Select
          placeholder="No project"
          options={items(projects.data).map((p) => ({ value: p.id, label: p.title }))}
          value={f.project_id}
          onChange={set("project_id")}
        />
      </Field>
      <Wants kind={f.kind} value={wants} onChange={setWants} />
      <Field label="How often">
        <Select options={OFTEN} value={f.frequency} onChange={set("frequency")} />
      </Field>
      <Check
        label="Send me an email when there is news"
        checked={f.email}
        onChange={(e) => setF({ ...f, email: e.target.checked })}
      />
      <ErrorNote error={save.error} />
      <Button type="submit" disabled={!wants.length} pending={save.pending}>
        Start watching
      </Button>
    </form>
  );
}

function News({ a, name, reload }: { a: Shape<"AlertOut">; name: string; reload: () => void }) {
  const projects = useProjects(),
    [open, setOpen] = useState(false),
    [project, setProject] = useState(""),
    [saved, setSaved] = useState("");
  const read = useAction(async () => {
    await api.post("/alerts/read", { ids: [a.id] });
    reload();
  });
  const save = useAction(async () => {
    const r = await api.post("/literature/papers", {
      project_id: project || null,
      papers: [{ ...a.paper!, retrieved_at: a.retrieved_at } as Shape<"PaperIn">],
    });
    setSaved(r.total ? "Saved to your library." : "This paper is already in your library.");
    setOpen(false);
  });
  return (
    <li className={cx("py-4", !a.read_at && "border-l-2 border-l-primary pl-4")}>
      <p className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
        <Badge tone={TONE[a.kind] ?? "neutral"}>{name}</Badge>
        {!a.read_at && <Badge tone="info">New</Badge>}
        <span>{a.watch_name}</span>
      </p>
      <h2 className="mt-1.5 leading-snug font-semibold">{a.title}</h2>
      {a.detail && <p className="mt-1 text-sm">{a.detail}</p>}
      <p className="mt-1 text-sm text-muted-foreground">
        <a
          className="break-all text-link underline underline-offset-2 hover:decoration-2"
          href={a.source_url}
          target="_blank"
          rel="noopener noreferrer"
        >
          {a.source_url}
        </a>
        . Read in {a.source_name} on {dateTime(a.retrieved_at)}
      </p>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        {a.paper &&
          a.kind !== "dataset" &&
          (saved ? (
            <span className="text-sm text-muted-foreground">{saved}</span>
          ) : (
            <Button size="sm" variant="outline" icon={BookmarkPlus} onClick={() => setOpen(true)}>
              Save paper
            </Button>
          ))}
        {!a.read_at && (
          <Button size="sm" variant="ghost" pending={read.pending} onClick={() => read.run()}>
            Mark as read
          </Button>
        )}
      </div>
      <ErrorNote error={read.error} />
      <Modal open={open} onClose={() => setOpen(false)} title="Save paper">
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            save.run();
          }}
        >
          <Field label="Save to">
            <Select
              placeholder="My library, no project"
              options={items(projects.data).map((p) => ({ value: p.id, label: p.title }))}
              value={project}
              onChange={(e) => setProject(e.target.value)}
            />
          </Field>
          <ErrorNote error={save.error} />
          <Button type="submit" pending={save.pending}>
            Save
          </Button>
        </form>
      </Modal>
    </li>
  );
}

function covered(w: Shape<"WatchOut">): string {
  const s = w.state,
    out: string[] = [];
  for (const [t, all, taken] of [
    ["papers", s.paper_matches, s.paper_shown],
    ["datasets", s.dataset_matches, s.dataset_shown],
    ["citing works", s.citation_matches, s.citation_shown],
  ] as const)
    if (all != null)
      out.push(`${num(all)} ${t} matched${all > (taken ?? all) ? `, the first ${taken} were taken` : ""}`);
  if (s.dois != null)
    out.push(
      `${num(s.found)} of ${num(s.dois)} DOIs were found in the registries${s.left_out ? `, ${num(s.left_out)} were left out` : ""}`,
    );
  return out.join(". ");
}

function Watching({ w, reload }: { w: Shape<"WatchOut">; reload: () => void }) {
  const [open, setOpen] = useState(false),
    [f, setF] = useState({ name: w.name, wants: w.wants, frequency: w.frequency, email: w.email }),
    [note, setNote] = useState("");
  const look = useAction(async () => {
    try {
      const r = await api.post(`/alerts/watches/${w.id}/check`);
      setNote(r.new ? `${r.new} new.` : "Nothing new.");
    } finally {
      reload();
    }
  });
  const save = useAction(async (body: Shape<"WatchPatch">) => {
    await api.patch(`/alerts/watches/${w.id}`, body);
    setOpen(false);
    reload();
  });
  return (
    <li className="space-y-2 py-4">
      <p className="flex flex-wrap items-center gap-2 font-semibold">
        {w.name}
        <Badge>{KINDS.find((k) => k.value === w.kind)!.label}</Badge>
        {!w.active && <Badge tone="warn">Paused</Badge>}
      </p>
      <p className="text-sm text-muted-foreground">
        {OFTEN.find((o) => o.value === w.frequency)!.label}
        {w.email ? ", with email" : ", no email"}.{" "}
        {w.checked_at ? `Last checked on ${dateTime(w.checked_at)}.` : "Not checked yet."}
        {w.active ? ` Next check after ${dateTime(w.next_check_at)}.` : ""} {covered(w)}
      </p>
      {w.problem && (
        <Notice tone="warn" title="The last check did not work">
          {w.problem} It is tried again.
        </Notice>
      )}
      <ErrorNote error={look.error ?? save.error} />
      <div className="flex flex-wrap items-center gap-2">
        <Button
          size="sm"
          variant="outline"
          icon={RefreshCw}
          pending={look.pending}
          onClick={() => {
            setNote("");
            look.run();
          }}
        >
          Check now
        </Button>
        <Button size="sm" variant="ghost" onClick={() => setOpen(true)}>
          Edit
        </Button>
        <Button size="sm" variant="ghost" onClick={() => save.run({ active: !w.active })}>
          {w.active ? "Pause" : "Resume"}
        </Button>
        <Confirm
          iconOnly
          icon={Trash2}
          label="Delete this alert"
          title={`Stop watching “${w.name}”?`}
          body="Its news is deleted as well. Papers you saved stay."
          onConfirm={async () => {
            await api.del(`/alerts/watches/${w.id}`);
            reload();
          }}
        />
        {note && (
          <span role="status" className="text-sm text-muted-foreground">
            {note}
          </span>
        )}
      </div>
      <Modal open={open} onClose={() => setOpen(false)} title="Edit alert">
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            save.run({ ...f, frequency: f.frequency as Shape<"WatchPatch">["frequency"] });
          }}
        >
          <Field label="Name">
            <Input required maxLength={300} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
          </Field>
          <Wants kind={w.kind} value={f.wants} onChange={(wants) => setF({ ...f, wants })} />
          <Field label="How often">
            <Select options={OFTEN} value={f.frequency} onChange={(e) => setF({ ...f, frequency: e.target.value })} />
          </Field>
          <Check
            label="Send me an email when there is news"
            checked={f.email}
            onChange={(e) => setF({ ...f, email: e.target.checked })}
          />
          <Button type="submit" disabled={!f.wants.length} pending={save.pending}>
            Save
          </Button>
        </form>
      </Modal>
    </li>
  );
}

export default function Alerts() {
  const sp = useSearchParams(),
    topic = sp.get("topic") ?? "",
    [tab, setTab] = useState("news"),
    [kind, setKind] = useState(""),
    [unread, setUnread] = useState(false),
    [offset, setOffset] = useState(0),
    [adding, setAdding] = useState(!!topic);
  const q = useApi(`/alerts${qs({ kind, unread: unread || "", limit: 25, offset })}`),
    w = useApi("/alerts/watches"),
    both = () => {
      q.reload();
      w.reload();
    };
  const all = useAction(async () => {
    await api.post("/alerts/read", { all: true });
    q.reload();
  });
  const d = q.data,
    watches = items(w.data);
  return (
    <>
      <PageHeader
        title="Research Alerts"
        description="Hear about new papers, citations, datasets, corrections and retractions, each with its source and the date it was read."
        actions={
          <Button icon={BellPlus} onClick={() => setAdding(true)}>
            New alert
          </Button>
        }
      />
      <Tabs
        value={tab}
        onChange={setTab}
        tabs={[
          { id: "news", label: `News${d?.unread_total ? ` (${d.unread_total} new)` : ""}` },
          { id: "watches", label: `What you watch (${watches.length})` },
        ]}
      />
      {tab === "news" ? (
        <Card>
          <div className="mb-2 flex flex-wrap items-center gap-3">
            <Select
              aria-label="Kind of news"
              className="w-auto"
              placeholder="All news"
              options={Object.entries(d?.labels ?? {}).map(([value, l]) => ({ value, label: String(l) }))}
              value={kind}
              onChange={(e) => {
                setKind(e.target.value);
                setOffset(0);
              }}
            />
            <Check
              label="Only new"
              checked={unread}
              onChange={(e) => {
                setUnread(e.target.checked);
                setOffset(0);
              }}
            />
            {!!d?.unread_total && (
              <Button size="sm" variant="ghost" icon={CheckCheck} pending={all.pending} onClick={() => all.run()}>
                Mark all as read
              </Button>
            )}
          </div>
          <ErrorNote error={all.error} />
          <Load
            q={q}
            empty={
              <Empty
                icon={BellRing}
                title={watches.length ? "No news yet" : "You watch nothing yet"}
                action={
                  watches.length ? undefined : (
                    <Button icon={BellPlus} onClick={() => setAdding(true)}>
                      New alert
                    </Button>
                  )
                }
              >
                {watches.length
                  ? "The first check of a new alert runs within a few hours. You can also check now, under What you watch."
                  : "Name a topic, a paper or the references of a project."}
              </Empty>
            }
          >
            {(x) => (
              <>
                <ul className="divide-y divide-border">
                  {x.items.map((a) => (
                    <News key={a.id} a={a} name={x.labels[a.kind] ?? label(a.kind)} reload={q.reload} />
                  ))}
                </ul>
                <Pager total={x.total} limit={25} offset={offset} onChange={setOffset} />
              </>
            )}
          </Load>
        </Card>
      ) : (
        <Card>
          {w.data && !w.data.email_ready && watches.some((x) => x.email) && (
            <Notice tone="warn">Email is not set up on this server, so news only appears here.</Notice>
          )}
          <Load q={w} empty={<Empty icon={BellRing} title="You watch nothing yet" />}>
            {(x) => (
              <>
                <ul className="divide-y divide-border">
                  {x.items.map((y) => (
                    <Watching key={y.id} w={y} reload={both} />
                  ))}
                </ul>
                <p className="mt-3 text-sm text-muted-foreground">
                  You use {x.total} of {x.most} alerts. News comes from OpenAlex and Crossref. A quiet alert does not
                  prove that nothing happened, because services list some works late or not at all.
                </p>
              </>
            )}
          </Load>
        </Card>
      )}
      <Modal open={adding} onClose={() => setAdding(false)} title="New alert">
        <NewWatch
          topic={topic}
          project={sp.get("project") ?? ""}
          done={() => {
            setAdding(false);
            setTab("watches");
            both();
          }}
        />
      </Modal>
    </>
  );
}
