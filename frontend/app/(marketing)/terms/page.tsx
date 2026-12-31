import type { Metadata } from "next";
import { LegalPage } from "@/components/marketing/legal-page";
import { site } from "@/lib/site";

export const metadata: Metadata = {
  title: "Terms and Conditions",
  description: "The agreement for using NexScholar, including subscriptions, AI use and academic integrity.",
};

export default function Page() {
  return (
    <LegalPage
      title="Terms and Conditions"
      intro="These terms cover your account, your subscription, how AI may be used and what each side is responsible for."
      sections={[
        {
          title: "Your account",
          body: [
            "Give correct details, keep your password safe and do not share your account. You must be old enough to enter a contract where you live.",
          ],
        },
        {
          title: "Subscription and payment",
          body: [
            `Premium Researcher costs $${site.premiumPriceUsd} per month in US dollars, plus any tax that applies. It renews each month until you cancel.`,
            "You can cancel at any time and keep access until the end of the period you paid for. [Refund terms to be confirmed.]",
            "Institutions agree on seats, price and length in a separate contract.",
          ],
        },
        {
          title: "AI allowance",
          body: [
            "Each plan includes a monthly amount of AI use. When it is used up, AI requests pause until the next period. We may limit request rates to keep the service working for everyone.",
          ],
        },
        {
          title: "AI output",
          body: [
            "AI output can be incomplete or wrong. It is not legal, medical, statistical or ethical approval of your work. Check it before you rely on it.",
          ],
        },
        {
          title: "Academic integrity",
          body: [
            "You are responsible for your work and for following your institution's rules on AI and authorship. Do not use NexScholar to invent data, results or sources, to present someone else's work as your own, or to break an examination rule.",
          ],
        },
        {
          title: "Your content",
          body: [
            "You keep all rights in what you upload and write. You give us permission to store and process it only to provide the service. You confirm that you may upload it.",
          ],
        },
        {
          title: "Acceptable use",
          body: [
            "Do not try to reach other people's data, disrupt the service, get around usage limits, upload harmful files or break the law.",
          ],
        },
        {
          title: "Ending the agreement",
          body: [
            "You can delete your account at any time. We may suspend an account that breaks these terms, and will say why unless the law prevents it.",
          ],
        },
        {
          title: "Availability and liability",
          body: [
            "We work to keep the service available but cannot promise that it will never be interrupted. Keep your own copies of important work. [Liability limits and governing law to be added after legal review.]",
          ],
        },
        {
          title: "Changes",
          body: [
            "If we change these terms in a way that matters, we will tell you by email before the change applies.",
          ],
        },
      ]}
    />
  );
}
