"use client";
import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { BookMarked } from "lucide-react";
import { api, items, useAction, useApi } from "@/components/app/client";
import {
  Button,
  Card,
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
import { AiOptions, Allowance, lines, useAiChoice } from "@/components/app/research";
import { useProjects } from "@/components/app/session";
import { date } from "@/components/app/format";

const START = {
  project_id: "",
  title: "",
  abstract: "",
  keywords: "",
  domain: "",
  methodology: "",
  contribution: "",
  query: "",
};

export default function Journals() {
  const [offset, setOffset] = useState(0),
    [f, setF] = useState(START),
    choice = useAiChoice(),
    router = useRouter(),
    projects = items(useProjects().data);
  const q = useApi(`/journal-searches?limit=25&offset=${offset}`);
  const set = (k: keyof typeof START) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const run = useAction(async () => {
    const x = await api.post("/journal-searches", {
      ...f,
      ...choice.v,
      project_id: f.project_id || null,
      keywords: lines(f.keywords.replaceAll(",", ";")),
    });
    router.push(`/journals/${x.id}`);
  });
  const pick = (id: string) => {
    const p = projects.find((x) => x.id === id);
    setF(
      p
        ? {
            ...f,
            project_id: id,
            title: f.title || p.title,
            abstract: f.abstract || p.abstract || "",
            domain: f.domain || p.domain || "",
            methodology: f.methodology || p.methodology || "",
            keywords: f.keywords || (p.keywords ?? []).join("; "),
          }
        : { ...f, project_id: "" },
    );
  };
  return (
    <>
      <PageHeader
        title="Journal Finder"
        description="Finds journals that publish work like yours and shows where each fact comes from. It does not predict acceptance."
      />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,30rem)_1fr]">
        <Card title="Your manuscript" className="self-start">
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              run.run();
            }}
          >
            {!!projects.length && (
              <Field label="Project" hint="Optional. Journals that you cite in it are looked at too.">
                <Select
                  placeholder="No project"
                  options={projects.map((p) => ({ value: p.id, label: p.title }))}
                  value={f.project_id}
                  onChange={(e) => pick(e.target.value)}
                />
              </Field>
            )}
            <Field label="Title">
              <Input required minLength={3} maxLength={500} value={f.title} onChange={set("title")} />
            </Field>
            <Field label="Abstract" hint="Stays in NexScholar unless you let Claude read it below.">
              <Textarea
                required
                rows={7}
                minLength={40}
                maxLength={10000}
                value={f.abstract}
                onChange={set("abstract")}
              />
            </Field>
            <Field label="Search words" hint="Only these words are sent to OpenAlex. Name nothing confidential.">
              <Input
                required
                minLength={3}
                maxLength={300}
                placeholder="For example: nurse burnout remote work"
                value={f.query}
                onChange={set("query")}
              />
            </Field>
            <Field label="Keywords" hint="Separate with semicolons.">
              <Input value={f.keywords} onChange={set("keywords")} />
            </Field>
            <details className="text-sm">
              <summary className="cursor-pointer font-medium">Field, method and contribution</summary>
              <div className="mt-3 space-y-4">
                <Field label="Research field">
                  <Input maxLength={200} value={f.domain} onChange={set("domain")} />
                </Field>
                <Field label="Method">
                  <Textarea rows={3} maxLength={5000} value={f.methodology} onChange={set("methodology")} />
                </Field>
                <Field label="Contribution">
                  <Textarea rows={3} maxLength={5000} value={f.contribution} onChange={set("contribution")} />
                </Field>
              </div>
            </details>
            <AiOptions choice={choice} label="Let Claude say what speaks for and against each journal." />
            <ErrorNote error={run.error} />
            <Button type="submit" disabled={!choice.ready} pending={run.pending}>
              Find journals
            </Button>
            <Allowance feature="journal_finder" />
          </form>
        </Card>
        <Card flush title="Your searches" className="self-start">
          <Load q={q} empty={<Empty icon={BookMarked} title="No searches yet" />}>
            {(d) => (
              <>
                <ul className="divide-y divide-border border-t border-border">
                  {items(d).map((x) => (
                    <li key={x.id}>
                      <Link href={`/journals/${x.id}`} className="flex items-center gap-4 px-5 py-4 hover:bg-muted/40">
                        <span className="line-clamp-2 min-w-0 flex-1 font-medium">{x.title}</span>
                        <span className="text-sm whitespace-nowrap text-muted-foreground">
                          {x.searched_at ? date(x.searched_at) : "Not finished"}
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
