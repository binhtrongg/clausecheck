// Display-only Trace primitives copied from shadcn/ui; collapsible parts are not needed here.
import type * as React from "react";
import { cn } from "../../lib/cn";

export function Trace({ className, ...props }: React.ComponentProps<"div">) {
  return <div data-slot="trace" className={cn("flex w-full min-w-0 flex-col gap-2", className)} {...props} />;
}

export function TraceLine({ className, status, ...props }: React.ComponentProps<"span"> & { status?: "running" | "error" | "pending" }) {
  return <span data-slot="trace-line" data-status={status} className={cn("flex w-fit max-w-full min-w-0 items-center gap-2 text-sm text-muted-foreground", className)} {...props} />;
}

export function TraceIcon({ className, ...props }: React.ComponentProps<"span">) {
  return <span data-slot="trace-icon" aria-hidden="true" className={cn("flex size-4 shrink-0 items-center justify-center", className)} {...props} />;
}

export function TraceTitle({ className, ...props }: React.ComponentProps<"span">) {
  return <span data-slot="trace-title" className={cn("min-w-0", className)} {...props} />;
}
