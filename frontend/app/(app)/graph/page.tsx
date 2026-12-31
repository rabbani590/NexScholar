"use client";
import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Waypoints } from "lucide-react";
import { api, items, useAction, useApi } from "@/components/app/client";
import {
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
} from "@/components/app/kit";
import { AiOptions, Allowance, useAiChoice, useCollections } from "@/components/app/research";
import { useProjects } from "@/components/app/session";
import { date } from "@/components/app/format";

export default function Graphs() {
  const [offset, setOffset] = useState(0),
    [from, setFrom] = useState("topic"),
    [f, setF] = useState({ topic: "", collection_id: "", project_id: "", limit: 25, from_year: "", citations: true });
  const q = useApi(`/graphs?limit=25&offset=${offset}`),
    collections = useCollections(),
    projects = useProjects(),
    choice = useAiChoice(),
    router = useRouter();
  const build = useAction(async () => {
    const g = await api.post("/graphs", {
      ...choice.v,
      citations: f.citations,
      ...(from === "topic"
        ? {
            topic: f.topic,
            project_id: f.project_id || null,
            limit: f.limit,
            from_year: f.from_year ? Number(f.from_year) : null,
          }
        : { collection_id: f.collection_id }),
    });
    router.push(`/graph/${g.id}`);
  });
  return (
    <>
      <PageHeader
        title="Research Knowledge Graph"
        description="A map of papers, authors, topics, methods, datasets, findings and gaps. A solid line rests on a source. A dashed line is inferred and says why."
      />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,26rem)_1fr]">
        <Card title="Build a graph" className="self-start">
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              build.run();
            }}
          >
            <Field label="Start from">
              <Select
                value={from}
                onChange={(e) => setFrom(e.target.value)}
                options={[
                  { value: "topic", label: "A topic to search" },
                  { value: "collection", label: "One of my collections" },
                ]}
              />
            </Field>
            {from === "topic" ? (
              <>
                <Field label="Topic" hint="The words are sent to academic indexes.">
                  <Input
                    required
                    minLength={3}
                    maxLength={500}
                    placeholder="telehealth follow-up after surgery"
                    value={f.topic}
                    onChange={(e) => setF({ ...f, topic: e.target.value })}
                  />
                </Field>
                <div className="grid grid-cols-2 gap-3">
                  <Field label="Papers">
                    <Input
                      type="number"
                      min={5}
                      max={100}
                      value={f.limit}
                      onChange={(e) => setF({ ...f, limit: Number(e.target.value) })}
                    />
                  </Field>
                  <Field label="From year">
                    <Input
                      type="number"
                      min={1500}
                      max={2100}
                      value={f.from_year}
                      onChange={(e) => setF({ ...f, from_year: e.target.value })}
                    />
                  </Field>
                </div>
                <Field label="Project">
                  <Select
                    placeholder="No project"
                    options={projects.options}
                    value={f.project_id}
                    onChange={(e) => setF({ ...f, project_id: e.target.value })}
                  />
                </Field>
              </>
            ) : (
              <Field label="Collection">
                <Select
                  required
                  placeholder="Choose a collection"
                  options={collections.options}
                  value={f.collection_id}
                  onChange={(e) => setF({ ...f, collection_id: e.target.value })}
                />
              </Field>
            )}
            <Check
              label="Look up citation links in OpenAlex. Only DOIs are sent."
              checked={f.citations}
              onChange={(e) => setF({ ...f, citations: e.target.checked })}
            />
            <AiOptions
              choice={choice}
              label="Let Claude read papers that nobody has read yet, for better topics and findings."
            />
            <ErrorNote error={build.error} />
            <Button type="submit" disabled={!choice.ready} pending={build.pending}>
              Build graph
            </Button>
            <Allowance feature="knowledge_graph" />
          </form>
        </Card>
        <Card flush title="Your graphs" className="self-start">
          <Load q={q} empty={<Empty icon={Waypoints} title="No graphs yet" />}>
            {(d) => (
              <>
                <ul className="divide-y divide-border border-t border-border">
                  {items(d).map((g) => (
                    <li key={g.id}>
                      <Link href={`/graph/${g.id}`} className="flex items-center gap-4 px-5 py-4 hover:bg-muted/40">
                        <span className="min-w-0 flex-1 truncate font-medium">{g.name}</span>
                        <span className="text-sm whitespace-nowrap text-muted-foreground">
                          {g.built_at ? `Built ${date(g.built_at)}` : "Not built yet"}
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
