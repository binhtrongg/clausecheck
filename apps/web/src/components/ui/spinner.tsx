import { LoaderCircleIcon } from "lucide-react";
import { cn } from "@/lib/utils";

/**
 * The one spinner of the app: a turning ring, one turn a second, with CSS transform only.
 * With "reduce motion" it stops turning and shows three still dots, so that it does not look
 * broken. Every loading mark goes through here so that the two cannot drift apart.
 */
export function Spinner({ className }: { className?: string }) {
  return (
    <span
      data-spinner
      aria-hidden="true"
      className={cn("inline-flex size-4 shrink-0 items-center justify-center", className)}
    >
      <LoaderCircleIcon className="size-full animate-spin motion-reduce:hidden motion-reduce:animate-none" />
      <span data-spinner-still className="hidden items-center gap-0.5 motion-reduce:inline-flex">
        <span className="size-[3px] rounded-full bg-current" />
        <span className="size-[3px] rounded-full bg-current" />
        <span className="size-[3px] rounded-full bg-current" />
      </span>
    </span>
  );
}
