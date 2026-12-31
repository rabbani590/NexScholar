import * as React from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { pad, type Skill } from "@/lib/catalogue";
import { cn } from "@/lib/utils";

export function Container({ className, ...props }: React.ComponentProps<"div">) {
  return <div className={cn("mx-auto w-full max-w-page px-gutter", className)} {...props} />;
}

export function Section({
  className,
  children,
  tone = "plain",
  ...props
}: React.ComponentProps<"section"> & { tone?: "plain" | "muted" | "navy" }) {
  return (
    <section
      className={cn(
        "py-section",
        tone === "muted" && "border-y bg-card",
        tone === "navy" && "bg-navy text-navy-foreground dark:border-y dark:border-navy-border",
        className,
      )}
      {...props}
    >
      <Container>{children}</Container>
    </section>
  );
}

export function Heading({
  children,
  intro,
  className,
}: {
  children: React.ReactNode;
  intro?: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("max-w-2xl", className)}>
      <h2 className="font-heading text-3xl leading-tight font-bold tracking-tight md:text-4xl">{children}</h2>
      {intro ? <p className="mt-4 text-lg text-muted-foreground in-[.bg-navy]:text-navy-muted">{intro}</p> : null}
    </div>
  );
}

export function PageHero({
  title,
  intro,
  children,
  aside,
}: {
  title: string;
  intro: string;
  children?: React.ReactNode;
  aside?: React.ReactNode;
}) {
  return (
    <section className="border-b bg-card">
      <Container className={cn("py-14 md:py-20", aside && "grid items-center gap-10 lg:grid-cols-2 lg:gap-14")}>
        <div className="max-w-2xl">
          <h1 className="font-heading text-4xl leading-[1.1] font-bold tracking-tight md:text-[2.75rem]">{title}</h1>
          <p className="mt-5 text-lg text-muted-foreground">{intro}</p>
          {children ? <div className="mt-8 flex flex-wrap gap-3">{children}</div> : null}
        </div>
        {aside}
      </Container>
    </section>
  );
}

export function StartButtons({ secondary }: { secondary?: { href: string; label: string } }) {
  return (
    <>
      <Button asChild size="lg">
        <Link href="/register">Start your research journey</Link>
      </Button>
      {secondary ? (
        <Button asChild size="lg" variant="outline">
          <Link href={secondary.href}>{secondary.label}</Link>
        </Button>
      ) : null}
    </>
  );
}

/** Ruled two-column list: a term and what it means. */
export function Ledger({ items }: { items: { term: string; text: React.ReactNode }[] }) {
  return (
    <dl className="border-t">
      {items.map((i) => (
        <div key={i.term} className="grid gap-1 border-b py-5 md:grid-cols-[minmax(0,1fr)_minmax(0,2fr)] md:gap-8">
          <dt className="font-semibold">{i.term}</dt>
          <dd className="text-muted-foreground">{i.text}</dd>
        </div>
      ))}
    </dl>
  );
}

export function SkillRows({ skills }: { skills: Skill[] }) {
  return (
    <ul className="border-t">
      {skills.map((s) => (
        <li key={s.id} className="border-b">
          <Link
            href={`/research-skills/${s.id}`}
            className="group grid grid-cols-[2.25rem_1fr_1.25rem] items-baseline gap-x-2 py-4 outline-none hover:bg-accent focus-visible:bg-accent"
          >
            <span aria-hidden className="font-heading font-semibold text-link tabular-nums">
              {pad(s.number)}
            </span>
            <span>
              <span className="font-medium">{s.name}</span>
              <span className="mt-0.5 block text-sm text-muted-foreground">{s.summary}</span>
            </span>
            <ArrowRight
              aria-hidden
              className="size-4 self-center text-muted-foreground transition-transform group-hover:translate-x-0.5"
            />
          </Link>
        </li>
      ))}
    </ul>
  );
}

export function ClosingCta({
  title = "Bring the question you are working on now.",
  text = "Create an account, set up your first project and see which skills it needs.",
  action = { href: "/register", label: "Create account" },
}: {
  title?: string;
  text?: string;
  action?: { href: string; label: string };
}) {
  return (
    <Section tone="navy" className="border-b border-navy-border py-14 md:py-20">
      <div className="flex flex-col items-start justify-between gap-8 md:flex-row md:items-center">
        <Heading intro={text}>{title}</Heading>
        <div className="flex flex-wrap gap-3">
          <Button asChild size="lg">
            <Link href={action.href}>{action.label}</Link>
          </Button>
          <Button
            asChild
            size="lg"
            variant="outline"
            className="border-navy-muted bg-transparent text-navy-foreground hover:bg-navy-raised hover:text-navy-foreground"
          >
            <Link href="/pricing">See pricing</Link>
          </Button>
        </div>
      </div>
    </Section>
  );
}
