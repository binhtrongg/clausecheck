import { useEffect, useState } from "react";
import { getArticle } from "../api/client";
import type { Article, Citation } from "../api/types";

export type ArticleState =
  | { status: "loading" }
  | { status: "ready"; article: Article }
  | { status: "error" };

/** Loads the full text of a cited article; cancels the request when the citation changes. */
export function useArticle(citation: Citation): ArticleState {
  const [result, setResult] = useState<{ key: string; state: ArticleState } | null>(null);
  const key = `${citation.law_id}/${citation.article_no}`;

  useEffect(() => {
    const controller = new AbortController();
    getArticle(citation.law_id, citation.article_no, controller.signal)
      .then((article) => setResult({ key, state: { status: "ready", article } }))
      .catch(() => {
        // Aborted requests are a change of citation, not a failure.
        if (!controller.signal.aborted) setResult({ key, state: { status: "error" } });
      });
    return () => controller.abort();
  }, [citation.law_id, citation.article_no, key]);

  return result?.key === key ? result.state : { status: "loading" };
}
