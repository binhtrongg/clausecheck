import type { Citation } from "../api/types";

export function citationLabel(citation: Citation): string {
  const clause = citation.clause_no ? `, khoản ${citation.clause_no}` : "";
  return `Điều ${citation.article_no}${clause}`;
}

interface Props {
  citations: readonly Citation[];
  onOpenCitation: (citation: Citation) => void;
}

export function CitationList({ citations, onOpenCitation }: Props) {
  if (citations.length === 0) return null;
  return (
    <ul className="citation-list" aria-label="Điều luật được trích dẫn">
      {citations.map((citation) => (
        <li key={`${citation.article_no}/${citation.clause_no ?? ""}`}>
          <button type="button" className="citation-chip" onClick={() => onOpenCitation(citation)}>
            {citationLabel(citation)}
          </button>
        </li>
      ))}
    </ul>
  );
}
