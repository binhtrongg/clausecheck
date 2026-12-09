import type { Citation } from "../api/types";
import { CitationChip, type OpenCitation } from "./Citation";

interface Props {
  citations: readonly Citation[];
  onOpenCitation: OpenCitation;
}

/** Cited articles that the answer text does not mention inline. */
export function CitationList({ citations, onOpenCitation }: Props) {
  if (citations.length === 0) return null;
  return (
    <ul className="-mx-1 flex flex-wrap" aria-label="Điều luật được trích dẫn">
      {citations.map((citation) => (
        <li key={`${citation.article_no}/${citation.clause_no ?? ""}`}>
          <CitationChip citation={citation} onOpen={onOpenCitation} />
        </li>
      ))}
    </ul>
  );
}
