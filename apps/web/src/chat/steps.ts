import type { BlockNode, RunState } from "./runState";
import { citations } from "./selectors";

const STEP_TYPES: ReadonlySet<string> = new Set(["step", "tool_call", "subagent"]);

/** What a step is doing, for the face of the assistant. Unknown kinds fall in "other". */
export type StepGroup = "search" | "evaluate" | "other";

const SEARCH_KINDS: ReadonlySet<string> = new Set(["search_law", "get_article"]);

export function stepGroup(block: BlockNode): StepGroup {
  const { spec } = block;
  if (spec.type !== "step" && spec.type !== "tool_call") return "other";
  if (SEARCH_KINDS.has(spec.kind)) return "search";
  return spec.kind === "evaluate" ? "evaluate" : "other";
}

/** The steps, tool calls and subagents at the top level of a run, in order. */
export function stepIds(run: RunState): string[] {
  return run.rootIds.filter((id) => STEP_TYPES.has(run.blocks[id].spec.type));
}

/** The step the reader should see: the one still running, else the last one. */
export function currentStep(run: RunState): BlockNode | null {
  const ids = stepIds(run);
  const running = ids.filter((id) => run.blocks[id].stepStatus === "running");
  const id = running.at(-1) ?? ids.at(-1);
  return id === undefined ? null : run.blocks[id];
}

export function hasRunningStep(run: RunState): boolean {
  return stepIds(run).some((id) => run.blocks[id].stepStatus === "running");
}

/** Articles the answer cites: what the server counted as looked up and used. */
export function citedArticleCount(run: RunState): number {
  return new Set(citations(run).map((citation) => citation.article_no)).size;
}
