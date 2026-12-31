import type { Metadata } from "next";
import { CapabilityPage } from "@/components/marketing/capability-page";
import { RouteFigure } from "@/components/marketing/figures";

export const metadata: Metadata = {
  title: "AI Research Assistant",
  description:
    "Ask a research question in your own words. NexScholar picks the skills, searches the sources and shows its route.",
};

export default function Page() {
  return (
    <CapabilityPage
      title="Ask the question. See how it is answered."
      intro="The assistant reads your request, picks the research skills it needs and shows each step while it works. You always know which skill, tool and source an answer came from."
      figure={<RouteFigure />}
      work={{
        title: "What the assistant can do",
        items: [
          {
            term: "Choose skills for you",
            text: "A request can use one skill or several in order. You can also pick the skill yourself.",
          },
          {
            term: "Know your project",
            text: "Open a conversation inside a project and it works with that project's questions, papers and notes.",
          },
          {
            term: "Read what you attach",
            text: "Refer to PDF, Word, Excel, CSV, PowerPoint and text files in a conversation.",
          },
          { term: "Cite its sources", text: "Answers that draw on the literature list the records they used." },
          {
            term: "Keep the history",
            text: "Search, rename and delete conversations, and export a result when you need it elsewhere.",
          },
        ],
      }}
      steps={{
        title: "What happens to a request",
        items: [
          { term: "Route", text: "It identifies the discipline and the skills that fit." },
          { term: "Gather", text: "It collects project context and searches the academic sources needed." },
          {
            term: "Work",
            text: "Research tools do the lookups and the calculations. Claude, by Anthropic, writes the answer.",
          },
          { term: "Save", text: "You can keep the result in your project as a finding." },
        ],
      }}
      limits={{
        title: "Know before you rely on it",
        text: [
          "AI text can contain mistakes. Check the sources before you use a claim in your thesis.",
          "Your plan has a monthly AI allowance. The usage page shows what is left.",
          "What you write, and the parts of documents you ask about, are sent to Anthropic to produce the answer.",
        ],
      }}
      skillNumbers={[1, 2, 3, 6, 12]}
    />
  );
}
