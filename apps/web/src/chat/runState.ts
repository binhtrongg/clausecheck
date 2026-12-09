import type { BlockStart, ErrorEvent, Usage } from "../api/types";

export type BlockSpec = BlockStart["block"];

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
  /** Latest status line, e.g. "tìm được 6 điều". */
  status: string | null;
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
  quotaRemaining: null,
  usage: null,
  error: null,
  violations: [],
};
