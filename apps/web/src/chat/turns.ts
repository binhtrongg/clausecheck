import type { ApiError } from "../api/errors";
import type { FileKind } from "../uploads/fileInfo";
import { runReducer, type RunAction } from "./reducer";
import { initialRunState, type RunState } from "./runState";
import type { StoredAnswer } from "./storedTurns";

/** A file sent with a question, as the message shows it. */
export interface TurnAttachment {
  key: string;
  /** Null when the API has no name for it (a file from before names were kept). */
  filename: string | null;
  kind: FileKind | null;
  size: number | null;
  /** Blob URL while this page holds the file; null for a message loaded from history. */
  previewUrl: string | null;
  /** The server says the file is gone (its 24 hours are over). Never set by a live turn. */
  expired: boolean;
}

export interface Turn {
  id: string;
  question: string;
  attachments: readonly TurnAttachment[];
  run: RunState;
  /** Set when the request was rejected over HTTP before any event (401, 409, 429, ...). */
  failure: ApiError | Error | null;
  /** Set for turns loaded from history; live turns use `run` instead. */
  stored: StoredAnswer | null;
}

export interface ChatState {
  turns: readonly Turn[];
  /** Id of the conversation the next question continues; null for a new one. */
  conversationId: string | null;
  /** True from submit until the turn ends. */
  busy: boolean;
  /** Last remaining-question count the server reported; survives switching conversations. */
  quotaRemaining: number | null;
}

export type ChatAction =
  | {
      type: "submit";
      turnId: string;
      question: string;
      attachments?: readonly TurnAttachment[];
    }
  | { type: "run"; action: RunAction }
  | { type: "request_failed"; error: ApiError | Error }
  | { type: "drop_last_turn" }
  | { type: "open_conversation"; conversationId: string | null; turns: readonly Turn[] }
  | { type: "new_conversation" };

export const initialChatState: ChatState = {
  turns: [],
  conversationId: null,
  busy: false,
  quotaRemaining: null,
};

/** Error codes after which the server stores nothing (DESIGN: quota and guard). */
const UNSAVED_CODES: ReadonlySet<string> = new Set(["quota_exceeded", "input_blocked"]);

/** The id used to rate the assistant message, once it exists. */
export function turnRunId(turn: Turn): string | null {
  return turn.stored?.runId ?? turn.run.runId;
}

/** Whether the server stored this turn; unsaved turns are local and absent after reload. */
export function isSaved(turn: Turn): boolean {
  if (turn.stored !== null) return true;
  if (turn.failure !== null) return false;
  const code = turn.run.error?.code;
  return code === undefined || !UNSAVED_CODES.has(code);
}

function mapLastTurn(state: ChatState, update: (turn: Turn) => Turn): ChatState {
  if (state.turns.length === 0) return state;
  const turns = state.turns.slice(0, -1).concat(update(state.turns[state.turns.length - 1]));
  return { ...state, turns };
}

function applyRun(state: ChatState, action: RunAction): ChatState {
  const next = mapLastTurn(state, (turn) => ({ ...turn, run: runReducer(turn.run, action) }));
  const run = next.turns[next.turns.length - 1]?.run;
  if (run === undefined) return next;
  const ended = run.status !== "running" && run.status !== "idle";
  return {
    ...next,
    conversationId: run.conversationId ?? next.conversationId,
    busy: !ended,
    quotaRemaining: run.quotaRemaining ?? next.quotaRemaining,
  };
}

export function chatReducer(state: ChatState, action: ChatAction): ChatState {
  switch (action.type) {
    case "submit": {
      const turn: Turn = {
        id: action.turnId,
        question: action.question,
        attachments: action.attachments ?? [],
        run: initialRunState,
        failure: null,
        stored: null,
      };
      return { ...state, turns: [...state.turns, turn], busy: true };
    }
    case "run":
      return applyRun(state, action.action);
    case "request_failed":
      return { ...mapLastTurn(state, (turn) => ({ ...turn, failure: action.error })), busy: false };
    case "drop_last_turn":
      return { ...state, turns: state.turns.slice(0, -1), busy: false };
    case "open_conversation":
      return { ...state, turns: action.turns, conversationId: action.conversationId, busy: false };
    case "new_conversation":
      return { ...initialChatState, quotaRemaining: state.quotaRemaining };
  }
}

/** Every preview URL the turns hold; the provider revokes the ones that leave this set. */
export function previewUrlsOf(turns: readonly Turn[]): ReadonlySet<string> {
  const urls = new Set<string>();
  for (const turn of turns) {
    for (const attachment of turn.attachments) {
      if (attachment.previewUrl !== null) urls.add(attachment.previewUrl);
    }
  }
  return urls;
}
