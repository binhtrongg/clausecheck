import type { Citation } from "../api/types";
import { splitCitationMarkers } from "../chat/citationMarkers";
import { Button } from "@/components/ui/button";

export function citationLabel(citation: Citation): string {
  const clause = citation.clause_no ? ` · khoản ${citation.clause_no}` : "";
  return `Điều ${citation.article_no}${clause}`;
}

interface ChipProps {
  citation: Citation;
  onOpen: (citation: Citation) => void;
}

/** A tappable reference to one article; opens its original wording. */
export function CitationChip({ citation, onOpen }: ChipProps) {
  return (
    <Button
      type="button"
      variant="ghost"
      className="mx-1 h-6 rounded-full bg-primary/10 px-2 text-[13px] font-medium text-primary hover:bg-primary/15 hover:text-primary"
      onClick={() => onOpen(citation)}
    >
      {citationLabel(citation)}
    </Button>
  );
}

interface TextProps {
  text: string;
  citations: readonly Citation[];
  onOpenCitation: (citation: Citation) => void;
}

/** Plain text in which every "[Điều N]" marker of a known citation becomes a chip. */
export function CitedText({ text, citations, onOpenCitation }: TextProps) {
  return splitCitationMarkers(text, citations).map((segment, index) =>
    segment.kind === "text" ? (
      segment.text
    ) : (
      <CitationChip key={index} citation={segment.citation} onOpen={onOpenCitation} />
    ),
  );
}
