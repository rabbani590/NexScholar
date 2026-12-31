"use client";
import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Users } from "lucide-react";
import { api, items, useAction, useApi } from "@/components/app/client";
import {
  Badge,
  Button,
  Card,
  Check,
  Empty,
  ErrorNote,
  Field,
  Input,
  Load,
  PageHeader,
  Pager,
  Select,
  Textarea,
} from "@/components/app/kit";
import { Allowance, Consent, useCollections } from "@/components/app/research";
import { DocumentList } from "@/components/app/documents";
import { useProjects } from "@/components/app/session";
import { date, money, num } from "@/components/app/format";

export default function Team() {
  const [offset, setOffset] = useState(0),
    [f, setF] = useState({
      objective: "",
      project_id: "",
      collection_id: "",
      include_thesis: false,
      online: true,
      ai_consent: false,
      max_cost_usd: 5,
    }),
    [pick, setPick] = useState(false),
    [agents, setAgents] = useState<string[]>([]),
    [docs, setDocs] = useState<string[]>([]);
  const team = useApi("/team-runs/agents"),
    q = useApi(`/team-runs?limit=25&offset=${offset}`),
    projects = useProjects(),
    collections = useCollections(),
    router = useRouter();
  const run = useAction(async () => {
    const r = await api.post("/team-runs", {
      ...f,
      project_id: f.project_id || null,
      collection_id: f.collection_id || null,
      include_thesis: !!f.project_id && f.include_thesis,
      agents: pick ? agents : [],
      document_ids: docs,
    });
    router.push(`/team/${r.id}`);
  });
  return (
    <>
      <PageHeader
        title="AI Research Team"
        description="Give a team of AI agents one objective. A coordinator splits it into tasks, the agents hand their results to each other, and you get one report with sources, conflicts and the decisions that stay yours."
      />
      <div className="grid gap-6 xl:grid-cols-[1fr_24rem]">
        <form
          className="space-y-6"
          onSubmit={(e) => {
            e.preventDefault();
            run.run();
          }}
        >
          <Card title="Objective">
            <div className="space-y-4">
              <Textarea
                aria-label="Objective"
                required
                minLength={15}
                maxLength={4000}
                rows={4}
                value={f.objective}
                onChange={(e) => setF({ ...f, objective: e.target.value })}
                placeholder="Review whether my survey design can answer my second research question, and what the literature says about alternatives."
              />
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Project">
                  <Select
                    placeholder="No project"
                    options={projects.options}
                    value={f.project_id}
                    onChange={(e) => setF({ ...f, project_id: e.target.value })}
                  />
                </Field>
                <Field label="Paper collection">
                  <Select
                    placeholder="None"
                    options={collections.options}
                    value={f.collection_id}
                    onChange={(e) => setF({ ...f, collection_id: e.target.value })}
                  />
                </Field>
              </div>
              {f.project_id && (
                <Check
                  label="Let the reviewer, citation and consistency agents read the thesis chapters of this project."
                  checked={f.include_thesis}
                  onChange={(e) => setF({ ...f, include_thesis: e.target.checked })}
                />
              )}
            </div>
          </Card>
          <Card
            title="Agents"
            actions={
              <Select
                aria-label="Who chooses the agents"
                className="w-60"
                value={pick ? "me" : "auto"}
                onChange={(e) => setPick(e.target.value === "me")}
                options={[
                  { value: "auto", label: "The coordinator chooses" },
                  { value: "me", label: "I choose" },
                ]}
              />
            }
          >
            <Load q={team}>
              {(d) => (
                <ul className="grid gap-3 sm:grid-cols-2">
                  {items(d).map((a) => (
                    <li key={a.id} className="rounded-lg border border-border p-3 text-sm">
                      {pick ? (
                        <Check
                          label={
                            <>
                              <span className="font-medium">{a.name}</span>
                              <span className="block text-muted-foreground">{a.purpose}</span>
                            </>
                          }
                          disabled={!a.available}
                          checked={agents.includes(a.id)}
                          onChange={(e) =>
                            setAgents(e.target.checked ? [...agents, a.id] : agents.filter((x) => x !== a.id))
                          }
                        />
                      ) : (
                        <>
                          <p className="font-medium">{a.name}</p>
                          <p className="text-muted-foreground">{a.purpose}</p>
                        </>
                      )}
                      {!a.available && <Badge tone="warn">Switched off</Badge>}
                    </li>
                  ))}
                </ul>
              )}
            </Load>
          </Card>
          <details className="group">
            <summary className="cursor-pointer text-sm font-medium text-link">
              Add files for the team{docs.length ? ` (${docs.length} selected)` : ""}
            </summary>
            <div className="mt-3">
              <DocumentList
                key={f.project_id}
                projectId={f.project_id || undefined}
                selected={docs}
                onSelect={(x) => setDocs(x.slice(0, 10))}
              />
            </div>
          </details>
          <Card>
            <div className="space-y-4">
              <Check
                label="Agents may search academic indexes and check DOIs. Unpublished text is not sent there."
                checked={f.online}
                onChange={(e) => setF({ ...f, online: e.target.checked })}
              />
              <Consent value={f.ai_consent} onChange={(v) => setF({ ...f, ai_consent: v })} />
              <Field
                label="Stop new tasks at this AI cost (USD)"
                hint="A task that is running may go slightly over it. What was finished is kept."
                className="max-w-72"
              >
                <Input
                  type="number"
                  min={0.5}
                  max={100}
                  step={0.5}
                  value={f.max_cost_usd}
                  onChange={(e) => setF({ ...f, max_cost_usd: Number(e.target.value) })}
                />
              </Field>
              <ErrorNote error={run.error} />
              <Button type="submit" disabled={!f.ai_consent || (pick && !agents.length)} pending={run.pending}>
                Start the team
              </Button>
            </div>
          </Card>
        </form>
        <Card flush title="Earlier runs" description={<Allowance feature="agent_team" />} className="self-start">
          <Load q={q} empty={<Empty icon={Users} title="No runs yet" />}>
            {(d) => (
              <>
                <ul className="divide-y divide-border border-t border-border">
                  {items(d).map((r) => (
                    <li key={r.id}>
                      <Link href={`/team/${r.id}`} className="block px-5 py-4 text-sm hover:bg-muted/40">
                        <span className="line-clamp-2 font-medium">{r.objective}</span>
                        <span className="mt-1 block text-muted-foreground">
                          {date(r.created_at)} · {num(r.tasks.done ?? 0)} tasks done
                          {r.tasks.failed ? `, ${r.tasks.failed} failed` : ""} · {money(r.cost_usd)}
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
