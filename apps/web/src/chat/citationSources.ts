import type { Citation } from "../api/types";
import { splitCitationMarkers, type MarkerRef } from "./citationMarkers";
import { citations, unverifiedArticles } from "./selectors";
import type { Turn } from "./turns";

/** What the client knows about the citations of one answer. */
export interface CitationSources {
  /** Citations the server verified. */
  citations: readonly Citation[];
  /** Articles the server marked as not read; never stored with a conversation. */
  unverified: ReadonlySet<number>;
  /** "stopped" is an answer that ended early, so its citation blocks may never have arrived. */
  phase: "streaming" | "complete" | "stopped";
}

export type RefState =
  | { kind: "verified"; citation: Citation }
  | { kind: "unverified" | "pending" | "unchecked" };

/**
 * `alone` says the marker names only this reference. That is the only form the server sends
 * blocks for, so only then does a missing block in a complete answer mean "not looked up".
 */
export function resolveRef(ref: MarkerRef, alone: boolean, sources: CitationSources): RefState {
  const known = sources.citations.find((item) => item.article_no === ref.articleNo);
  if (known !== undefined) {
    const { law_id, article_no } = known;
    return { kind: "verified", citation: { law_id, article_no, clause_no: ref.clauseNo } };
  }
  if (sources.unverified.has(ref.articleNo)) return { kind: "unverified" };
  if (sources.phase === "streaming") return { kind: "pending" };
  return { kind: sources.phase === "complete" && alone ? "unverified" : "unchecked" };
}

export function refLabel(ref: MarkerRef): string {
  const clause = ref.clauseNo === null ? "" : ` · khoản ${ref.clauseNo}`;
  const point = ref.point === null ? "" : ` · điểm ${ref.point}`;
  return `Điều ${ref.articleNo}${clause}${point}`;
}

export interface ArticleGroup {
  /** Opens the article, at the clause when only one is cited. */
  citation: Citation;
  label: string;
}

/** "1–6" for a run of three or more numbers, "1, 3" otherwise. */
function clauseRanges(clauses: readonly string[]): string {
  const sorted = [...clauses].sort((a, b) => a.localeCompare(b, "vi", { numeric: true }));
  const runs: string[][] = [];
  for (const clause of sorted) {
    const run = runs[runs.length - 1];
    if (run !== undefined && Number(clause) === Number(run[run.length - 1]) + 1) run.push(clause);
    else runs.push([clause]);
  }
  return runs
    .map((run) => (run.length > 2 ? `${run[0]}–${run[run.length - 1]}` : run.join(", ")))
    .join(", ");
}

function articleGroup(citations: readonly Citation[]): ArticleGroup {
  const { law_id, article_no } = citations[0];
  const clauses = citations.flatMap((item) => (item.clause_no ? [item.clause_no] : []));
  const only = citations.length === 1 ? (clauses[0] ?? null) : null;
  const suffix = clauses.length === 0 ? "" : ` (khoản ${clauseRanges(clauses)})`;
  return {
    citation: { law_id, article_no, clause_no: only },
    label: `Điều ${article_no}${suffix}`,
  };
}

/** The sources of a turn, from the stored message or from the live run. */
export function sourcesOf({ run, stored }: Pick<Turn, "run" | "stored">): CitationSources {
  if (stored !== null) {
    const phase = stored.status === "complete" ? "complete" : "stopped";
    return { citations: stored.citations, unverified: new Set(), phase };
  }
  const ended = run.status === "complete" ? "complete" : "stopped";
  const phase = run.status === "running" ? "streaming" : ended;
  return { citations: citations(run), unverified: unverifiedArticles(run), phase };
}

/** Verified articles that no inline marker shows, one group per article, so none is lost. */
export function articlesWithoutMarker(
  text: string,
  citations: readonly Citation[],
): ArticleGroup[] {
  const marked = new Set(
    splitCitationMarkers(text).flatMap((segment) =>
      segment.kind === "marker" ? segment.refs.map((ref) => ref.articleNo) : [],
    ),
  );
  const byArticle = new Map<number, Citation[]>();
  for (const citation of citations) {
    if (marked.has(citation.article_no)) continue;
    byArticle.set(citation.article_no, [...(byArticle.get(citation.article_no) ?? []), citation]);
  }
  return [...byArticle.values()].map(articleGroup);
}
