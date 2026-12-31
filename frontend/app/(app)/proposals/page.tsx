"use client";
import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { NotebookPen } from "lucide-react";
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
import { Allowance } from "@/components/app/research";
import { useProjects } from "@/components/app/session";
import { date, label } from "@/components/app/format";

type ProposalIn = BodyOf<`/projects/${string}/proposals`, "post">;
export default function Proposals() {
  const [offset, setOffset] = useState(0),
    [f, setF] = useState({
      project: "",
      title: "",
      discipline: "",
      approach: "quantitative",
      citation_style: "apa",
      fill: true,
    }),
    router = useRouter();
  const q = useApi(`/proposals?limit=25&offset=${offset}`),
    t = useApi("/proposal-templates"),
    p = useProjects(),
    projects = items(p.data),
    fields = items(t.data);
  const make = useAction(async () => {
    const { project, ...body } = f;
    const x = await api.post(`/projects/${project}/proposals`, {
      ...body,
      approach: body.approach as ProposalIn["approach"],
      citation_style: body.citation_style as ProposalIn["citation_style"],
    });
    router.push(`/proposals/${x.id}`);
  });
  return (
    <>
      <PageHeader
        title="Proposal Builder"
        description="Starts from the template of your field and from what your project already holds. Every section stays yours to edit."
      />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,26rem)_1fr]">
        <Card title="New proposal" className="self-start">
          {p.data && !projects.length ? (
            <Notice
              action={
                <LinkButton size="sm" href="/projects?new=1">
                  New project
                </LinkButton>
              }
            >
              A proposal belongs to a project. Create one first.
            </Notice>
          ) : (
            <form
              className="space-y-4"
              onSubmit={(e) => {
                e.preventDefault();
                make.run();
              }}
            >
              <Field label="Project">
                <Select
                  required
                  placeholder="Choose a project"
                  options={projects.map((x) => ({ value: x.id, label: x.title }))}
                  value={f.project}
                  onChange={(e) => {
                    const x = projects.find((y) => y.id === e.target.value);
                    setF({ ...f, project: e.target.value, title: f.title || x?.title || "" });
                  }}
                />
              </Field>
              <Field label="Title">
                <Input
                  required
                  minLength={3}
                  maxLength={500}
                  value={f.title}
                  onChange={(e) => setF({ ...f, title: e.target.value })}
                />
              </Field>
              <Field label="Field">
                <Select
                  required
                  placeholder="Choose a field"
                  options={fields.map((x) => ({ value: x.id, label: x.name }))}
                  value={f.discipline}
                  onChange={(e) => setF({ ...f, discipline: e.target.value })}
                />
              </Field>
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Approach">
                  <Select
                    options={(t.data?.approaches ?? ["quantitative"]).map((x: string) => ({
                      value: x,
                      label: label(x),
                    }))}
                    value={f.approach}
                    onChange={(e) => setF({ ...f, approach: e.target.value })}
                  />
                </Field>
                <Field label="Citation style">
                  <Select
                    options={["apa", "ieee", "harvard", "mla", "chicago", "vancouver"].map((x) => ({
                      value: x,
                      label: x.length < 5 ? x.toUpperCase() : label(x),
                    }))}
                    value={f.citation_style}
                    onChange={(e) => setF({ ...f, citation_style: e.target.value })}
                  />
                </Field>
              </div>
              <Check
                label="Fill the sections with what the project holds: objectives, questions, method, verified gaps, literature chapter and timeline. No AI is used."
                checked={f.fill}
                onChange={(e) => setF({ ...f, fill: e.target.checked })}
              />
              <ErrorNote error={t.error ?? make.error} />
              <Button type="submit" pending={make.pending}>
                Create proposal
              </Button>
              <Allowance feature="proposal_builder" />
            </form>
          )}
        </Card>
        <Card flush title="Your proposals" className="self-start">
          <Load q={q} empty={<Empty icon={NotebookPen} title="No proposals yet" />}>
            {(d) => (
              <>
                <ul className="divide-y divide-border border-t border-border">
                  {items(d).map((x) => (
                    <li key={x.id}>
                      <Link href={`/proposals/${x.id}`} className="flex items-center gap-4 px-5 py-4 hover:bg-muted/40">
                        <span className="min-w-0 flex-1">
                          <span className="line-clamp-2 font-medium">{x.title}</span>
                          <span className="block text-sm text-muted-foreground">{x.project_title}</span>
                        </span>
                        <span className="text-sm whitespace-nowrap text-muted-foreground">{date(x.updated_at)}</span>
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
