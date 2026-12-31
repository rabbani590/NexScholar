import Link from "next/link";
import {
  JourneyDiagram,
  ReferenceFigure,
  RouteFigure,
  SleepFigure,
  ThesisFigure,
} from "@/components/marketing/figures";
import { ClosingCta, Container, Heading, Section } from "@/components/marketing/sections";
import { Button } from "@/components/ui/button";
import { categories, disciplines, pad, skillsIn } from "@/lib/catalogue";
import { site } from "@/lib/site";
import { cn } from "@/lib/utils";

const refusals = [
  {
    term: "Citations",
    text: "A DOI is compared with its registry record. If a source cannot be found, NexScholar says so.",
  },
  { term: "Statistics", text: "Numbers come from code that ran on your data, never from the language model's memory." },
  {
    term: "Research gaps",
    text: "Not finding papers is not treated as proof of a gap. Each one shows the evidence for and against it.",
  },
  {
    term: "Your authorship",
    text: "Suggestions stay marked as AI text until you accept them, and your findings are not rewritten.",
  },
];

const parts = [
  {
    title: "A literature review you can defend",
    text: "Search Crossref, OpenAlex, PubMed and Semantic Scholar, bring in your Zotero library, and build a matrix in which every reference has been checked.",
    href: "/literature-review",
    link: "See the literature workspace",
    figure: <ReferenceFigure />,
  },
  {
    title: "Statistics that show their working",
    text: "Upload a dataset, choose an analysis and get the test, its assumptions, the effect size, the interval and the limits together.",
    href: "/statistical-analysis",
    link: "See the statistics workspace",
    figure: <SleepFigure />,
  },
  {
    title: "A thesis that holds together",
    text: "Write eight sections with version history and supervisor comments, then check that your objectives, results and conclusions still agree.",
    href: "/thesis-workspace",
    link: "See the thesis workspace",
    figure: <ThesisFigure />,
  },
];

export default function Home() {
  return (
    <>
      <section className="bg-navy text-navy-foreground dark:border-b dark:border-navy-border">
        <Container className="grid items-center gap-12 py-16 md:py-24 lg:grid-cols-[1.05fr_1fr]">
          <div>
            <h1 className="font-heading text-4xl leading-[1.08] font-bold tracking-tight sm:text-5xl">
              Your Entire PhD Research Journey. One Intelligent Platform.
            </h1>
            <p className="mt-6 max-w-xl text-lg text-navy-muted">{site.description}</p>
            <div className="mt-9 flex flex-wrap gap-3">
              <Button asChild size="lg">
                <Link href="/register">Start Your Research Journey</Link>
              </Button>
              <Button
                asChild
                size="lg"
                variant="outline"
                className="border-navy-muted bg-transparent text-navy-foreground hover:bg-navy-raised hover:text-navy-foreground"
              >
                <Link href="/features">Explore Research Capabilities</Link>
              </Button>
            </div>
          </div>
          <RouteFigure />
        </Container>
      </section>

      <Section>
        <Heading intro="Your project keeps its questions, papers, analyses and chapters together, so each stage starts from what the last one decided.">
          From first question to viva, and past it
        </Heading>
        <div className="mt-12">
          <JourneyDiagram />
        </div>
      </Section>

      <Section tone="muted">
        <Heading intro="Ask in your own words and NexScholar picks the skills, or choose one yourself.">
          34 research skills
        </Heading>
        <div className="mt-12 gap-x-10 sm:columns-2 lg:columns-3">
          {categories.map((c) => (
            <section key={c.id} className="mb-10 break-inside-avoid">
              <h3 className="border-b-2 border-primary pb-2 font-semibold">{c.name}</h3>
              <ul>
                {skillsIn(c.id).map((s) => (
                  <li key={s.id} className="border-b">
                    <Link
                      href={`/research-skills/${s.id}`}
                      className="grid grid-cols-[2rem_1fr] py-2 text-sm outline-none hover:text-link focus-visible:text-link focus-visible:underline"
                    >
                      <span aria-hidden className="font-heading font-semibold text-link tabular-nums">
                        {pad(s.number)}
                      </span>
                      {s.name}
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      </Section>

      <Section>
        <div className="grid gap-20 md:gap-28">
          {parts.map((p, i) => (
            <div
              key={p.href}
              className={cn(
                "grid items-center gap-8 lg:gap-14",
                i % 2 ? "lg:grid-cols-[1.35fr_1fr]" : "lg:grid-cols-[1fr_1.35fr]",
              )}
            >
              <div className={i % 2 ? "lg:order-2" : undefined}>
                <h2 className="font-heading text-3xl leading-tight font-bold tracking-tight">{p.title}</h2>
                <p className="mt-4 text-lg text-muted-foreground">{p.text}</p>
                <Button asChild variant="link" className="mt-4 px-0 text-base">
                  <Link href={p.href}>{p.link}</Link>
                </Button>
              </div>
              {p.figure}
            </div>
          ))}
        </div>
      </Section>

      <Section tone="muted">
        <Heading intro="A historian is not asked for a sample size, and a trial is not planned without one. Each discipline brings its own methods, databases and standards of proof.">
          Eight disciplines, each on its own terms
        </Heading>
        <ul className="mt-10 grid border-t sm:grid-cols-2 sm:gap-x-10">
          {disciplines.map((d) => (
            <li key={d.id} className="border-b">
              <Link
                href={`/research-disciplines#${d.id}`}
                className="block py-5 outline-none hover:text-link focus-visible:text-link"
              >
                <span className="font-heading text-xl font-bold">{d.name}</span>
                <span className="mt-1 block text-sm text-muted-foreground">
                  {d.subfields.slice(0, 4).join(", ")} and {d.subfields.length - 4} more fields
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </Section>

      <Section tone="navy">
        <div className="grid gap-10 lg:grid-cols-[1fr_1.4fr] lg:gap-16">
          <Heading intro="An examiner will ask where every claim came from. NexScholar is built so that you can answer.">
            What it will not make up
          </Heading>
          <dl className="grid gap-x-10 gap-y-8 sm:grid-cols-2">
            {refusals.map((r) => (
              <div key={r.term} className="border-t border-gold pt-4">
                <dt className="font-semibold">{r.term}</dt>
                <dd className="mt-1 text-navy-muted">{r.text}</dd>
              </div>
            ))}
          </dl>
        </div>
      </Section>

      <Section>
        <div className="grid items-start gap-10 lg:grid-cols-2 lg:gap-16">
          <Heading intro="One plan holds all 34 skills, all eight disciplines and every workspace. A monthly AI allowance applies, and you can see how much is left at any time.">
            One subscription for the whole project
          </Heading>
          <div className="rounded-lg border-t-4 border-gold bg-navy p-6 text-navy-foreground shadow-raised md:p-8 dark:bg-navy-raised">
            <p className="font-semibold">Premium Researcher</p>
            <p className="mt-2 font-heading text-5xl font-bold">
              ${site.premiumPriceUsd}
              <span className="font-sans text-base font-normal text-navy-muted"> per month, in US dollars</span>
            </p>
            <div className="mt-6 flex flex-wrap gap-3">
              <Button asChild size="lg">
                <Link href="/pricing">See what is included</Link>
              </Button>
              <Button
                asChild
                size="lg"
                variant="outline"
                className="border-navy-muted bg-transparent text-navy-foreground hover:bg-navy-raised hover:text-navy-foreground"
              >
                <Link href="/for-universities">For universities</Link>
              </Button>
            </div>
          </div>
        </div>
      </Section>

      <ClosingCta />
    </>
  );
}
