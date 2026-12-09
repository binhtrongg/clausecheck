import { useEffect, useRef } from "react";
import type { Article, Citation } from "../api/types";
import { useArticle } from "../law/useArticle";
import { citationLabel } from "./CitationList";

interface Props {
  citation: Citation;
  onClose: () => void;
}

function ArticleBody({ article, clauseNo }: { article: Article; clauseNo: string | null }) {
  return (
    <>
      <h3>{article.title}</h3>
      <p className="article-meta">
        {article.chapter}
        {article.section ? ` · ${article.section}` : ""}
      </p>
      <ol className="article-clauses">
        {article.clauses.map((clause) => (
          <li key={clause.clause_no} data-highlight={clause.clause_no === clauseNo}>
            {clause.text}
            {clause.points.length > 0 && (
              <ul>
                {clause.points.map((point) => (
                  <li key={point.letter}>
                    {point.letter}) {point.text}
                  </li>
                ))}
              </ul>
            )}
          </li>
        ))}
      </ol>
    </>
  );
}

/** Shows the original wording of a cited article, read from the laws endpoint. */
export function ArticlePanel({ citation, onClose }: Props) {
  const state = useArticle(citation);
  const panelRef = useRef<HTMLElement>(null);

  // Move focus into the panel so keyboard and screen-reader users land on the new content.
  useEffect(() => {
    panelRef.current?.focus();
  }, [citation.law_id, citation.article_no]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <aside
      ref={panelRef}
      tabIndex={-1}
      className="article-panel"
      aria-label={`Nguyên văn ${citationLabel(citation)}`}
    >
      <div className="article-panel-head">
        <h2>{citationLabel(citation)}</h2>
        <button type="button" onClick={onClose} aria-label="Đóng panel điều luật">
          ✕
        </button>
      </div>
      {state.status === "loading" && <p role="status">Đang tải điều luật…</p>}
      {state.status === "error" && (
        <p role="alert">Không tải được nguyên văn điều luật. Vui lòng thử lại sau.</p>
      )}
      {state.status === "ready" && (
        <ArticleBody article={state.article} clauseNo={citation.clause_no} />
      )}
    </aside>
  );
}
