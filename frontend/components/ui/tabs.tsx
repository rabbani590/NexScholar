"use client";
import * as React from "react";
import { Tabs as P } from "radix-ui";
import { cn } from "@/lib/utils";

function Tabs({ className, ...props }: React.ComponentProps<typeof P.Root>) {
  return <P.Root data-slot="tabs" className={cn("flex flex-col gap-4", className)} {...props} />;
}
function TabsList({ className, ...props }: React.ComponentProps<typeof P.List>) {
  return <P.List data-slot="tabs-list" className={cn("flex w-full gap-1 overflow-x-auto border-b", className)} {...props} />;
}
function TabsTrigger({ className, ...props }: React.ComponentProps<typeof P.Trigger>) {
  return <P.Trigger data-slot="tabs-trigger" className={cn("-mb-px inline-flex h-10 items-center gap-2 border-b-2 border-transparent px-3 text-sm font-medium whitespace-nowrap text-muted-foreground transition-colors outline-none hover:text-foreground focus-visible:bg-accent disabled:opacity-55 data-[state=active]:border-primary data-[state=active]:text-foreground [&_svg]:size-4", className)} {...props} />;
}
function TabsContent({ className, ...props }: React.ComponentProps<typeof P.Content>) {
  return <P.Content data-slot="tabs-content" className={cn("flex-1 outline-none", className)} {...props} />;
}

export { Tabs, TabsList, TabsTrigger, TabsContent };
