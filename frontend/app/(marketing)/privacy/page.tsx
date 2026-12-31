import type { Metadata } from "next";
import { LegalPage } from "@/components/marketing/legal-page";

export const metadata: Metadata = {
  title: "Privacy Policy",
  description: "What NexScholar collects, why, who receives it and how to delete it.",
};

export default function Page() {
  return (
    <LegalPage
      title="Privacy Policy"
      intro="Your research is confidential by default. This page explains what we hold, who else receives it and how you can remove it."
      sections={[
        {
          title: "What we collect",
          body: [
            "Account details: your name, email address, a protected form of your password and your role. If you sign in with Google, we receive your name and email address from Google.",
            "Research content: the projects, documents, datasets, notes, conversations and chapters you create or upload.",
            "Usage records: which skill and model a request used, how many tokens it took and what it cost.",
            "Security records: sign-ins and important account actions.",
          ],
        },
        {
          title: "Why we use it",
          body: [
            "To run the service you asked for, keep it secure, take payment, apply your AI allowance and answer your questions. We do not sell personal data, and we do not use your research content for advertising.",
          ],
        },
        {
          title: "Who else receives it",
          body: [
            "Anthropic receives the text needed to answer an AI request, including parts of documents you ask about.",
            "Academic services such as Crossref, OpenAlex, PubMed, Semantic Scholar and, if you connect it, Zotero receive your search terms or the identifiers being checked.",
            "Payment providers (Cashfree, Razorpay or Stripe, depending on what you choose) receive your billing details, including the phone number that Cashfree asks for. We do not keep that number. We do not store card numbers.",
            "Hosting, email and error-monitoring providers process data on our behalf.",
          ],
        },
        {
          title: "Supervisors and universities",
          body: [
            "A supervisor can open a project only after its owner gives access, and the owner can withdraw it. If your university pays for your seat, its administrators see membership and usage totals. They do not see your research content.",
          ],
        },
        {
          title: "Participant and sensitive data",
          body: [
            "You are responsible for having permission to upload data about other people. Remove identifying details first, and follow your ethics approval and data management plan.",
          ],
        },
        {
          title: "How long we keep it",
          body: [
            "We keep your content while your account is open. You can delete documents, conversations and projects yourself. When you delete your account, its content is removed. Copies in backups and records that the law requires, such as invoices, last longer. [Retention periods to be confirmed.]",
          ],
        },
        {
          title: "Your rights",
          body: [
            "Depending on where you live, you may have the right to see, correct, export, restrict or delete your personal data, and to complain to a data protection authority. Contact us to use these rights.",
          ],
        },
        {
          title: "Cookies",
          body: [
            "We use the cookies that sign-in and security need: one keeps your session and one protects forms against forged requests. Your colour theme is stored in your browser.",
          ],
        },
      ]}
    />
  );
}
