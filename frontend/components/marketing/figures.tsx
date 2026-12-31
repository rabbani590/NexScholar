import * as React from "react";
import { Check, CircleAlert, FileText, MessageSquareText } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { pad, skillsByNumber } from "@/lib/catalogue";
import { cn } from "@/lib/utils";

/** Frame for drawings of the workspace. The caption always says what the reader is looking at. */
function Figure({
  caption,
  className,
  children,
}: {
  caption: React.ReactNode;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <figure className={cn("min-w-0", className)}>
      <div className="overflow-hidden rounded-lg border bg-card text-card-foreground shadow-card">{children}</div>
      <figcaption className="mt-3 text-sm text-muted-foreground in-[.bg-navy]:text-navy-muted">{caption}</figcaption>
    </figure>
  );
}

const routeSteps = [
  { does: "Reads the field", detail: "Computer Science and AI, Engineering and Technology" },
  { does: "Picks the skills", detail: null },
  { does: "Searches the literature", detail: "Crossref, OpenAlex, PubMed, Semantic Scholar" },
  {
    does: "Grades each possible gap",
    detail: "With the papers for it, the papers against it and the reason for the grade",
  },
  { does: "Saves the report to your project", detail: "Sources and search dates included" },
];

export function RouteFigure({ className }: { className?: string }) {
  return (
    <Figure className={className} caption="How one request moves through NexScholar. Diagram, not a live result.">
      <div className="flex gap-3 border-b bg-muted px-5 py-4">
        <MessageSquareText aria-hidden className="mt-1 size-4 shrink-0 text-link" />
        <p className="font-document text-lg leading-snug">
          Help me identify research gaps in AI-based predictive maintenance.
        </p>
      </div>
      <ol className="px-5 py-5">
        {routeSteps.map((s, i) => (
          <li key={s.does} className="relative grid grid-cols-[1rem_1fr] gap-x-4 pb-5 last:pb-0">
            {i < routeSteps.length - 1 ? (
              <span aria-hidden className="absolute top-3 left-[7px] h-full w-0.5 bg-primary" />
            ) : null}
            <span aria-hidden className="relative mt-1.5 size-4 rounded-full border-2 border-primary bg-card" />
            <div>
              <p className="font-medium">{s.does}</p>
              {s.detail ? (
                <p className="text-sm text-muted-foreground">{s.detail}</p>
              ) : (
                <ul className="mt-1.5 flex flex-wrap gap-1.5">
                  {skillsByNumber(1, 2, 3).map((k) => (
                    <li key={k.id}>
                      <Badge variant="secondary">
                        {pad(k.number)} {k.name}
                      </Badge>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </li>
        ))}
      </ol>
    </Figure>
  );
}

const stages = [
  { name: "Question", skills: "Topic, gaps, objectives", href: "discovery" },
  { name: "Literature", skills: "Search, screening, matrix", href: "discovery" },
  { name: "Design", skills: "Method, sample, ethics", href: "design" },
  { name: "Analysis", skills: "Statistics, coding, models", href: "analysis" },
  { name: "Thesis", skills: "Chapters, citations, figures", href: "development" },
  { name: "Beyond", skills: "Viva, journals, funding", href: "publication" },
];

export function JourneyDiagram() {
  return (
    <ol className="grid gap-0 md:grid-cols-6">
      {stages.map((s, i) => (
        <li
          key={s.name}
          className="relative grid grid-cols-[1.25rem_1fr] gap-x-4 pb-7 last:pb-0 md:block md:pr-4 md:pb-0"
        >
          <span
            aria-hidden
            className={cn(
              "absolute top-2 left-[9px] h-full w-0.5 bg-primary md:top-[9px] md:left-0 md:h-0.5 md:w-full",
              i === stages.length - 1 && "h-0 md:bg-linear-to-r md:from-gold md:to-transparent",
            )}
          />
          <span
            aria-hidden
            className={cn(
              "relative block size-5 rounded-full border-2 bg-background",
              i === stages.length - 1 ? "border-gold bg-gold" : "border-primary",
            )}
          />
          <a
            href={`/research-skills#${s.href}`}
            className="block outline-none hover:text-link focus-visible:text-link md:mt-4"
          >
            <span className="block font-heading text-xl font-bold">{s.name}</span>
            <span className="block text-sm text-muted-foreground">{s.skills}</span>
          </a>
        </li>
      ))}
    </ol>
  );
}

// Student (1908), "The probable error of a mean", Biometrika 6(1), table of sleep gained under two drugs (hours).
const drugA = [0.7, -1.6, -0.2, -1.2, -0.1, 3.4, 3.7, 0.8, 0.0, 2.0];
const drugB = [1.9, 0.8, 1.1, 0.1, -0.1, 4.4, 5.5, 1.6, 4.6, 3.4];

export function SleepFigure({ className }: { className?: string }) {
  const y = (v: number) => 190 - ((v + 2) / 8) * 170;
  return (
    <Figure
      className={className}
      caption={
        <>
          A real worked example: the ten-patient sleep data in Student, &ldquo;The probable error of a mean&rdquo;,{" "}
          <cite>Biometrika</cite>, 1908. Each line is one patient.
        </>
      }
    >
      <div className="grid sm:grid-cols-[1.1fr_1fr]">
        <svg
          viewBox="0 0 280 222"
          role="img"
          aria-label="Paired plot of extra hours of sleep. Nine of ten patients slept longer with drug 2 than with drug 1, and one showed no difference."
          className="w-full border-b p-4 sm:border-r sm:border-b-0"
        >
          {[-2, 0, 2, 4, 6].map((v) => (
            <g key={v}>
              <line x1="34" x2="270" y1={y(v)} y2={y(v)} stroke="var(--border)" strokeWidth={v === 0 ? 2 : 1} />
              <text x="26" y={y(v) + 4} textAnchor="end" fontSize="11" fill="var(--muted-foreground)">
                {v}
              </text>
            </g>
          ))}
          {drugA.map((a, i) => (
            <g key={i}>
              <line
                x1="85"
                x2="220"
                y1={y(a)}
                y2={y(drugB[i])}
                stroke="var(--chart-1)"
                strokeWidth="1.5"
                opacity="0.55"
              />
              <circle cx="85" cy={y(a)} r="4" fill="var(--chart-1)" />
              <circle cx="220" cy={y(drugB[i])} r="4" fill="var(--chart-2)" />
            </g>
          ))}
          <text x="85" y="215" textAnchor="middle" fontSize="12" fill="var(--foreground)">
            Drug 1
          </text>
          <text x="220" y="215" textAnchor="middle" fontSize="12" fill="var(--foreground)">
            Drug 2
          </text>
        </svg>
        <div className="p-5 text-sm">
          <p className="font-medium">Paired t-test</p>
          <dl className="mt-3 grid grid-cols-[1fr_auto] gap-x-4 gap-y-2 tabular-nums">
            <dt className="text-muted-foreground">Mean difference</dt>
            <dd>1.58 h</dd>
            <dt className="text-muted-foreground">95% interval</dt>
            <dd>0.70 to 2.46</dd>
            <dt className="text-muted-foreground">t (9)</dt>
            <dd>4.06</dd>
            <dt className="text-muted-foreground">p</dt>
            <dd>0.0028</dd>
            <dt className="text-muted-foreground">
              Effect size (d<sub>z</sub>)
            </dt>
            <dd>1.28</dd>
            <dt className="text-muted-foreground">n</dt>
            <dd>10 pairs</dd>
          </dl>
          <p className="mt-4 border-t pt-3 text-muted-foreground">
            Limit: with ten patients the interval is wide, and one difference (4.6 h) is far from the rest.
          </p>
        </div>
      </div>
    </Figure>
  );
}

const checks = [
  {
    ref: "Page, M. J., et al. (2021). The PRISMA 2020 statement. BMJ, 372, n71.",
    doi: "10.1136/bmj.n71",
    status: "Matches the registry",
    ok: true,
  },
  {
    ref: "The same reference with the year typed as 2019",
    doi: "10.1136/bmj.n71",
    status: "Year differs from the registry",
    ok: false,
  },
  { ref: "A reference with no DOI", doi: "None given", status: "Could not be checked", ok: false },
];

export function ReferenceFigure({ className }: { className?: string }) {
  return (
    <Figure
      className={className}
      caption="The three answers a reference check can give. A reference that could not be checked is never shown as correct."
    >
      <ul className="divide-y">
        {checks.map((c) => (
          <li key={c.ref} className="p-5">
            <p className="font-document">{c.ref}</p>
            <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
              <span className="text-muted-foreground">DOI: {c.doi}</span>
              <Badge variant={c.ok ? "success" : "warning"}>
                {c.ok ? <Check aria-hidden /> : <CircleAlert aria-hidden />}
                {c.status}
              </Badge>
            </div>
          </li>
        ))}
      </ul>
    </Figure>
  );
}

const fits = [
  { q: "Does a new coating reduce wear?", fit: "Design of experiments", why: "Factors can be set and repeated" },
  {
    q: "How do nurses decide when to escalate care?",
    fit: "Interviews with thematic analysis",
    why: "The question asks how, not how many",
  },
  {
    q: "What did this treaty mean to those who signed it?",
    fit: "Archival research",
    why: "No sample size or hypothesis is needed",
  },
];

export function MethodFigure({ className }: { className?: string }) {
  return (
    <Figure className={className} caption="Three example questions and the kind of design each calls for.">
      <ul className="divide-y">
        {fits.map((f) => (
          <li key={f.q} className="grid gap-1 p-5">
            <p className="font-document text-lg leading-snug">{f.q}</p>
            <p className="font-medium text-link">{f.fit}</p>
            <p className="text-sm text-muted-foreground">{f.why}</p>
          </li>
        ))}
      </ul>
    </Figure>
  );
}

const chapters = [
  "Introduction",
  "Literature Review",
  "Research Methodology",
  "Results",
  "Discussion",
  "Conclusion",
  "References",
  "Appendices",
];

export function ThesisFigure({ className }: { className?: string }) {
  return (
    <Figure
      className={className}
      caption="Layout of the thesis workspace, drawn with example text. AI suggestions stay marked until you accept them."
    >
      <div className="grid sm:grid-cols-[11.5rem_1fr]">
        <ol className="border-b bg-muted p-3 text-sm sm:border-r sm:border-b-0">
          {chapters.map((c, i) => (
            <li
              key={c}
              className={cn(
                "flex items-center gap-2 rounded-md px-2 py-1.5",
                i === 4 ? "bg-card font-medium" : "text-muted-foreground",
              )}
            >
              <FileText aria-hidden className="size-3.5 shrink-0" />
              {c}
            </li>
          ))}
        </ol>
        <div className="p-5">
          <p className="font-heading text-xl font-bold">Discussion</p>
          <p className="mt-3 font-document">
            The second objective asked whether maintenance crews act on the alerts they receive.
          </p>
          <div className="mt-4 border-l-2 border-primary bg-accent p-3">
            <Badge>AI suggestion</Badge>
            <p className="mt-2 font-document">Return to objective 2 here and say which result answers it.</p>
          </div>
          <div className="mt-4 rounded-md border p-3 text-sm">
            <p className="font-medium">Supervisor comment</p>
            <p className="text-muted-foreground">
              Please state the limits of the interview sample before you generalise.
            </p>
          </div>
        </div>
      </div>
    </Figure>
  );
}
