"use client";
import * as React from "react";
import { Label as P } from "radix-ui";
import { cn } from "@/lib/utils";

function Label({ className, ...props }: React.ComponentProps<typeof P.Root>) {
  return (
    <P.Root
      data-slot="label"
      className={cn(
        "flex items-center gap-2 text-sm leading-none font-medium select-none peer-disabled:opacity-55",
        className,
      )}
      {...props}
    />
  );
}

export { Label };
