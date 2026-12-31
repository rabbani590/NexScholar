"use client";
import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Telescope } from "lucide-react";
import { api, items, useAction, useApi } from "@/components/app/client";
import {
  Button,
  Card,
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
  Textarea,
} from "@/components/app/kit";
import { AiOptions, Allowance, lines, useAiChoice, useCollections } from "@/components/app/research";
import { date } from "@/components/app/format";

const EXPECT = [
  ["setting", "Places"],
  ["population", "Populations"],
  ["method", "Methods"],
] as const;

export default function Gaps() {
  const [offset, setOffset] = useState(0),
    [f, setF] = useState<Record<string, string>>({
      collection_id: "",
      question: "",
      setting: "",
      population: "",
      method: "",
    });
  const q = useApi(`/gap-analyses?limit=25&offset=${offset}`),
    c = useCollections(),
    choice = useAiChoice(),
    router = useRouter();
  const run = useAction(async () => {
    const a = await api.post("/gap-analyses", {
      ...choice.v,
      collection_id: f.collection_id,
      question: f.question,
      expected: Object.fromEntries(EXPECT.map(([k]) => [k, lines(f[k])]).filter(([, v]) => v.length)),
    });
    router.push(`/gaps/${a.id}`);
  });
  const pick = (id: string) =>
    setF({ ...f, collection_id: id, question: f.question || c.list.find((x) => x.id === id)?.question || "" });
  return (
    <>
      <PageHeader
        title="Research Gap Discovery"
        description="Finds what the papers themselves say is missing, where they disagree, and what they do not cover. Each gap shows its passages. AI ideas are kept apart as hypotheses."
      />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,26rem)_1fr]">
        <Card title="New analysis" className="self-start">
          {c.data && !c.list.length ? (
            <Notice
              action={
                <LinkButton size="sm" href="/analysis">
                  Collections
                </LinkButton>
              }
            >
              First put at least three papers in a collection.
            </Notice>
          ) : (
            <form
              className="space-y-4"
              onSubmit={(e) => {
                e.preventDefault();
                run.run();
              }}
            >
              <Field label="Collection" hint="At least three papers with a file or an abstract.">
                <Select
                  required
                  placeholder="Choose a collection"
                  options={c.options}
                  value={f.collection_id}
                  onChange={(e) => pick(e.target.value)}
                />
              </Field>
              <Field label="Research question">
                <Textarea
                  required
                  minLength={5}
                  maxLength={2000}
                  value={f.question}
                  onChange={(e) => setF({ ...f, question: e.target.value })}
                />
              </Field>
              <fieldset className="space-y-3">
                <legend className="mb-1 text-sm font-medium">What should the papers cover?</legend>
                <p className="text-xs text-muted-foreground">
                  Optional. Anything you name here that no paper covers is reported. Separate with semicolons.
                </p>
                {EXPECT.map(([k, l]) => (
                  <Input
                    key={k}
                    aria-label={l}
                    placeholder={l}
                    value={f[k]}
                    onChange={(e) => setF({ ...f, [k]: e.target.value })}
                  />
                ))}
              </fieldset>
              <AiOptions
                choice={choice}
                label="Let Claude read unread papers and propose hypotheses. A proposal without a real passage is thrown away."
              />
              <ErrorNote error={run.error} />
              <Button type="submit" disabled={!choice.ready} pending={run.pending}>
                Find gaps
              </Button>
              <Allowance feature="gap_discovery" />
            </form>
          )}
        </Card>
        <Card flush title="Your analyses" className="self-start">
          <Load q={q} empty={<Empty icon={Telescope} title="No analyses yet" />}>
            {(d) => (
              <>
                <ul className="divide-y divide-border border-t border-border">
                  {items(d).map((a) => (
                    <li key={a.id}>
                      <Link href={`/gaps/${a.id}`} className="flex items-center gap-4 px-5 py-4 hover:bg-muted/40">
                        <span className="line-clamp-2 min-w-0 flex-1 font-medium">{a.question}</span>
                        <span className="text-sm whitespace-nowrap text-muted-foreground">
                          {a.analysed_at ? date(a.analysed_at) : "Not finished"}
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
