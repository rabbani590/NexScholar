"use client";
import * as React from "react";
import { Switch as P } from "radix-ui";
import { cn } from "@/lib/utils";

function Switch({ className, ...props }: React.ComponentProps<typeof P.Root>) {
  return (
    <P.Root data-slot="switch" className={cn("peer inline-flex h-6 w-10 shrink-0 items-center rounded-full border border-transparent transition-colors outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50 disabled:opacity-55 data-[state=checked]:bg-primary data-[state=unchecked]:bg-input", className)} {...props}>
      <P.Thumb className="pointer-events-none block size-4.5 rounded-full bg-background transition-transform data-[state=checked]:translate-x-4.5 data-[state=unchecked]:translate-x-0.5" />
    </P.Root>
  );
}

export { Switch };
