import { createContext } from "react";

export interface CitationScopeValue {
  /** Distinguishes chips of different turns that cite the same article. */
  turnId: string;
  registerChip: (key: string, element: HTMLElement | null) => void;
}

export const CitationScope = createContext<CitationScopeValue>({
  turnId: "",
  registerChip: () => undefined,
});
