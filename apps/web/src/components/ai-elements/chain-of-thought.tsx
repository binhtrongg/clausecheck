import { ChevronDownIcon, DotIcon, type LucideIcon } from "lucide-react";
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
    <span>{children}</span>
    <ChevronDownIcon className="size-3.5 transition-transform group-data-[state=open]:rotate-180" />
  </CollapsibleTrigger>
);

export const ChainOfThoughtContent = ({
  className,
  ...props
}: ComponentProps<typeof CollapsibleContent>) => (
  <CollapsibleContent className={cn("mt-2 flex flex-col gap-2", className)} {...props} />
);

export type ChainOfThoughtStepProps = ComponentProps<"div"> & {
  icon?: LucideIcon;
  label: ReactNode;
  description?: ReactNode;
  status?: "complete" | "active";
};

export const ChainOfThoughtStep = ({
  className,
  icon: Icon = DotIcon,
  label,
  description,
  status = "complete",
  children,
  ...props
}: ChainOfThoughtStepProps) => (
  <div
    className={cn(
      "flex gap-2 text-sm",
      status === "active" ? "text-foreground" : "text-muted-foreground",
      className,
    )}
    {...props}
  >
    <Icon className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
    <div className="flex min-w-0 flex-1 flex-col gap-1">
      <div>{label}</div>
      {description && <div className="text-xs">{description}</div>}
      {children}
    </div>
  </div>
);
