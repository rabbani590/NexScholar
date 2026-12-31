import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { Container, Ledger, SkillRows } from "@/components/marketing/sections";
import { Button } from "@/components/ui/button";
import { categories, pad, skills, skillsIn } from "@/lib/catalogue";

type Props = { params: Promise<{ id: string }> };

export const dynamicParams = false;
export const generateStaticParams = () => skills.map(({ id }) => ({ id }));

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { id } = await params;
  const skill = skills.find((s) => s.id === id);
  return skill ? { title: skill.name, description: skill.summary } : {};
}

export default async function Page({ params }: Props) {
  const { id } = await params;
  const skill = skills.find((s) => s.id === id);
  if (!skill) notFound();
  const category = categories.find((c) => c.id === skill.category)!;
  const related = skillsIn(skill.category)
    .filter((s) => s.id !== skill.id)
    .slice(0, 4);

  return (
    <Container className="py-10 md:py-14">
      <Link
        href={`/research-skills#${category.id}`}
        className="inline-flex items-center gap-1.5 text-sm font-medium text-link underline-offset-4 hover:underline"
      >
        <ArrowLeft aria-hidden className="size-4" />
        {category.name}
      </Link>
      <div className="mt-6 grid gap-12 lg:grid-cols-[1.6fr_1fr] lg:gap-16">
        <div>
          <p aria-hidden className="font-heading text-2xl font-bold text-link">
            {pad(skill.number)}
          </p>
          <h1 className="font-heading text-4xl leading-tight font-bold tracking-tight md:text-[2.75rem]">
            {skill.name}
          </h1>
          <p className="mt-5 text-lg text-muted-foreground">{skill.summary}</p>
          <div className="mt-10">
            <Ledger
              items={[
                { term: "You bring", text: skill.inputs },
                {
                  term: "You get",
                  text: (
                    <ul className="grid gap-1.5">
                      {skill.outputs.map((o) => (
                        <li key={o} className="text-foreground">
                          {o}
                        </li>
                      ))}
                    </ul>
                  ),
                },
              ]}
            />
          </div>
        </div>
        <aside className="self-start rounded-lg border bg-card shadow-card p-6">
          <h2 className="text-sm font-semibold">Ask for example</h2>
          <blockquote className="mt-3 border-l-2 border-gold pl-4 font-document text-xl leading-snug">
            {skill.prompt}
          </blockquote>
          <Button asChild className="mt-6 w-full">
            <Link href={`/login?next=${encodeURIComponent("/skills")}`}>Open in the workspace</Link>
          </Button>
          <p className="mt-3 text-sm text-muted-foreground">
            Needs a Premium Researcher subscription or a university seat.
          </p>
        </aside>
      </div>
      <section className="mt-16">
        <h2 className="font-heading text-2xl font-bold">More in {category.name.toLowerCase()}</h2>
        <div className="mt-5">
          <SkillRows skills={related} />
        </div>
      </section>
    </Container>
  );
}
