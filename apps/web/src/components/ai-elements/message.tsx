import type { ComponentProps, HTMLAttributes } from "react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export type MessageProps = HTMLAttributes<HTMLDivElement> & {
  from: "user" | "assistant";
};

export const Message = ({ className, from, ...props }: MessageProps) => (
  <div
    className={cn(
      "group flex w-full flex-col gap-2",
      from === "user" ? "is-user items-end" : "is-assistant",
      className,
    )}
    {...props}
  />
);

export const MessageContent = ({ className, ...props }: HTMLAttributes<HTMLDivElement>) => (
  <div
    className={cn(
      "flex min-w-0 max-w-full flex-col gap-3",
      "group-[.is-user]:max-w-[85%] group-[.is-user]:rounded-[18px] group-[.is-user]:bg-secondary",
      "group-[.is-user]:px-4 group-[.is-user]:py-2.5 group-[.is-user]:whitespace-pre-wrap",
      "group-[.is-user]:wrap-anywhere",
      className,
    )}
    {...props}
  />
);

export const MessageActions = ({ className, ...props }: ComponentProps<"div">) => (
  <div className={cn("-ml-2 flex items-center gap-1", className)} {...props} />
);

export type MessageActionProps = ComponentProps<typeof Button> & { label: string };

/** Icon button; `label` is its accessible name. */
export const MessageAction = ({ label, className, ...props }: MessageActionProps) => (
  <Button
    aria-label={label}
    className={cn("text-muted-foreground", className)}
    size="icon"
    type="button"
    variant="ghost"
    {...props}
  />
);
