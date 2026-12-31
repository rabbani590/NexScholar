import type { Metadata } from "next";
import Link from "next/link";
import { Heading, Ledger, PageHero, Section, ClosingCta } from "@/components/marketing/sections";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

export const metadata: Metadata = {
  title: "For Universities",
  description:
    "Seats, departments, supervisor roles, central billing and reporting for universities and graduate schools.",
};

const roles = [
  ["Student", "Own projects, documents and thesis", "Nothing from other students"],
  ["Supervisor", "Projects a student has shared with them", "Projects that were not shared"],
  ["Institution administrator", "Seats, departments, members and usage totals", "Research content"],
];

export default function Page() {
  return (
    <>
      <PageHero
        title="Give every doctoral researcher the same start"
        intro="One agreement covers students, faculty and supervisors across your departments. Research content stays with the people who write it."
      >
        <Button asChild size="lg">
          <Link href="/contact?topic=university">Talk to us about seats</Link>
        </Button>
        <Button asChild size="lg" variant="outline">
          <Link href="/features">See the workspace</Link>
        </Button>
      </PageHero>
      <Section>
        <Heading>What an institution account includes</Heading>
        <div className="mt-10">
          <Ledger
            items={[
              {
                term: "Departments and seats",
                text: "Set up departments, invite members and move seats when people join or finish.",
              },
              {
                term: "Supervisor access",
                text: "Supervisors review chapters, leave comments and follow milestones for students who have shared a project.",
              },
              { term: "Central billing", text: "One annual contract with pricing that fits the number of seats." },
              { term: "Reporting", text: "See seats in use and overall usage, by department." },
            ]}
          />
        </div>
      </Section>
      <Section tone="muted">
        <Heading intro="Students decide which supervisor can open a project, and can withdraw that access.">
          Who can see what
        </Heading>
        <div className="mt-8 rounded-lg border bg-card">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Role</TableHead>
                <TableHead>Can see</TableHead>
                <TableHead>Cannot see</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {roles.map(([r, can, cannot]) => (
                <TableRow key={r}>
                  <TableCell className="font-medium">{r}</TableCell>
                  <TableCell>{can}</TableCell>
                  <TableCell className="text-muted-foreground">{cannot}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </Section>
      <ClosingCta
        title="Planning for a new intake?"
        text="Tell us how many researchers and departments you have, and we will prepare a quote."
        action={{ href: "/contact?topic=university", label: "Ask for a quote" }}
      />
    </>
  );
}
