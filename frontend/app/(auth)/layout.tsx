import type { Metadata } from "next";
import Link from "next/link";
import { Logo } from "@/components/ui/logo";
import { ThemeToggle } from "@/components/ui/theme-toggle";
import { site } from "@/lib/site";

export const metadata: Metadata = { robots: { index: false } };

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-dvh lg:grid-cols-[1fr_1.25fr]">
      <aside className="hidden flex-col justify-between bg-navy p-10 text-navy-foreground lg:flex dark:border-r dark:border-navy-border">
        <Link
          href="/"
          className="w-fit rounded-md outline-none focus-visible:ring-[3px] focus-visible:ring-ring"
          aria-label="NexScholar home"
        >
          <Logo />
        </Link>
        <div>
          <p className="font-heading text-4xl leading-tight font-bold">{site.tagline}</p>
          <p className="mt-4 max-w-sm text-lg text-navy-muted">
            34 research skills and eight disciplines, working from one project.
          </p>
        </div>
        <p className="text-sm text-navy-muted">Your documents are private unless you share a project.</p>
      </aside>
      <div className="flex flex-col">
        <header className="flex items-center justify-between p-4 lg:justify-end">
          <Link
            href="/"
            className="rounded-md outline-none focus-visible:ring-[3px] focus-visible:ring-ring lg:hidden"
            aria-label="NexScholar home"
          >
            <Logo />
          </Link>
          <ThemeToggle />
        </header>
        <main className="mx-auto w-full max-w-md flex-1 px-gutter py-8 lg:py-16">{children}</main>
      </div>
    </div>
  );
}
