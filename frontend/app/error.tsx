"use client";
import { Button } from "@/components/ui/button";

export default function ErrorPage({ reset }: { error: Error; reset: () => void }) {
  return (
    <main className="mx-auto flex min-h-dvh max-w-xl flex-col items-start justify-center gap-5 px-5">
      <h1 className="font-heading text-4xl font-bold tracking-tight">This page could not be shown</h1>
      <p className="text-lg text-muted-foreground">
        Something failed while loading it. Your saved work is not affected.
      </p>
      <Button onClick={reset}>Try again</Button>
    </main>
  );
}
