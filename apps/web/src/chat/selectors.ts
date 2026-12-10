import type { Citation } from "../api/types";
import type { BlockNode, RunState } from "./runState";

function orderedBlocks(state: RunState): BlockNode[] {
  const result: BlockNode[] = [];
  const visit = (id: string): void => {
    const block = state.blocks[id];
    result.push(block);
    block.childIds.forEach(visit);
  };
  state.rootIds.forEach(visit);
  return result;
}

/** The streamed answer: all text blocks in order. */
export function answerText(state: RunState): string {
  return orderedBlocks(state)
    .filter((block) => block.spec.type === "text")
    .map((block) => block.text)
    .join("");
}

/**
 * Citation blocks in order, without repeats of the same article and clause. A citation the
 * server could not verify is left out; `unverifiedArticles` lists those.
 */
export function citations(state: RunState): Citation[] {
  const seen = new Set<string>();
  const result: Citation[] = [];
  for (const block of orderedBlocks(state)) {
    if (block.spec.type !== "citation" || block.spec.unverified === true) continue;
    const { law_id, article_no, clause_no = null } = block.spec;
    const key = `${law_id}/${article_no}/${clause_no ?? ""}`;
    if (seen.has(key)) continue;
    seen.add(key);
    result.push({ law_id, article_no, clause_no });
  }
  return result;
}

/** Articles the answer cites that the server says it never looked up. */
export function unverifiedArticles(state: RunState): Set<number> {
  const numbers = orderedBlocks(state).flatMap((block) =>
    block.spec.type === "citation" && block.spec.unverified === true ? [block.spec.article_no] : [],
  );
  return new Set(numbers);
}

/** Mirrors Message.status so a live run and a stored message are shown alike. */
export type RunOutcome = "complete" | "partial" | "cancelled" | "error" | "interrupted";

export function outcome(state: RunState): RunOutcome | null {
  const hasText = answerText(state).length > 0;
  switch (state.status) {
    case "complete":
      return "complete";
    case "error":
      return hasText ? "partial" : "error";
    case "cancelled":
      return "cancelled";
    case "interrupted":
      return "interrupted";
    default:
      return null;
  }
}
