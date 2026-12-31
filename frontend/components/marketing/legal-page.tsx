import * as React from "react";
import Link from "next/link";
import { Container, PageHero } from "@/components/marketing/sections";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";

export function LegalPage({
  title,
  intro,
  sections,
}: {
  title: string;
  intro: string;
  sections: { title: string; body: React.ReactNode[] }[];
}) {
  return (
    <>
      <PageHero title={title} intro={intro} />
      <Container className="grid gap-10 py-12 md:py-16">
        {/* Remove once the operator's legal details are filled in and a lawyer has approved the text. */}
        <Alert variant="warning" className="max-w-3xl">
          <AlertTitle>Draft, not yet in force</AlertTitle>
          <AlertDescription>
            This text needs legal review, and the operating company, address, governing law and effective date still
            have to be added.
          </AlertDescription>
        </Alert>
        <div className="grid max-w-3xl gap-10">
          {sections.map((s, i) => (
            <section key={s.title}>
              <h2 className="font-heading text-2xl font-bold">
                {i + 1}. {s.title}
              </h2>
              <div className="mt-3 grid gap-3 text-muted-foreground">
                {s.body.map((b, k) => (
                  <p key={k}>{b}</p>
                ))}
              </div>
            </section>
          ))}
          <p className="text-muted-foreground">
            Questions about this page:{" "}
            <Link href="/contact" className="text-link underline underline-offset-4">
              contact us
            </Link>
            .
          </p>
        </div>
      </Container>
    </>
  );
}
