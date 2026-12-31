import type { Metadata } from "next";
import { CapabilityPage } from "@/components/marketing/capability-page";
import { SleepFigure } from "@/components/marketing/figures";

export const metadata: Metadata = {
  title: "Statistical Analysis",
  description:
    "Computed statistics with assumption checks, effect sizes, intervals, charts and code that repeats the result.",
};

export default function Page() {
  return (
    <CapabilityPage
      title="Results you can explain to an examiner"
      intro="Upload a dataset and choose an analysis. You get the assumptions, the effect size, the interval and the limits beside the p-value."
      figure={<SleepFigure />}
      work={{
        title: "Analyses you can run",
        items: [
          { term: "Describe", text: "Descriptive statistics, missing data and distributions." },
          { term: "Compare groups", text: "t-tests, ANOVA, chi-square and non-parametric alternatives." },
          { term: "Relate variables", text: "Correlation, linear regression and logistic regression." },
          { term: "Measure", text: "Reliability and factor analysis for scales and questionnaires." },
          { term: "Follow over time", text: "Time series and survival analysis." },
          {
            term: "Combine studies",
            text: "Meta-analysis with heterogeneity, forest plots and checks for publication bias.",
          },
          { term: "Work with words", text: "Qualitative coding, with each theme traced to its quotations." },
        ],
      }}
      steps={{
        title: "From file to results section",
        items: [
          { term: "Upload", text: "A CSV or Excel file, profiled before anything is run." },
          { term: "Choose", text: "Pick the test, or describe your question and ask which one fits." },
          { term: "Check", text: "Read the assumptions first. A failed one is stated, with what to do." },
          { term: "Report", text: "Take the table, the chart and the code." },
        ],
      }}
      limits={{
        title: "How the numbers are made",
        text: [
          "Statistical code computes every value from your data. The language model explains the results but does not produce them.",
          "If an analysis cannot run, you see the reason and no number.",
          "Remove names and other identifying details from a dataset before you upload it.",
        ],
      }}
      skillNumbers={[5, 15, 16, 8, 30, 17]}
    />
  );
}
