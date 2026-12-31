"use client";
import * as React from "react";
import { RadioGroup as P } from "radix-ui";
import { cn } from "@/lib/utils";

function RadioGroup({ className, ...props }: React.ComponentProps<typeof P.Root>) {
  return <P.Root data-slot="radio-group" className={cn("grid gap-3", className)} {...props} />;
}
function RadioGroupItem({ className, ...props }: React.ComponentProps<typeof P.Item>) {
  return (
    <P.Item
      data-slot="radio-group-item"
      className={cn(
        "size-4.5 shrink-0 rounded-full border border-input bg-card outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50 disabled:opacity-55 data-[state=checked]:border-primary",
        className,
      )}
      {...props}
    >
      <P.Indicator className="flex items-center justify-center">
        <span className="size-2.5 rounded-full bg-primary" />
      </P.Indicator>
    </P.Item>
  );
}

export { RadioGroup, RadioGroupItem };
