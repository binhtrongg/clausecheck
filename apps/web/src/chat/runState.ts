import type { BlockStart, ErrorEvent, StepBlock, Usage } from "../api/types";

export type BlockSpec = BlockStart["block"];
/** Where a step stands; only the server's wording says what it means to the reader. */
export type StepStatus = NonNullable<StepBlock["status"]>;

export interface BlockNode {
  id: string;
  parentId: string | null;
  spec: BlockSpec;
  /** True between block_start and block_stop. */
  open: boolean;
  /** Children in start order; nested blocks (e.g. tool calls inside a subagent). */
  childIds: string[];
  /** Concatenated text_delta (text blocks). */
  text: string;
  /** The label as the server last worded it; a step's closing label replaces its first. */
  label: string;
  /** Running until the server says done or error; a stop alone means done. */
  stepStatus: StepStatus;
  /** Latest detail line, e.g. "Điều 36 và Điều 35". */
  detail: string | null;
  /** Concatenated args_delta (tool calls). */
  args: string;
}

export type RunStatus = "idle" | "running" | "complete" | "error" | "cancelled" | "interrupted";

export interface RunState {
  runId: string | null;
  /** Null for a new conversation that the server did not store (quota, guard). */
  conversationId: string | null;
  status: RunStatus;
  /** Highest seq applied; anything at or below is a duplicate. */
  lastSeq: number;
  blocks: Readonly<Record<string, BlockNode>>;
  /** Top-level blocks in start order. */
  rootIds: readonly string[];
  /** Articles the search steps found, across all searches of the turn, without repeats. */
  foundArticleNos: ReadonlySet<number>;
  quotaRemaining: number | null;
  usage: Usage | null;
  error: ErrorEvent | null;
  /** Breaches of the stream contract that were tolerated; for tests and diagnostics. */
  violations: readonly string[];
}

export const initialRunState: RunState = {
  runId: null,
  conversationId: null,
  status: "idle",
  lastSeq: 0,
  blocks: {},
  rootIds: [],
  foundArticleNos: new Set(),
  quotaRemaining: null,
  usage: null,
  error: null,
  violations: [],
};
