import type { Metadata } from "next";
import Link from "next/link";
import { ClosingCta, Container, PageHero } from "@/components/marketing/sections";
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion";
import { site } from "@/lib/site";

export const metadata: Metadata = {
  title: "FAQ",
  description: "Answers about NexScholar plans, AI use, citations, privacy and supervisor access.",
};

const groups = [
  {
    title: "Using it for research",
    items: [
      [
        "Will NexScholar write my thesis for me?",
        "No. It helps you plan, check, edit and improve your own work. AI suggestions stay marked until you accept them, and you remain the author.",
      ],
      [
        "Is this allowed at my university?",
        "Rules differ between universities and sometimes between departments. Read your policy on AI, ask your supervisor, and declare your use where that is required.",
      ],
      [
        "Can I trust the citations?",
        "References are compared with registry records such as Crossref, and you see the source of each result. Anything that could not be checked is marked. Read a paper before you cite it.",
      ],
      [
        "Where do the statistics come from?",
        "From statistical code that runs on the file you upload. The language model explains the output but does not create the numbers.",
      ],
      [
        "Does it work for the humanities?",
        "Yes. Arts and Humanities is one of the eight disciplines, and it does not ask for hypotheses, variables or sample sizes.",
      ],
    ],
  },
  {
    title: "Plans and payment",
    items: [
      [
        "What does it cost?",
        `Premium Researcher is $${site.premiumPriceUsd} per month in US dollars. Universities receive a quote based on seats.`,
      ],
      ["Is AI use unlimited?", "No. Each plan has a monthly AI allowance. Your usage page shows how much is left."],
      [
        "Can I use my own Claude Pro or Max plan?",
        "No. Those plans cover Anthropic's own apps. AI use in NexScholar is part of your NexScholar subscription.",
      ],
      [
        "How do I cancel?",
        "Open your subscription page and choose cancel. You keep access until the end of the period you paid for.",
      ],
    ],
  },
  {
    title: "Privacy and access",
    items: [
      [
        "Who can see my documents?",
        "You can. A supervisor sees a project only when you give them access. University administrators see seats and usage totals, and not your research.",
      ],
      [
        "Is my work sent to anyone else?",
        "When you use an AI feature, the text needed for your request goes to Anthropic, which provides the Claude model. Literature searches send your search words to the database you query.",
      ],
      [
        "Can I delete everything?",
        "Yes. You can delete single documents, conversations and projects, or your whole account.",
      ],
      [
        "Which files can I upload?",
        "PDF, DOCX, XLSX, CSV, PPTX and TXT. Remove names and other identifying details from participant data first.",
      ],
    ],
  },
];

export default function Page() {
  return (
    <>
      <PageHero title="Frequently asked questions" intro="Short answers about research use, plans and privacy." />
      <Container className="py-12 md:py-16">
        {groups.map((g) => (
          <section
            key={g.title}
            className="grid gap-4 border-b py-8 first:pt-0 last:border-0 lg:grid-cols-[1fr_2fr] lg:gap-12"
          >
            <h2 className="font-heading text-2xl font-bold">{g.title}</h2>
            <Accordion type="multiple">
              {g.items.map(([q, a]) => (
                <AccordionItem key={q} value={q}>
                  <AccordionTrigger>{q}</AccordionTrigger>
                  <AccordionContent>{a}</AccordionContent>
                </AccordionItem>
              ))}
            </Accordion>
          </section>
        ))}
        <p className="mt-8 text-muted-foreground">
          Is your question not here?{" "}
          <Link href="/contact" className="text-link underline underline-offset-4">
            Contact us
          </Link>
          .
        </p>
      </Container>
      <ClosingCta />
    </>
  );
}
