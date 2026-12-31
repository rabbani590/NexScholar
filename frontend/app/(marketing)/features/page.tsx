import type { Metadata } from "next";
import Link from "next/link";
import { JourneyDiagram } from "@/components/marketing/figures";
import { ClosingCta, Heading, Ledger, PageHero, Section, StartButtons } from "@/components/marketing/sections";

export const metadata: Metadata = {
  title: "Features",
  description:
    "Every NexScholar workspace: projects, assistant, literature, documents, statistics, thesis, supervision and usage.",
};

/** The research intelligence areas. Every line describes something that is in the workspace. */
const intelligence = [
  {
    title: "Discover",
    items: [
      {
        term: "Multi-Paper Analysis",
        text: "Code many papers at once and compare their methods, samples and findings, with the passage behind each entry.",
      },
      {
        term: "Research Knowledge Graph",
        text: "See how papers, topics, methods and findings connect, and follow each link to its source.",
      },
      {
        term: "Research Gap Discovery",
        text: "Find what a collection of papers leaves out, and test each gap with a new search.",
      },
      {
        term: "AI Research Team",
        text: "Give one objective to a set of agents that work in order and hand you one report with its sources.",
      },
      {
        term: "Research Alerts",
        text: "Hear about new papers, citations, corrections and retractions, by day, week or month.",
      },
    ],
  },
  {
    title: "Write and publish",
    items: [
      {
        term: "Thesis Studio",
        text: "Write chapters, check the argument across the whole thesis and decide on every suggestion yourself.",
      },
      { term: "Proposal Builder", text: "Draft a proposal in 19 sections with the headings of your field." },
      {
        term: "Journal Finder",
        text: "Compare journals with your manuscript, with a source for every fact. No promise of acceptance.",
      },
      { term: "Viva Simulator", text: "Practise with questions on your own thesis and get feedback on each answer." },
    ],
  },
  {
    title: "Check your work",
    items: [
      {
        term: "Evidence Intelligence",
        text: "Trace each claim to its source, page and words, and see what contradicts it.",
      },
      {
        term: "Reproducibility Lab",
        text: "Record data, software and runs, and repeat your statistics to see if they agree.",
      },
      { term: "Research Health", text: "Eight separate scores with the counts behind them. Advice, not a verdict." },
    ],
  },
  {
    title: "Work together",
    items: [
      { term: "Supervisor Collaboration", text: "Submit chapters, send progress reports and record approvals." },
      { term: "PhD Journey Planner", text: "Stages, tasks, meetings and reminders on one timeline." },
      { term: "Research Collaboration", text: "Share a project with editors and viewers, and see who did what." },
    ],
  },
];

const areas = [
  {
    title: "Projects",
    text: "Title, abstract, objectives, questions, hypotheses, notes, findings, references and milestones, kept together for each piece of research.",
  },
  {
    title: "AI Research Assistant",
    text: "Ask in your own words. The assistant picks the skills and shows its route.",
    href: "/ai-assistant",
  },
  {
    title: "Literature",
    text: "Search four open databases, verify DOIs and build a matrix.",
    href: "/literature-review",
  },
  {
    title: "Documents",
    text: "Upload PDF, DOCX, XLSX, CSV, PPTX and TXT files. Extract text, tables and metadata, read scans, and compare papers.",
  },
  {
    title: "Methodology",
    text: "Reach a design that fits your question, with sampling and ethics.",
    href: "/research-methodology",
  },
  { title: "Statistics", text: "Run checked analyses on your own dataset.", href: "/statistical-analysis" },
  { title: "Thesis", text: "Write eight sections with versions, comments and export.", href: "/thesis-workspace" },
  {
    title: "Supervision",
    text: "Supervisors see the projects their students share, review chapters, ask for revisions and follow milestones.",
    href: "/for-universities",
  },
];

export default function Page() {
  return (
    <>
      <PageHero
        title="One workspace for the whole research project"
        intro="The papers you read, the method you chose, the results you computed and the chapters you wrote stay connected in one project."
      >
        <StartButtons secondary={{ href: "/research-skills", label: "Browse the 34 skills" }} />
      </PageHero>
      <Section>
        <JourneyDiagram />
      </Section>
      <Section tone="muted">
        <Heading>What is in the workspace</Heading>
        <div className="mt-10 grid gap-x-12 md:grid-cols-2">
          {areas.map((a) => (
            <section key={a.title} className="border-t py-7">
              <h3 className="font-heading text-2xl font-bold">{a.title}</h3>
              <p className="mt-2 text-muted-foreground">{a.text}</p>
              {a.href ? (
                <Link
                  href={a.href}
                  className="mt-3 inline-block font-medium text-link underline-offset-4 hover:underline"
                >
                  More about {a.title === "AI Research Assistant" ? "the assistant" : a.title.toLowerCase()}
                </Link>
              ) : null}
            </section>
          ))}
        </div>
      </Section>
      <Section>
        <Heading intro="These areas read and write the same project, so a paper, a claim or a result is entered once.">
          Research intelligence
        </Heading>
        <div className="mt-10 grid gap-12">
          {intelligence.map((g) => (
            <section key={g.title}>
              <h3 className="mb-4 font-heading text-2xl font-bold">{g.title}</h3>
              <Ledger items={g.items} />
            </section>
          ))}
        </div>
      </Section>
      <Section tone="muted">
        <Heading>Working rules that apply everywhere</Heading>
        <div className="mt-10">
          <Ledger
            items={[
              {
                term: "Private by default",
                text: "Your documents and projects are visible to you. A supervisor sees a project only after you share it.",
              },
              {
                term: "Sources you can follow",
                text: "Literature results name their database and retrieval date. Extracted facts point to the page where the file allows it.",
              },
              {
                term: "Usage in plain view",
                text: "See how much of your monthly AI allowance each project and skill has used.",
              },
              {
                term: "Yours to take out",
                text: "Export reports and chapters to Word and PDF, and delete documents, conversations, projects or your whole account.",
              },
            ]}
          />
        </div>
      </Section>
      <ClosingCta />
    </>
  );
}
