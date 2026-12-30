"use client";
import * as React from "react";
import { ScrollArea as P } from "radix-ui";
import { cn } from "@/lib/utils";

function ScrollArea({ className, children, ...props }: React.ComponentProps<typeof P.Root>) {
  return (
    <P.Root data-slot="scroll-area" className={cn("relative overflow-hidden", className)} {...props}>
      <P.Viewport className="size-full rounded-[inherit] outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50">{children}</P.Viewport>
      <P.Scrollbar orientation="vertical" className="flex w-2 touch-none p-px select-none"><P.Thumb className="relative flex-1 rounded-full bg-input" /></P.Scrollbar>
      <P.Scrollbar orientation="horizontal" className="flex h-2 touch-none flex-col p-px select-none"><P.Thumb className="relative flex-1 rounded-full bg-input" /></P.Scrollbar>
    </P.Root>
  );
}

export { ScrollArea };
