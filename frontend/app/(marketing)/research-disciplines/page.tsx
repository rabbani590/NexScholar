import type { Metadata } from "next";
import { ClosingCta, Container, PageHero } from "@/components/marketing/sections";
import { disciplines } from "@/lib/catalogue";

export const metadata: Metadata = {
  title: "Research Disciplines",
  description: "Eight discipline packs with the methods, databases and citation styles that each field uses.",
};

export default function Page() {
  return (
    <>
      <PageHero
        title="Eight disciplines, each on its own terms"
        intro="What counts as good evidence depends on the field. NexScholar changes its methods, databases and advice to match yours."
      />
      <Container className="grid gap-12 py-12 lg:grid-cols-[14rem_1fr] lg:gap-16 lg:py-16">
        <nav aria-label="Disciplines" className="hidden self-start lg:sticky lg:top-24 lg:block">
          <ul className="grid gap-1 border-l">
            {disciplines.map((d) => (
              <li key={d.id}>
                <a
                  href={`#${d.id}`}
                  className="-ml-px block border-l-2 border-transparent py-1.5 pl-4 text-sm text-muted-foreground hover:border-primary hover:text-foreground"
                >
                  {d.name}
                </a>
              </li>
            ))}
          </ul>
        </nav>
        <div className="grid min-w-0 gap-16">
          {disciplines.map((d) => (
            <section key={d.id} id={d.id}>
              <h2 className="border-b-2 border-primary pb-3 font-heading text-3xl font-bold tracking-tight">
                {d.name}
              </h2>
              <p className="mt-4 text-muted-foreground">{d.subfields.join(", ")}.</p>
              <div className="mt-6 grid gap-8 md:grid-cols-2">
                <div>
                  <h3 className="font-semibold">Methods it knows</h3>
                  <ul className="mt-2 grid gap-1 text-muted-foreground">
                    {d.methods.map((m) => (
                      <li key={m}>{m}</li>
                    ))}
                  </ul>
                </div>
                <div className="grid content-start gap-6">
                  <div>
                    <h3 className="font-semibold">Databases it points you to</h3>
                    <p className="mt-2 text-muted-foreground">{d.databases.join(", ")}</p>
                  </div>
                  <div>
                    <h3 className="font-semibold">Usual citation styles</h3>
                    <p className="mt-2 text-muted-foreground">{d.citationStyles.join(", ")}</p>
                  </div>
                  <div className="rounded-lg border bg-card p-4">
                    <h3 className="font-semibold">What it will not push on you</h3>
                    <ul className="mt-2 grid gap-2 text-muted-foreground">
                      {d.doesNotImpose.map((t) => (
                        <li key={t}>{t}</li>
                      ))}
                    </ul>
                  </div>
                </div>
              </div>
            </section>
          ))}
          <p className="text-sm text-muted-foreground">
            Some of these databases need a library subscription. Search them through your library and import the
            results.
          </p>
        </div>
      </Container>
      <ClosingCta />
    </>
  );
}
