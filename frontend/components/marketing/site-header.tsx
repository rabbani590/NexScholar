"use client";
import * as React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ChevronDown, Menu } from "lucide-react";
import { mainLinks, productLinks } from "@/components/marketing/nav";
import { Button } from "@/components/ui/button";
import { Logo } from "@/components/ui/logo";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { ThemeToggle } from "@/components/ui/theme-toggle";
import { cn } from "@/lib/utils";

const linkClasses =
  "inline-flex h-10 items-center gap-1 rounded-md px-3 text-sm font-medium text-navy-muted outline-none hover:text-navy-foreground focus-visible:ring-[3px] focus-visible:ring-ring aria-[current=page]:text-navy-foreground aria-[current=page]:underline aria-[current=page]:decoration-gold aria-[current=page]:decoration-2 aria-[current=page]:underline-offset-8";

export function SiteHeader() {
  const pathname = usePathname();
  const [productOpen, setProductOpen] = React.useState(false);
  const [menuOpen, setMenuOpen] = React.useState(false);
  const current = (href: string) => (pathname === href || pathname.startsWith(`${href}/`) ? "page" : undefined);

  return (
    <header className="sticky top-0 z-40 border-b border-navy-border bg-navy-raised text-navy-foreground">
      <div className="mx-auto flex h-16 max-w-page items-center gap-2 px-gutter">
        <Link
          href="/"
          className="mr-4 flex rounded-md outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
          aria-label="NexScholar home"
        >
          <Logo />
        </Link>

        <nav aria-label="Main" className="hidden items-center lg:flex">
          <Popover open={productOpen} onOpenChange={setProductOpen}>
            <PopoverTrigger className={cn(linkClasses, "data-[state=open]:text-navy-foreground")}>
              Product <ChevronDown aria-hidden className="size-4" />
            </PopoverTrigger>
            <PopoverContent align="start" className="w-[34rem] p-2">
              <ul className="grid grid-cols-2">
                {productLinks.map((l) => (
                  <li key={l.href}>
                    <Link
                      href={l.href}
                      onClick={() => setProductOpen(false)}
                      aria-current={current(l.href)}
                      className="block rounded-md p-3 outline-none hover:bg-accent focus-visible:bg-accent"
                    >
                      <span className="block text-sm font-medium">{l.label}</span>
                      <span className="block text-sm text-muted-foreground">{l.line}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            </PopoverContent>
          </Popover>
          {mainLinks.map((l) => (
            <Link key={l.href} href={l.href} aria-current={current(l.href)} className={linkClasses}>
              {l.label}
            </Link>
          ))}
        </nav>

        <div className="ml-auto flex items-center gap-1 sm:gap-2">
          <ThemeToggle className="text-navy-foreground hover:bg-navy-foreground/10 hover:text-navy-foreground" />
          <Button
            asChild
            variant="ghost"
            className="hidden sm:inline-flex text-navy-foreground hover:bg-navy-foreground/10 hover:text-navy-foreground"
          >
            <Link href="/login">Sign in</Link>
          </Button>
          <Button asChild className="hidden sm:inline-flex">
            <Link href="/register">Create account</Link>
          </Button>
          <Sheet open={menuOpen} onOpenChange={setMenuOpen}>
            <SheetTrigger asChild>
              <Button
                variant="ghost"
                size="icon"
                className="lg:hidden text-navy-foreground hover:bg-navy-foreground/10 hover:text-navy-foreground"
                aria-label="Open menu"
              >
                <Menu className="size-5" />
              </Button>
            </SheetTrigger>
            <SheetContent>
              <SheetHeader>
                <SheetTitle>
                  <Logo />
                </SheetTitle>
                <SheetDescription className="sr-only">Site menu</SheetDescription>
              </SheetHeader>
              <nav
                aria-label="Mobile"
                className="px-3"
                onClick={(e) => {
                  if ((e.target as HTMLElement).closest("a")) setMenuOpen(false);
                }}
              >
                <ul>
                  {[
                    ...productLinks,
                    ...mainLinks,
                    { href: "/about", label: "About" },
                    { href: "/faq", label: "FAQ" },
                    { href: "/contact", label: "Contact" },
                  ].map((l) => (
                    <li key={l.href}>
                      <Link
                        href={l.href}
                        aria-current={current(l.href)}
                        className="block rounded-md px-2 py-2.5 outline-none hover:bg-accent focus-visible:bg-accent aria-[current=page]:font-semibold"
                      >
                        {l.label}
                      </Link>
                    </li>
                  ))}
                </ul>
                <div className="mt-5 grid gap-2 px-2 pb-6">
                  <Button asChild>
                    <Link href="/register">Create account</Link>
                  </Button>
                  <Button asChild variant="outline">
                    <Link href="/login">Sign in</Link>
                  </Button>
                </div>
              </nav>
            </SheetContent>
          </Sheet>
        </div>
      </div>
    </header>
  );
}
