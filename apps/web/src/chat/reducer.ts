import type { BlockDelta, BlockStart, BlockStop, Event } from "../api/types";
import { stepGroup } from "./steps";
import type { BlockNode, BlockSpec, RunState, StepStatus } from "./runState";
import { initialRunState } from "./runState";

/** Local actions are not on the wire; they close a run the server did not finish. */
export type RunAction = Event | { type: "stream_ended" } | { type: "aborted" } | { type: "reset" };

const MAX_VIOLATIONS = 50;

function withViolation(state: RunState, message: string): RunState {
  if (state.violations.length >= MAX_VIOLATIONS) return state;
  return { ...state, violations: [...state.violations, message] };
}

function updateBlock(state: RunState, id: string, patch: Partial<BlockNode>): RunState {
  const block = state.blocks[id];
  return { ...state, blocks: { ...state.blocks, [id]: { ...block, ...patch } } };
}

function labelOf(spec: BlockSpec): string {
  return "label" in spec ? spec.label : "";
}

function initialStepStatus(spec: BlockSpec): StepStatus {
  return spec.type === "step" ? (spec.status ?? "running") : "running";
}

function startBlock(state: RunState, event: BlockStart): RunState {
  if (event.id in state.blocks) return withViolation(state, `duplicate_block:${event.id}`);
  let next = state;
  let parentId = event.parent_id ?? null;
  if (parentId !== null && !(parentId in state.blocks)) {
    next = withViolation(next, `unknown_parent:${parentId}`);
    parentId = null;
  }
  const node: BlockNode = {
    id: event.id,
    parentId,
    spec: event.block,
    open: true,
    childIds: [],
    text: "",
    label: labelOf(event.block),
    stepStatus: initialStepStatus(event.block),
    detail: null,
    args: "",
  };
  const blocks = { ...next.blocks, [node.id]: node };
  if (parentId === null) return { ...next, blocks, rootIds: [...next.rootIds, node.id] };
  const parent = blocks[parentId];
  blocks[parentId] = { ...parent, childIds: [...parent.childIds, node.id] };
  return { ...next, blocks };
}

function applyDelta(state: RunState, event: BlockDelta): RunState {
  const block = state.blocks[event.id];
  if (block === undefined) return withViolation(state, `delta_unknown_block:${event.id}`);
  if (!block.open) return withViolation(state, `delta_closed_block:${event.id}`);
  const { delta } = event;
  switch (delta.type) {
    case "text_delta":
      if (block.spec.type !== "text") return withViolation(state, `text_in_${block.spec.type}`);
      return updateBlock(state, block.id, { text: block.text + delta.text });
    case "status": {
      // label, step_status and article_ids are absent from older servers: then only the
      // detail changes.
      const found = delta.step_status === "error" || stepGroup(block) !== "search" ? null : delta.article_ids;
      const next = updateBlock(state, block.id, {
        detail: delta.text,
        label: delta.label ?? block.label,
        stepStatus: delta.step_status ?? block.stepStatus,
      });
      return found ? { ...next, foundArticleNos: new Set([...state.foundArticleNos, ...found]) } : next;
    }
    case "args_delta":
      return updateBlock(state, block.id, { args: block.args + delta.text });
  }
}

function stopBlock(state: RunState, event: BlockStop): RunState {
  const block = state.blocks[event.id];
  if (block === undefined) return withViolation(state, `stop_unknown_block:${event.id}`);
  if (!block.open) return withViolation(state, `stop_closed_block:${event.id}`);
  const stepStatus = block.stepStatus === "running" ? "done" : block.stepStatus;
  return updateBlock(state, block.id, { open: false, stepStatus });
}

/** Closes blocks still open when the run ends; the caller decides whether that is a breach. */
function closeOpenBlocks(state: RunState, status: RunState["status"]): RunState {
  // A step cut off by a failed or stopped run did not finish, so it is not shown as done.
  const cutOff: StepStatus = status === "complete" ? "done" : "error";
  const blocks: Record<string, BlockNode> = {};
  for (const [id, block] of Object.entries(state.blocks)) {
    blocks[id] = block.open
      ? { ...block, open: false, stepStatus: block.stepStatus === "running" ? cutOff : block.stepStatus }
      : block;
  }
  return { ...state, blocks };
}

function hasOpenBlocks(state: RunState): boolean {
  return Object.values(state.blocks).some((block) => block.open);
}

function finish(state: RunState, status: RunState["status"]): RunState {
  return { ...closeOpenBlocks(state, status), status };
}

function applyEvent(state: RunState, event: Event): RunState {
  switch (event.type) {
    case "run_start":
      return {
        ...state,
        runId: event.run_id,
        conversationId: event.conversation_id ?? null,
        status: "running",
      };
    case "block_start":
      return startBlock(state, event);
    case "block_delta":
      return applyDelta(state, event);
    case "block_stop":
      return stopBlock(state, event);
    case "quota_update":
      return { ...state, quotaRemaining: event.remaining };
    case "title":
      // The name belongs to the conversation list, which the provider refetches.
      return state;
    case "run_delta":
      return { ...state, usage: event.usage };
    case "run_stop": {
      const flagged = hasOpenBlocks(state)
        ? withViolation(state, "run_stop_with_open_blocks")
        : state;
      return finish(flagged, "complete");
    }
    case "error":
      // The server may fail mid-block, so open blocks are closed without a breach.
      return finish({ ...state, error: event }, "error");
  }
}

function isTerminal(state: RunState): boolean {
  return state.status === "complete" || state.status === "error" || state.status === "cancelled";
}

export function runReducer(state: RunState, action: RunAction): RunState {
  switch (action.type) {
    case "reset":
      return initialRunState;
    case "aborted":
      return isTerminal(state) ? state : finish(state, "cancelled");
    case "stream_ended":
      // The connection closed with no run_stop or error: the stored message is the truth.
      return isTerminal(state) ? state : finish(state, "interrupted");
  }
  if (state.runId !== null && action.run_id !== state.runId) {
    return withViolation(state, `foreign_run:${action.run_id}`);
  }
  if (action.seq <= state.lastSeq) return state; // duplicate delivery
  if (isTerminal(state)) return withViolation(state, `event_after_end:${action.type}`);
  const hasGap = action.seq > state.lastSeq + 1;
  const gap = hasGap ? withViolation(state, `seq_gap:${action.seq}`) : state;
  return applyEvent({ ...gap, lastSeq: action.seq }, action);
}
