import type { Citation } from "../api/types";
import { splitCitationMarkers } from "../chat/citationMarkers";

interface Props {
  text: string;
  citations: readonly Citation[];
  onOpenCitation: (citation: Citation) => void;
}

/** Plain text only (never HTML), with "[Điều N]" markers turned into buttons. */
export function AnswerText({ text, citations, onOpenCitation }: Props) {
  return (
    <p className="answer-text">
      {splitCitationMarkers(text, citations).map((segment, index) =>
        segment.kind === "text" ? (
          <span key={index}>{segment.text}</span>
        ) : (
          <button
            key={index}
            type="button"
            className="citation-inline"
            onClick={() => onOpenCitation(segment.citation)}
          >
            {segment.text}
          </button>
        ),
      )}
    </p>
  );
}
