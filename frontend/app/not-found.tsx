import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Logo } from "@/components/ui/logo";

export default function NotFound() {
  return (
    <main className="mx-auto flex min-h-dvh max-w-xl flex-col items-start justify-center gap-5 px-5">
      <Logo />
      <h1 className="font-heading text-4xl font-bold tracking-tight">This page does not exist</h1>
      <p className="text-lg text-muted-foreground">The address may be mistyped, or the page may have moved.</p>
      <Button asChild>
        <Link href="/">Go to the home page</Link>
      </Button>
    </main>
  );
}
