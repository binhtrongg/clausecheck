import type { ComponentProps } from "react";
import { Button } from "@/components/ui/button";

export type SuggestionProps = Omit<ComponentProps<typeof Button>, "onClick"> & {
  suggestion: string;
  onClick?: (suggestion: string) => void;
};

/** One tappable example question. */
export const Suggestion = ({ suggestion, onClick, children, ...props }: SuggestionProps) => (
  <Button onClick={() => onClick?.(suggestion)} type="button" variant="ghost" {...props}>
    {children ?? suggestion}
  </Button>
);
