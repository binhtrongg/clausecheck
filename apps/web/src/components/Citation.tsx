import { useContext } from "react";
import type { Citation } from "../api/types";
import { splitCitationMarkers } from "../chat/citationMarkers";
import { CitationScope } from "./citationScope";
import { Button } from "@/components/ui/button";

export function citationLabel(citation: Citation): string {
  const clause = citation.clause_no ? ` · khoản ${citation.clause_no}` : "";
  return `Điều ${citation.article_no}${clause}`;
}

export type OpenCitation = (citation: Citation, origin?: string) => void;

interface ChipProps {
  citation: Citation;
  onOpen: OpenCitation;
}

/** A tappable reference to one article; opens its original wording. */
export function CitationChip({ citation, onOpen }: ChipProps) {
  const { turnId, registerChip } = useContext(CitationScope);
  const key = `${turnId}/${citationLabel(citation)}`;
  return (
    <Button
      ref={(element) => registerChip(key, element)}
      type="button"
      variant="ghost"
      className="mx-1 h-6 rounded-full bg-primary/10 px-2 text-[13px] font-medium text-primary hover:bg-primary/15 hover:text-primary"
      onClick={() => onOpen(citation, key)}
    >
      {citationLabel(citation)}
    </Button>
  );
}

interface TextProps {
  text: string;
  citations: readonly Citation[];
  onOpenCitation: OpenCitation;
}

/** Plain text in which every "[Điều N]" marker of a known citation becomes a chip. */
export function CitedText({ text, citations, onOpenCitation }: TextProps) {
  // The same article can be cited twice in one text, so the key counts occurrences.
  const seen = new Map<string, number>();
  return splitCitationMarkers(text, citations).map((segment) => {
    if (segment.kind === "text") return segment.text;
    const label = citationLabel(segment.citation);
    const occurrence = (seen.get(label) ?? 0) + 1;
    seen.set(label, occurrence);
    return (
      <CitationChip
        key={`${label}#${occurrence}`}
        citation={segment.citation}
        onOpen={onOpenCitation}
      />
    );
  });
}
