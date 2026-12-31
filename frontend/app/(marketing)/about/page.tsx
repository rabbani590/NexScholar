import type { Metadata } from "next";
import { ClosingCta, Heading, Ledger, PageHero, Section, StartButtons } from "@/components/marketing/sections";
import { site } from "@/lib/site";

export const metadata: Metadata = {
  title: "About NexScholar",
  description: "Why NexScholar exists, how it is built and the rules it works by.",
};

export default function Page() {
  return (
    <>
      <PageHero
        title={site.tagline}
        intro="NexScholar is a research workspace for doctoral researchers, their supervisors and their universities. It brings the work of a PhD into one place and keeps the evidence attached to it."
      >
        <StartButtons secondary={{ href: "/contact", label: "Contact us" }} />
      </PageHero>
      <Section>
        <div className="grid gap-10 lg:grid-cols-2 lg:gap-16">
          <Heading>Why we built it</Heading>
          <div className="grid gap-4 text-lg text-muted-foreground">
            <p>
              A doctorate is spread over reference managers, statistics packages, folders of PDFs, email threads and
              draft chapters. The links between them live in one tired person&rsquo;s head.
            </p>
            <p>
              General AI tools can write fluent paragraphs, but a thesis needs more than that. It needs real sources,
              correct numbers and a method that suits the field. NexScholar combines a language model with research
              tools that look things up and calculate.
            </p>
          </div>
        </div>
      </Section>
      <Section tone="muted">
        <Heading>The rules it works by</Heading>
        <div className="mt-10">
          <Ledger
            items={[
              {
                term: "Evidence first",
                text: "No invented citations, DOIs, data, results or ethics approvals. When something cannot be checked, you are told.",
              },
              {
                term: "The researcher decides",
                text: "NexScholar recommends and explains. You choose the topic, the method and the words.",
              },
              {
                term: "The field sets the standard",
                text: "Eight discipline packs stop one field's habits being applied to another.",
              },
              { term: "Confidential by default", text: "Unpublished work stays private unless you share it." },
            ]}
          />
        </div>
      </Section>
      <Section>
        <div className="grid gap-10 lg:grid-cols-2 lg:gap-16">
          <Heading>What it is built on</Heading>
          <div className="grid gap-4 text-lg text-muted-foreground">
            <p>
              The research skills come from{" "}
              <a
                className="text-link underline underline-offset-4"
                href="https://github.com/rabbani590/phd-research-intelligence"
              >
                PhD Research Intelligence
              </a>
              , an open-source engine under the MIT licence. Anyone can read how a skill works and which checks it runs.
            </p>
            <p>
              Language tasks use Claude, made by Anthropic, through its API. NexScholar is a separate product and is not
              affiliated with Anthropic.
            </p>
          </div>
        </div>
      </Section>
      <ClosingCta />
    </>
  );
}
