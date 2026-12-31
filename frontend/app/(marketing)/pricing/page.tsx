import type { Metadata } from "next";
import Link from "next/link";
import { Check } from "lucide-react";
import { Container, Heading, Ledger, PageHero, Section } from "@/components/marketing/sections";
import { Button } from "@/components/ui/button";
import { site } from "@/lib/site";

export const metadata: Metadata = {
  title: "Pricing",
  description: `Premium Researcher costs $${site.premiumPriceUsd} per month. Universities receive custom annual pricing.`,
};

const groups = [
  {
    title: "The basis",
    items: [
      "All 34 research skills",
      "All eight research disciplines",
      "AI research assistant",
      "Document and paper analysis",
      "Citation verification",
      "Research exports",
      "Project history",
    ],
  },
  {
    title: "Discover",
    items: [
      "Literature search and review",
      "Multi-Paper Analysis",
      "Research Knowledge Graph",
      "Research Gap Discovery",
      "AI Research Team",
      "Research Alerts",
    ],
  },
  {
    title: "Analyse and check",
    items: [
      "Research methodology",
      "Statistical analysis",
      "Systematic review and meta-analysis",
      "Qualitative analysis",
      "Evidence Intelligence",
      "Reproducibility Lab",
      "Research Health",
    ],
  },
  {
    title: "Write and work together",
    items: [
      "Thesis Studio",
      "Proposal Builder",
      "Journal Finder",
      "Viva Simulator",
      "PhD Journey Planner",
      "Supervisor and team collaboration",
    ],
  },
];
const institution = [
  "Department accounts",
  "Student and faculty seats",
  "Supervisor roles",
  "Central billing",
  "Institutional reporting",
  "Annual contract",
];

function Ticks({ items, className }: { items: string[]; className?: string }) {
  return (
    <ul className={className}>
      {items.map((i) => (
        <li key={i} className="flex gap-2.5">
          <Check aria-hidden className="mt-1 size-4 shrink-0 text-link in-[.bg-navy]:text-gold" />
          {i}
        </li>
      ))}
    </ul>
  );
}

export default function Page() {
  return (
    <>
      <PageHero
        title="One plan for the whole of your PhD"
        intro="Everything in the workspace is included. There are no add-ons to work out."
      />
      <Container className="grid items-start gap-6 py-12 md:py-16 lg:grid-cols-[1.7fr_1fr]">
        <section className="rounded-lg border-t-4 border-gold bg-navy p-6 text-navy-foreground shadow-raised md:p-9 dark:bg-navy-raised">
          <h2 className="text-lg font-semibold text-gold">Premium Researcher</h2>
          <p className="mt-3 font-heading text-5xl font-bold tracking-tight">${site.premiumPriceUsd}</p>
          <p className="mt-1 text-navy-muted">US dollars per month. Taxes may apply.</p>
          <Button asChild size="lg" className="mt-6 w-full sm:w-auto">
            <Link href={`/register?next=${encodeURIComponent("/subscription")}`}>Create account and subscribe</Link>
          </Button>
          <div className="mt-8 grid gap-8 border-t border-navy-border pt-7 sm:grid-cols-2">
            {groups.map((g) => (
              <div key={g.title}>
                <h3 className="mb-3 font-semibold text-gold">{g.title}</h3>
                <Ticks items={g.items} className="grid gap-2.5" />
              </div>
            ))}
          </div>
        </section>
        <section className="rounded-lg border bg-card p-6 shadow-card md:p-9">
          <h2 className="text-lg font-semibold">Institution</h2>
          <p className="mt-3 font-heading text-3xl font-bold tracking-tight">Custom pricing</p>
          <p className="mt-1 text-muted-foreground">Everything in Premium Researcher for each seat, and:</p>
          <Ticks items={institution} className="mt-5 grid gap-2.5" />
          <Button asChild size="lg" variant="outline" className="mt-7 w-full">
            <Link href="/contact?topic=university">Ask for a quote</Link>
          </Button>
        </section>
      </Container>
      <Section tone="muted">
        <Heading>What to know before you pay</Heading>
        <div className="mt-10">
          <Ledger
            items={[
              {
                term: "AI use has a monthly allowance",
                text: "It is not unlimited. Your usage page shows what you have used by project and by skill, and tells you when you are close to the limit.",
              },
              {
                term: "Some features have a number of uses",
                text: "Work that needs much computing, such as building a graph or reading many papers, has a number of uses for each month. The usage page shows how many are left.",
              },
              {
                term: "At the limit",
                text: "New AI requests pause until the next month. Your projects, documents and chapters stay open to you.",
              },
              {
                term: "Cancelling",
                text: "Cancel from your account. You keep access until the end of the month you paid for.",
              },
              {
                term: "Payment",
                text: "Cards and other methods are handled by a payment provider. NexScholar does not store your card number.",
              },
              {
                term: "Claude subscriptions",
                text: "A personal Claude Pro or Max plan does not pay for NexScholar and cannot be connected to it.",
              },
            ]}
          />
        </div>
      </Section>
    </>
  );
}
