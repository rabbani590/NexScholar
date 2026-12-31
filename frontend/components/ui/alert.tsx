import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const alertVariants = cva(
  "relative grid w-full items-start gap-y-1 rounded-lg border px-4 py-3 text-sm has-[>svg]:grid-cols-[1rem_1fr] has-[>svg]:gap-x-3 [&>svg]:size-4 [&>svg]:translate-y-0.5",
  {
    variants: {
      variant: {
        default: "bg-card text-card-foreground",
        info: "border-link/35 bg-link/8 [&>svg]:text-link",
        success: "border-success/40 bg-success/8 [&>svg]:text-success-text",
        warning: "border-warning/40 bg-warning/8 [&>svg]:text-warning-text",
        destructive: "border-destructive/40 bg-destructive/8 [&>svg]:text-destructive-text",
      },
    },
    defaultVariants: { variant: "default" },
  },
);

function Alert({ className, variant, ...props }: React.ComponentProps<"div"> & VariantProps<typeof alertVariants>) {
  return (
    <div
      data-slot="alert"
      role={variant === "destructive" ? "alert" : "status"}
      className={cn(alertVariants({ variant }), className)}
      {...props}
    />
  );
}
function AlertTitle({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="alert-title"
      className={cn("font-medium in-[[data-slot=alert]:has(>svg)]:col-start-2", className)}
      {...props}
    />
  );
}
function AlertDescription({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="alert-description"
      className={cn("text-muted-foreground in-[[data-slot=alert]:has(>svg)]:col-start-2", className)}
      {...props}
    />
  );
}

export { Alert, AlertTitle, AlertDescription };
