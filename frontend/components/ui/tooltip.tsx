"use client";
import * as React from "react";
import { Tooltip as P } from "radix-ui";
import { cn } from "@/lib/utils";

/** The root layout already provides TooltipProvider. */
const TooltipProvider = P.Provider;
const Tooltip = P.Root;
const TooltipTrigger = P.Trigger;

function TooltipContent({ className, sideOffset = 6, ...props }: React.ComponentProps<typeof P.Content>) {
  return (
    <P.Portal>
      <P.Content
        data-slot="tooltip-content"
        sideOffset={sideOffset}
        className={cn("z-50 max-w-64 rounded-md bg-foreground px-3 py-1.5 text-xs text-background", className)}
        {...props}
      />
    </P.Portal>
  );
}

export { TooltipProvider, Tooltip, TooltipTrigger, TooltipContent };
