import type { ArticleGroup } from "../chat/citationSources";
import { CitationChip, type OpenCitation } from "./Citation";

interface Props {
  articles: readonly ArticleGroup[];
  onOpenCitation: OpenCitation;
}

/** Cited articles that the answer text does not mention inline, one chip per article. */
export function CitationList({ articles, onOpenCitation }: Props) {
  if (articles.length === 0) return null;
  return (
    <ul className="-mx-1 flex flex-wrap" aria-label="Điều luật được trích dẫn">
      {articles.map(({ citation, label }) => (
        <li key={citation.article_no}>
          <CitationChip citation={citation} label={label} onOpen={onOpenCitation} />
        </li>
      ))}
    </ul>
  );
}
