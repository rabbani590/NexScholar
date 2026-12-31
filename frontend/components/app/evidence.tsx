/* eslint-disable @typescript-eslint/no-explicit-any */
"use client";
import Link from "next/link";
import { items, useApi } from "./client";
import { Badge, Card, Load } from "./kit";

type Tone = "neutral" | "good" | "warn" | "bad" | "info";
export const STANDING: Record<string, { text: string; tone: Tone }> = {
  directly_supported: { text: "Directly supported", tone: "good" },
  interpretation: { text: "Researcher's interpretation", tone: "info" },
  model_hypothesis: { text: "AI-generated hypothesis", tone: "warn" },
  unverified: { text: "Unverified", tone: "neutral" },
  contradicted: { text: "Contradicted", tone: "bad" },
};
export const StandingBadge = ({ value }: { value: string }) => (
  <Badge tone={STANDING[value].tone}>{STANDING[value].text}</Badge>
);

/** The claims of the evidence record that stand in a chapter as it was last saved. */
export function ChapterEvidence({ project, chapter }: { project: string; chapter: string }) {
  const q = useApi(`/projects/${project}/evidence/in-chapter/${chapter}`);
  return (
    <Card title="Claims in this chapter">
      <Load
        q={q}
        rows={2}
        empty={
          <p className="text-sm text-muted-foreground">
            No claim of the{" "}
            <Link className="text-link underline underline-offset-2 hover:decoration-2" href={`/evidence/${project}`}>
              evidence record
            </Link>{" "}
            stands in the saved text. You can collect claims from this chapter there.
          </p>
        }
      >
        {(d) => (
          <>
            <ul className="-my-3 divide-y divide-border">
              {items(d).map((r: any) => (
                <li key={r.id} className="py-3 text-sm">
                  <StandingBadge value={r.standing} />
                  <p className="mt-1.5">
                    {r.label}. {r.text}
                  </p>
                  {r.reason && <p className="mt-1 text-muted-foreground">{r.reason}</p>}
                </li>
              ))}
            </ul>
            <p className="mt-4 text-sm">
              <Link className="text-link underline underline-offset-2 hover:decoration-2" href={`/evidence/${project}`}>
                Open the evidence record
              </Link>
            </p>
          </>
        )}
      </Load>
    </Card>
  );
}
