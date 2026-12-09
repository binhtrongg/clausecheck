import { ChevronRightIcon } from "lucide-react";
import type { ComponentProps, ReactNode } from "react";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import { cn } from "@/lib/utils";

/** Collapsible list of the steps behind an answer. */
export const ChainOfThought = Collapsible;

export type ChainOfThoughtHeaderProps = ComponentProps<typeof CollapsibleTrigger> & {
  icon?: ReactNode;
};

export const ChainOfThoughtHeader = ({
  className,
  icon,
  children,
  ...props
}: ChainOfThoughtHeaderProps) => (
  <CollapsibleTrigger
    className={cn(
      "group flex items-center gap-1.5 rounded-md text-sm text-muted-foreground transition-colors",
      "hover:text-foreground",
      className,
    )}
    {...props}
  >
    {icon}
    <span className="flex min-w-0 items-center gap-1.5">{children}</span>
    <ChevronRightIcon className="size-3.5 shrink-0 transition-transform group-data-[state=open]:rotate-90" />
  </CollapsibleTrigger>
);

export const ChainOfThoughtContent = ({
  className,
  ...props
}: ComponentProps<typeof CollapsibleContent>) => (
  <CollapsibleContent className={cn("mt-2 flex flex-col gap-2", className)} {...props} />
);

export type ChainOfThoughtStepProps = ComponentProps<"div"> & {
  icon: ReactNode;
  /** One line; a long label is cut with an ellipsis and shown whole in the tooltip. */
  label: string;
  /** Read by screen readers before the label ("Đang chạy", "Đã xong", ...). */
  announce: string;
  description?: string | null;
  status?: "complete" | "active" | "error";
};

const STEP_TONE = {
  complete: "text-muted-foreground",
  active: "text-foreground",
  error: "text-destructive",
} as const;

export const ChainOfThoughtStep = ({
  className,
  icon,
  label,
  announce,
  description,
  status = "complete",
  children,
  ...props
}: ChainOfThoughtStepProps) => (
  <div className={cn("flex gap-2 text-sm", STEP_TONE[status], className)} {...props}>
    <span className="mt-0.5 flex size-4 shrink-0 items-center justify-center">{icon}</span>
    <div className="flex min-w-0 flex-1 flex-col gap-0.5">
      <div className="truncate" title={label}>
        <span className="sr-only">{announce}: </span>
        <span>{label}</span>
      </div>
      {description && (
        <div className="truncate text-xs text-muted-foreground" title={description}>
          {description}
        </div>
      )}
      {children}
    </div>
  </div>
);
