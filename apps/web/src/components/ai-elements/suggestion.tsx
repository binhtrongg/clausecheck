import { useCallback, type ComponentProps } from "react";
import { Button } from "@/components/ui/button";

export type SuggestionProps = Omit<ComponentProps<typeof Button>, "onClick"> & {
  suggestion: string;
  onClick?: (suggestion: string) => void;
};

/** One tappable example question. */
export const Suggestion = ({ suggestion, onClick, children, ...props }: SuggestionProps) => {
  const handleClick = useCallback(() => onClick?.(suggestion), [onClick, suggestion]);
  return (
    <Button onClick={handleClick} type="button" variant="ghost" {...props}>
      {children ?? suggestion}
    </Button>
  );
};
