import { useQuery } from "@tanstack/react-query";
import { articleQuery } from "../api/queries";
import type { Article, Citation } from "../api/types";

export type ArticleState =
  | { status: "loading" }
  | { status: "ready"; article: Article }
  | { status: "error" };

/** Loads the full text of a cited article; a repeated citation is served from the cache. */
export function useArticle(citation: Citation): ArticleState {
  const query = useQuery(articleQuery(citation.law_id, citation.article_no));
  if (query.isError) return { status: "error" };
  if (query.data === undefined) return { status: "loading" };
  return { status: "ready", article: query.data };
}
