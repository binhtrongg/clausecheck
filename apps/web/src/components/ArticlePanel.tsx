import { useEffect, useRef } from "react";
import { XIcon } from "lucide-react";
import type { Article, Citation } from "../api/types";
import { useArticle } from "../law/useArticle";
import { citationLabel } from "./Citation";
import { Button } from "@/components/ui/button";

interface Props {
  citation: Citation;
  onClose: () => void;
}

function ArticleBody({ article, clauseNo }: { article: Article; clauseNo: string | null }) {
  return (
    <>
      <h3 className="text-base font-semibold leading-snug">{article.title}</h3>
      <p className="text-[13px] text-muted-foreground">
        {article.chapter}
        {article.section ? ` · ${article.section}` : ""}
      </p>
      <ol className="mt-3 flex flex-col gap-3 text-[15px] leading-[1.7]">
        {article.clauses.map((clause) => (
          <li
            key={clause.clause_no}
            data-highlight={clause.clause_no === clauseNo}
            className="rounded-lg px-3 py-2 text-muted-foreground data-[highlight=true]:bg-primary/10 data-[highlight=true]:text-foreground"
          >
            {clause.text}
            {clause.points.length > 0 && (
              <ul className="mt-1">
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
      aria-label={`Nguyên văn ${citationLabel(citation)}`}
      // A bottom sheet on phones, a side column from md up.
      className="fixed inset-x-0 top-[20dvh] bottom-0 z-30 flex flex-col overflow-y-auto rounded-t-xl border-t bg-background shadow-lg outline-none md:static md:z-auto md:w-100 md:shrink-0 md:rounded-none md:border-t-0 md:border-l md:shadow-none"
    >
      <div className="flex items-start justify-between px-5 pt-5 pb-3">
        <h2 className="text-lg font-semibold leading-snug">{citationLabel(citation)}</h2>
        <Button
          type="button"
          variant="ghost"
          size="icon"
          className="-mt-1 -mr-2 text-muted-foreground"
          onClick={onClose}
          aria-label="Đóng panel điều luật"
        >
          <XIcon />
        </Button>
      </div>
      <div className="flex flex-col gap-1 px-5 pb-5">
        {state.status === "loading" && <p role="status">Đang tải điều luật…</p>}
        {state.status === "error" && (
          <p role="alert">Không tải được nguyên văn điều luật. Vui lòng thử lại sau.</p>
        )}
        {state.status === "ready" && (
          <ArticleBody article={state.article} clauseNo={citation.clause_no} />
        )}
      </div>
    </aside>
  );
}
