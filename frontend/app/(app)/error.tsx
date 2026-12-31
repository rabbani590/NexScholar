"use client";
import { Button, Notice } from "@/components/app/kit";
export default function AppError({ reset }: { error: Error; reset: () => void }) {
  return (
    <Notice
      tone="bad"
      title="This page ran into a problem"
      action={
        <Button size="sm" variant="outline" onClick={reset}>
          Try again
        </Button>
      }
    >
      Your saved work is not affected.
    </Notice>
  );
}
