import Link from "next/link";
import { footerGroups } from "@/components/marketing/nav";
import { Logo } from "@/components/ui/logo";
import { site } from "@/lib/site";

export function SiteFooter() {
  return (
    <footer className="bg-navy text-navy-foreground">
      <div className="mx-auto grid max-w-page gap-10 px-gutter py-14 md:grid-cols-[1.4fr_repeat(3,1fr)]">
        <div>
          <Logo tagline />
          <p className="mt-4 text-sm text-navy-muted">{site.support}</p>
        </div>
        {footerGroups.map((g) => (
          <nav key={g.title} aria-label={g.title}>
            <h2 className="text-sm font-semibold">{g.title}</h2>
            <ul className="mt-3 grid gap-2.5 text-sm">
              {g.links.map((l) => (
                <li key={l.href}>
                  <Link
                    href={l.href}
                    className="text-navy-muted underline-offset-4 hover:text-navy-foreground hover:underline"
                  >
                    {l.label}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
        ))}
      </div>
      <p className="mx-auto max-w-page border-t border-navy-border px-gutter py-6 text-sm text-navy-muted">
        AI output can be wrong. NexScholar shows its sources so that you can check them, and the researcher stays
        responsible for the work.
      </p>
    </footer>
  );
}
