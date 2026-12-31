"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import {
  BarChart3,
  BookOpenText,
  Building2,
  Compass,
  CreditCard,
  Crown,
  FileText,
  FolderKanban,
  Gauge,
  LayoutDashboard,
  Library,
  LogOut,
  Menu,
  Search,
  ShieldCheck,
  Sparkles,
  UserRound,
  type LucideIcon,
} from "lucide-react";
import { api, useApi } from "./client";
import { SessionContext, type Me } from "./session";
import { ErrorNote, IconButton, Notice, Skeleton } from "./kit";
import { DISCOVER, TOGETHER, TRUST, WRITE, type Area } from "./areas";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { ThemeToggle } from "@/components/ui/theme-toggle";
import { Logo } from "@/components/ui/logo";
import { cn as cx } from "@/lib/utils";

type Item = { href: string; label: string; icon: LucideIcon; roles?: Me["role"][] };
const from = (list: Area[]): Item[] => list.map(({ href, label, icon }) => ({ href, label, icon }));
const groups: { title: string; items: Item[] }[] = [
  {
    title: "Workspace",
    items: [
      { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
      { href: "/assistant", label: "AI assistant", icon: Sparkles },
      { href: "/projects", label: "Projects", icon: FolderKanban },
      { href: "/skills", label: "Skills library", icon: Library },
    ],
  },
  {
    title: "Discover",
    items: [{ href: "/research", label: "Research Intelligence", icon: Compass }, ...from(DISCOVER)],
  },
  { title: "Write and publish", items: from(WRITE) },
  { title: "Check your work", items: from(TRUST) },
  { title: "Plan and work together", items: from(TOGETHER) },
  {
    title: "Sources and data",
    items: [
      { href: "/literature", label: "Literature", icon: BookOpenText },
      { href: "/documents", label: "Documents", icon: FileText },
      { href: "/statistics", label: "Statistics", icon: BarChart3 },
    ],
  },
  {
    title: "Oversight",
    items: [
      { href: "/institution", label: "Institution", icon: Building2, roles: ["institution_admin"] },
      { href: "/admin", label: "Administration", icon: ShieldCheck, roles: ["admin"] },
    ],
  },
  {
    title: "Account",
    items: [
      { href: "/usage", label: "Usage", icon: Gauge },
      { href: "/subscription", label: "Subscription", icon: CreditCard },
      { href: "/account", label: "Settings", icon: UserRound },
    ],
  },
];

function Nav({ me, onNavigate }: { me: Me; onNavigate?: () => void }) {
  const path = usePathname(),
    nav = useRef<HTMLElement>(null);
  // The menu is longer than a small screen, so the page you are on is brought into view.
  useEffect(() => {
    nav.current?.querySelector("[aria-current=page]")?.scrollIntoView({ block: "nearest" });
  }, [path]);
  return (
    <nav ref={nav} aria-label="Workspace" className="flex-1 space-y-6 overflow-y-auto px-3 py-4">
      {groups.map((g) => {
        const list = g.items.filter(
          (i) => !i.roles || i.roles.includes(me.role) || (i.href === "/institution" && !!me.institution_id),
        );
        if (!list.length) return null;
        return (
          <div key={g.title}>
            <p className="mb-1.5 px-3 text-xs text-sidebar-foreground/65">{g.title}</p>
            <ul className="space-y-0.5">
              {list.map(({ href, label, icon: Icon }) => {
                const on = path === href || path.startsWith(href + "/");
                return (
                  <li key={href}>
                    <Link
                      href={href}
                      onClick={onNavigate}
                      aria-current={on ? "page" : undefined}
                      className={cx(
                        "flex items-center gap-3 rounded-lg px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-sidebar-ring",
                        on
                          ? "bg-sidebar-primary font-medium text-sidebar-primary-foreground"
                          : "text-sidebar-foreground/85 hover:bg-sidebar-accent hover:text-sidebar-accent-foreground",
                      )}
                    >
                      <Icon className="size-4" aria-hidden />
                      {label}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>
        );
      })}
    </nav>
  );
}

const Brand = () => (
  <header>
    <Link
      href="/dashboard"
      aria-label="NexScholar dashboard"
      className="flex h-16 shrink-0 items-center px-6 text-sidebar-foreground"
    >
      <Logo />
    </Link>
  </header>
);

export function Shell({ children }: { children: React.ReactNode }) {
  const q = useApi<Me>("/me");
  const router = useRouter();
  const path = usePathname();
  const [open, setOpen] = useState(false);
  const [term, setTerm] = useState("");
  const signedOut = q.error?.status === 401;
  useEffect(() => {
    if (signedOut) router.replace(`/login?next=${encodeURIComponent(path + window.location.search)}`);
  }, [signedOut, router, path]);

  if (!q.data)
    return (
      <div className="mx-auto min-h-dvh max-w-xl bg-background p-8 pt-24 text-foreground">
        {q.error && !signedOut ? <ErrorNote error={q.error} retry={q.reload} /> : <Skeleton rows={4} />}
      </div>
    );
  const me = q.data;
  const logout = async () => {
    try {
      await api.post("/auth/logout");
    } finally {
      window.location.replace("/login");
    }
  };
  const side = (close?: () => void) => (
    <>
      <Brand />
      <Nav me={me} onNavigate={close} />
      <section aria-label="Your account" className="flex items-center gap-2 border-t border-sidebar-border p-4">
        <div className="min-w-0 flex-1">
          <p className="flex items-center gap-1.5 text-sm font-medium text-sidebar-foreground">
            <span className="truncate">{me.name}</span>
            {me.premium && <Crown className="size-3.5 shrink-0 text-gold" aria-label="Premium" />}
          </p>
          <p className="truncate text-xs text-sidebar-foreground/70">{me.email}</p>
        </div>
        <IconButton
          label="Sign out"
          icon={LogOut}
          onClick={logout}
          className="text-sidebar-foreground/80 hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
        />
      </section>
    </>
  );

  return (
    <SessionContext.Provider value={{ me, reload: q.reload }}>
      <a
        href="#main"
        className="sr-only z-50 rounded-lg bg-card px-4 py-2 focus:not-sr-only focus:fixed focus:top-3 focus:left-3"
      >
        Skip to content
      </a>
      <div className="min-h-dvh bg-background text-foreground lg:pl-[17rem]">
        <div className="fixed inset-y-0 left-0 hidden w-[17rem] flex-col bg-sidebar lg:flex">{side()}</div>
        <Sheet open={open} onOpenChange={setOpen}>
          <SheetContent
            side="left"
            aria-describedby={undefined}
            className="flex w-72 max-w-[85vw] flex-col gap-0 border-sidebar-border bg-sidebar p-0 text-sidebar-foreground lg:hidden"
          >
            <SheetTitle className="sr-only">Menu</SheetTitle>
            {side(() => setOpen(false))}
          </SheetContent>
        </Sheet>
        <div className="sticky top-0 z-30 flex h-16 items-center gap-3 border-b border-border bg-background/95 px-4 backdrop-blur sm:px-8">
          <IconButton label="Open menu" icon={Menu} onClick={() => setOpen(true)} className="lg:hidden" />
          <form
            role="search"
            className="relative max-w-md flex-1"
            onSubmit={(e) => {
              e.preventDefault();
              if (term.trim()) router.push(`/projects?q=${encodeURIComponent(term.trim())}`);
            }}
          >
            <Search
              className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
              aria-hidden
            />
            <input
              value={term}
              onChange={(e) => setTerm(e.target.value)}
              aria-label="Search projects"
              placeholder="Search your projects"
              className="h-9 w-full rounded-lg border border-border bg-card pr-3 pl-9 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
            />
          </form>
          <div className="ml-auto">
            <ThemeToggle />
          </div>
        </div>
        <main id="main" tabIndex={-1} className="mx-auto max-w-7xl px-4 py-6 outline-none sm:px-8 sm:py-8">
          {!me.email_verified && (
            <div className="mb-6">
              <Notice tone="warn" title="Verify your email">
                Open the link we sent to {me.email} to unlock every feature.
              </Notice>
            </div>
          )}
          {children}
        </main>
      </div>
    </SessionContext.Provider>
  );
}

/** Hides a page from roles that cannot use it. The API enforces the same rule. */
export function RoleGate({ me, roles, children }: { me: Me; roles: Me["role"][]; children: React.ReactNode }) {
  return roles.includes(me.role) ? (
    <>{children}</>
  ) : (
    <Notice tone="warn" title="Not available for your account">
      This area is for {roles.map((r) => r.replace("_", " ")).join(" and ")} accounts.
    </Notice>
  );
}
