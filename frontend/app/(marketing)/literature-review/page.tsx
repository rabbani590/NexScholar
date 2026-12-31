import type { Metadata } from "next";
import { CapabilityPage } from "@/components/marketing/capability-page";
import { ReferenceFigure } from "@/components/marketing/figures";

export const metadata: Metadata = {
  title: "Literature Review",
  description:
    "Search academic databases, verify DOIs, build a literature matrix and find research gaps backed by evidence.",
};

export default function Page() {
  return (
    <CapabilityPage
      title="A review built on papers that exist"
      intro="Search open academic databases from one place, check every reference against its registry, and turn what you read into a matrix and an argued gap."
      figure={<ReferenceFigure />}
      work={{
        title: "From search string to reference list",
        items: [
          {
            term: "Search",
            text: "Query Crossref, OpenAlex, PubMed and Semantic Scholar. Each result shows its source and the date it was retrieved.",
          },
          { term: "Verify", text: "Compare a DOI with its registry record: title, authors, year and journal." },
          {
            term: "Compare",
            text: "Put methods, samples, findings and limitations side by side in a literature matrix.",
          },
          {
            term: "Find gaps",
            text: "Each possible gap lists the papers that support it, those that speak against it, and what would make it stronger.",
          },
          { term: "Export", text: "Take references to your reference manager, or connect a Zotero library." },
        ],
      }}
      steps={{
        title: "How a review comes together",
        items: [
          { term: "Set the question", text: "Agree on concepts, search strings and what you will include." },
          { term: "Search and screen", text: "Record the database, search string, date and number of results." },
          { term: "Extract", text: "Fill the matrix with details from the papers you kept." },
          { term: "Synthesise", text: "Write by theme, with a gap you can defend." },
        ],
      }}
      limits={{
        title: "What it does not cover",
        text: [
          "Scopus and Web of Science need a subscription. Export your results there and import the file here.",
          "Many records carry an abstract only. Full text depends on what you upload.",
          "Finding no papers is reported as finding no papers. It is not presented as proof that none exist.",
        ],
      }}
      skillNumbers={[2, 3, 7, 13, 14, 28]}
    />
  );
}
