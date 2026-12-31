import type { Metadata } from "next";
import { CapabilityPage } from "@/components/marketing/capability-page";
import { MethodFigure } from "@/components/marketing/figures";

export const metadata: Metadata = {
  title: "Research Methodology",
  description:
    "Design quantitative, qualitative, mixed, experimental, computational and theoretical research that fits your question.",
};

export default function Page() {
  return (
    <CapabilityPage
      title="A method your question calls for"
      intro="Work out which design can answer your research question, what it needs, and how to defend the choice to a committee."
      figure={<MethodFigure />}
      work={{
        title: "What you leave with",
        intro: "One protocol that recommends a design and says why the alternative was left out.",
        items: [
          {
            term: "Design and framework",
            text: "Quantitative, qualitative, mixed-method, experimental, computational, simulation, theoretical and review studies.",
          },
          {
            term: "Sampling",
            text: "Who or what to study, how many, and the reasoning behind the number where a number makes sense.",
          },
          { term: "Instruments", text: "Questionnaires and interview guides in which every question has a purpose." },
          { term: "Analysis plan", text: "How each question will be answered, decided before the data arrive." },
          { term: "Ethics", text: "What your plan triggers, with drafts of the information sheet and consent form." },
        ],
      }}
      steps={{
        title: "How the design is reached",
        items: [
          { term: "Start from the question", text: "What would count as an answer?" },
          { term: "Check what is possible", text: "Access, time, equipment and data come first." },
          { term: "Compare designs", text: "See what each option can and cannot show." },
          { term: "Write the protocol", text: "Record the choice, its threats and how you will handle them." },
        ],
      }}
      limits={{
        title: "What stays with you",
        text: [
          "The researcher and supervisor choose the design. NexScholar gives a recommendation and its reasons.",
          "Drafted ethics documents need your committee's approval. NexScholar cannot give it.",
          "Hypotheses and sample sizes are left out where your field does not use them.",
        ],
      }}
      skillNumbers={[4, 16, 23, 21, 22]}
    />
  );
}
