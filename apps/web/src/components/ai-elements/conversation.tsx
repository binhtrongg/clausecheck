import { ArrowDownIcon } from "lucide-react";
import { useEffect, type ComponentProps } from "react";
import { StickToBottom, useStickToBottomContext } from "use-stick-to-bottom";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export type ConversationProps = ComponentProps<typeof StickToBottom>;

/** Scroll container that follows the newest content until the reader scrolls away. */
export const Conversation = ({ className, ...props }: ConversationProps) => (
  <StickToBottom
    className={cn("relative flex-1 overflow-y-hidden", className)}
    initial="instant"
    resize="smooth"
    // Not role="log": that implies a polite live region, which would read out every streamed chunk.
    role="region"
    {...props}
  />
);

export type ConversationContentProps = ComponentProps<typeof StickToBottom.Content>;

export const ConversationContent = ({ className, ...props }: ConversationContentProps) => (
  <StickToBottom.Content className={cn("flex flex-col gap-7 p-4", className)} {...props} />
);

export const ConversationScrollButton = ({
  className,
  ...props
}: ComponentProps<typeof Button>) => {
  const { isAtBottom, scrollToBottom } = useStickToBottomContext();
  if (isAtBottom) return null;
  return (
    <Button
      className={cn("absolute bottom-4 left-1/2 -translate-x-1/2 rounded-full", className)}
      onClick={() => void scrollToBottom()}
      size="icon"
      type="button"
      variant="outline"
      {...props}
    >
      <ArrowDownIcon />
    </Button>
  );
};

/** Jumps to the newest message whenever `resetKey` changes, e.g. another conversation opens. */
export const ConversationScrollReset = ({ resetKey }: { resetKey: string | undefined }) => {
  const { scrollToBottom } = useStickToBottomContext();
  useEffect(() => {
    void scrollToBottom("instant");
  }, [resetKey, scrollToBottom]);
  return null;
};
