"use client";
import * as React from "react";
import { Checkbox as P } from "radix-ui";
import { Check } from "lucide-react";
import { cn } from "@/lib/utils";

function Checkbox({ className, ...props }: React.ComponentProps<typeof P.Root>) {
  return (
    <P.Root
      data-slot="checkbox"
      className={cn(
        "peer size-4.5 shrink-0 rounded-sm border border-input bg-card outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50 disabled:opacity-55 aria-invalid:border-destructive data-[state=checked]:border-primary data-[state=checked]:bg-primary data-[state=checked]:text-primary-foreground",
        className,
      )}
      {...props}
    >
      <P.Indicator className="flex items-center justify-center">
        <Check className="size-3.5" />
      </P.Indicator>
    </P.Root>
  );
}

export { Checkbox };
