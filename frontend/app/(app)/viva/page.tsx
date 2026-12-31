"use client";
import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Mic } from "lucide-react";
import { api, type BodyOf, items, useAction, useApi } from "@/components/app/client";
import {
  Button,
  Card,
  Check,
  Empty,
  ErrorNote,
  Field,
  Input,
  LinkButton,
  Load,
  Notice,
  PageHeader,
  Pager,
  Select,
} from "@/components/app/kit";
import { Allowance, Consent } from "@/components/app/research";
import { useProjects } from "@/components/app/session";
import { date, label, num } from "@/components/app/format";

type VivaIn = BodyOf<`/projects/${string}/viva-sessions`, "post">;

const MODES = {
  basic: "Basic viva",
  advanced: "Advanced viva",
  methodology: "Methodology",
  literature: "Literature review",
  statistical: "Statistics",
  contribution: "Contribution",
  external: "External examiner",
} as Record<string, string>;

function Sources({ project, picked, onPick }: { project: string; picked: string[]; onPick: (v: string[]) => void }) {
  const ch = useApi(`/projects/${project}/chapters?limit=100`),
    docs = useApi(`/documents?project_id=${project}&limit=100`),
    flip = (k: string, on: boolean) => onPick(on ? [...picked, k] : picked.filter((x) => x !== k));
  const rows = [
    ...items(ch.data)
      .filter((c) => c.word_count)
      .map((c) => ({ key: `c:${c.id}`, title: c.title, hint: `${num(c.word_count)} words` })),
    ...items(docs.data)
      .filter((d) => d.status === "ready")
      .map((d) => ({ key: `d:${d.id}`, title: d.title || d.filename, hint: "Uploaded file" })),
  ];
  if (!ch.data || !docs.data)
    return (
      <>
        <ErrorNote error={ch.error ?? docs.error} />
        {!ch.error && !docs.error && <p className="text-sm text-muted-foreground">Loading…</p>}
      </>
    );
  return rows.length ? (
    <div className="max-h-56 space-y-2 overflow-y-auto rounded-lg border border-border p-3">
      {rows.map((r) => (
        <Check
          key={r.key}
          label={
            <>
              {r.title} <span className="text-muted-foreground">{r.hint}</span>
            </>
          }
          checked={picked.includes(r.key)}
          onChange={(e) => flip(r.key, e.target.checked)}
        />
      ))}
    </div>
  ) : (
    <Notice>Write a chapter in the Thesis Studio first, or upload your thesis to this project.</Notice>
  );
}

export default function Viva() {
  const [offset, setOffset] = useState(0),
    [f, setF] = useState({ project: "", mode: "basic", style: "neutral", discipline: "", count: 8, follow_ups: true }),
    [picked, setPicked] = useState<string[]>([]),
    [agree, setAgree] = useState(false),
    router = useRouter();
  const q = useApi(`/viva-sessions?limit=25&offset=${offset}`),
    p = useProjects(),
    projects = items(p.data);
  const start = useAction(async () => {
    const { project, ...body } = f,
      ids = (k: string) => picked.filter((x) => x.startsWith(k)).map((x) => x.slice(2));
    const v = await api.post(`/projects/${project}/viva-sessions`, {
      ...body,
      mode: body.mode as VivaIn["mode"],
      style: body.style as VivaIn["style"],
      chapter_ids: ids("c:"),
      document_ids: ids("d:"),
      ai_consent: agree,
    });
    router.push(`/viva/${v.id}`);
  });
  return (
    <>
      <PageHeader
        title="Viva Simulator"
        description="An AI examiner asks about your own thesis and gives feedback on each answer. Only you see your sessions. It is practice and does not predict a result."
      />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,28rem)_1fr]">
        <Card title="New session" className="self-start">
          {p.data && !projects.length ? (
            <Notice
              action={
                <LinkButton size="sm" href="/projects?new=1">
                  New project
                </LinkButton>
              }
            >
              Create a project first.
            </Notice>
          ) : (
            <form
              className="space-y-4"
              onSubmit={(e) => {
                e.preventDefault();
                start.run();
              }}
            >
              <Field label="Project">
                <Select
                  required
                  placeholder="Choose a project"
                  options={projects.map((x) => ({ value: x.id, label: x.title }))}
                  value={f.project}
                  onChange={(e) => {
                    setF({ ...f, project: e.target.value });
                    setPicked([]);
                  }}
                />
              </Field>
              {f.project && (
                <fieldset>
                  <legend className="mb-1.5 text-sm font-medium">What should the examiner read?</legend>
                  <Sources key={f.project} project={f.project} picked={picked} onPick={setPicked} />
                </fieldset>
              )}
              <Field label="Kind of session" hint={q.data?.modes?.[f.mode]}>
                <Select
                  options={Object.entries(MODES).map(([value, label]) => ({ value, label }))}
                  value={f.mode}
                  onChange={(e) => setF({ ...f, mode: e.target.value })}
                />
              </Field>
              <Field label="Field">
                <Select
                  required
                  placeholder="Choose a field"
                  options={Object.entries(q.data?.disciplines ?? {}).map(([value, label]) => ({
                    value,
                    label: String(label),
                  }))}
                  value={f.discipline}
                  onChange={(e) => setF({ ...f, discipline: e.target.value })}
                />
              </Field>
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Examiner">
                  <Select
                    options={["supportive", "neutral", "sceptical"].map((x) => ({ value: x, label: label(x) }))}
                    value={f.style}
                    onChange={(e) => setF({ ...f, style: e.target.value })}
                  />
                </Field>
                <Field label="Questions">
                  <Input
                    type="number"
                    min={3}
                    max={20}
                    value={f.count}
                    onChange={(e) => setF({ ...f, count: Number(e.target.value) })}
                  />
                </Field>
              </div>
              <Check
                label="Ask follow-up questions about my answers"
                checked={f.follow_ups}
                onChange={(e) => setF({ ...f, follow_ups: e.target.checked })}
              />
              <Consent value={agree} onChange={setAgree} />
              <ErrorNote error={start.error} />
              <Button type="submit" disabled={!agree || !picked.length} pending={start.pending}>
                Start
              </Button>
              <Allowance feature="viva" />
            </form>
          )}
        </Card>
        <Card flush title="Your sessions" className="self-start">
          <Load q={q} empty={<Empty icon={Mic} title="No sessions yet" />}>
            {(d) => (
              <>
                <ul className="divide-y divide-border border-t border-border">
                  {items(d).map((v) => (
                    <li key={v.id}>
                      <Link href={`/viva/${v.id}`} className="flex items-center gap-4 px-5 py-4 hover:bg-muted/40">
                        <span className="min-w-0 flex-1">
                          <span className="font-medium">{MODES[v.mode]}</span>
                          <span className="block truncate text-sm text-muted-foreground">{v.project_title}</span>
                        </span>
                        <span className="text-right text-sm whitespace-nowrap text-muted-foreground">
                          {v.status === "preparing" ? "Not ready" : `${v.answered} of ${v.questions} answered`}
                          <span className="block">{date(v.created_at)}</span>
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
                <Pager total={d.total} limit={25} offset={offset} onChange={setOffset} />
              </>
            )}
          </Load>
        </Card>
      </div>
    </>
  );
}
