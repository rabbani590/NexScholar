import type { Metadata } from "next";
import { CapabilityPage } from "@/components/marketing/capability-page";
import { ThesisFigure } from "@/components/marketing/figures";

export const metadata: Metadata = {
  title: "Thesis Workspace",
  description: "Write, version, review and export your thesis, with AI suggestions kept apart from your own text.",
};

export default function Page() {
  return (
    <CapabilityPage
      title="Your thesis, in your words"
      intro="Write every chapter in one place, with the versions, citations and supervisor comments that belong to it. AI help is there when you ask, and it is always marked."
      figure={<ThesisFigure />}
      work={{
        title: "What the workspace holds",
        items: [
          {
            term: "Eight sections",
            text: "Introduction, Literature Review, Research Methodology, Results, Discussion, Conclusion, References and Appendices.",
          },
          {
            term: "AI suggestions",
            text: "Ask for a clearer paragraph or a missing link. You accept or reject each suggestion.",
          },
          { term: "Version history", text: "Go back to an earlier version of a chapter at any time." },
          {
            term: "Consistency checks",
            text: "See where objectives, results and conclusions no longer match, and which citations are missing.",
          },
          {
            term: "Supervisor comments",
            text: "Give your supervisor access to a project, and take it away when you choose.",
          },
          { term: "Export", text: "Download the thesis as Word or PDF." },
        ],
      }}
      steps={{
        title: "How a chapter moves forward",
        items: [
          { term: "Plan", text: "List what the chapter must show and which objective it serves." },
          { term: "Write", text: "Draft in the editor beside your notes and references." },
          { term: "Review", text: "Your supervisor comments or asks for a revision." },
          { term: "Check and export", text: "Resolve the open points, then take the file." },
        ],
      }}
      limits={{
        title: "Authorship stays clear",
        text: [
          "Universities have different rules on AI in a thesis. Read yours, and declare your use where it is required.",
          "NexScholar does not change your findings to fit the argument.",
          "Nobody else can open your thesis unless you give them access.",
        ],
      }}
      skillNumbers={[9, 6, 7, 8, 11, 12]}
    />
  );
}
