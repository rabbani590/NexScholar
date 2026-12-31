import * as React from "react";
import {
  ClosingCta,
  Heading,
  Ledger,
  PageHero,
  Section,
  SkillRows,
  StartButtons,
} from "@/components/marketing/sections";
import { skillsByNumber } from "@/lib/catalogue";

/** Shared frame for the five workspace pages. */
export function CapabilityPage({
  title,
  intro,
  figure,
  work,
  steps,
  limits,
  skillNumbers,
}: {
  title: string;
  intro: string;
  figure: React.ReactNode;
  work: { title: string; intro?: string; items: { term: string; text: string }[] };
  steps: { title: string; items: { term: string; text: string }[] };
  limits: { title: string; text: string[] };
  skillNumbers: number[];
}) {
  return (
    <>
      <PageHero title={title} intro={intro} aside={figure}>
        <StartButtons secondary={{ href: "/research-skills", label: "Browse all skills" }} />
      </PageHero>
      <Section>
        <Heading intro={work.intro}>{work.title}</Heading>
        <div className="mt-10">
          <Ledger items={work.items} />
        </div>
      </Section>
      <Section tone="muted">
        <Heading>{steps.title}</Heading>
        <ol className="mt-10 grid gap-8 md:grid-cols-2 lg:grid-cols-4">
          {steps.items.map((s, i) => (
            <li key={s.term} className="border-t-2 border-primary pt-4">
              <p className="font-semibold">
                <span className="mr-2 font-heading font-bold text-link">{i + 1}</span>
                {s.term}
              </p>
              <p className="mt-1.5 text-muted-foreground">{s.text}</p>
            </li>
          ))}
        </ol>
      </Section>
      <Section>
        <div className="grid gap-12 lg:grid-cols-[1.4fr_1fr] lg:gap-16">
          <div>
            <h2 className="font-heading text-3xl font-bold tracking-tight">Skills that do this work</h2>
            <div className="mt-6">
              <SkillRows skills={skillsByNumber(...skillNumbers)} />
            </div>
          </div>
          <aside className="self-start rounded-lg border bg-card shadow-card p-6">
            <h2 className="font-semibold">{limits.title}</h2>
            <ul className="mt-3 grid gap-3 text-muted-foreground">
              {limits.text.map((t) => (
                <li key={t}>{t}</li>
              ))}
            </ul>
          </aside>
        </div>
      </Section>
      <ClosingCta />
    </>
  );
}
