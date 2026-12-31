import type { Metadata } from "next";
import Link from "next/link";
import { ContactForm } from "@/components/marketing/contact-form";
import { Container, PageHero } from "@/components/marketing/sections";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { site } from "@/lib/site";

export const metadata: Metadata = {
  title: "Contact",
  description: "Ask about your account, a university agreement, privacy or anything else.",
};

export default async function Page({ searchParams }: { searchParams: Promise<{ topic?: string | string[] }> }) {
  const { topic } = await searchParams;
  return (
    <>
      <PageHero
        title="Contact"
        intro="Questions about an account, a university agreement or your data are all welcome here."
      />
      <Container className="grid gap-12 py-12 md:py-16 lg:grid-cols-[1.4fr_1fr]">
        {site.contactEmail ? (
          <ContactForm email={site.contactEmail} initialTopic={topic === "university" ? "university" : "general"} />
        ) : (
          <Alert variant="warning" className="self-start">
            <AlertTitle>Contact is not set up yet</AlertTitle>
            <AlertDescription>
              This site has no contact address yet, so messages cannot be sent from here.
            </AlertDescription>
          </Alert>
        )}
        <aside className="grid content-start gap-3 text-muted-foreground">
          {(site.legalName || site.contactPhone) && (
            <p>
              {site.legalName && (
                <>
                  {site.name} is operated by {site.legalName}.{" "}
                </>
              )}
              {site.contactPhone && (
                <>
                  Phone:{" "}
                  <a
                    href={`tel:${site.contactPhone.replace(/\s/g, "")}`}
                    className="text-link underline underline-offset-4"
                  >
                    {site.contactPhone}
                  </a>
                </>
              )}
            </p>
          )}
          <h2 className="font-semibold text-foreground">You may find it faster here</h2>
          <p>
            <Link href="/faq" className="text-link underline underline-offset-4">
              Frequently asked questions
            </Link>{" "}
            covers plans, privacy and AI use.
          </p>
          <p>
            <Link href="/forgot-password" className="text-link underline underline-offset-4">
              Reset your password
            </Link>{" "}
            if you cannot sign in.
          </p>
          <p>Please do not send research data or unpublished chapters by email.</p>
        </aside>
      </Container>
    </>
  );
}
