import { streamChat } from "../api/chatStream";
import type { ChatRequest } from "../api/types";
import type { RunAction } from "./reducer";

export interface RunChatOptions {
  signal: AbortSignal;
  dispatch: (action: RunAction) => void;
  onIgnored?: (reason: string) => void;
}

function isAbort(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

/**
 * Drives one turn: stream events into the reducer and close the run if the connection
 * ends or is cancelled. HTTP rejections (401, 409, 429, ...) are thrown as ApiError
 * before any event, so the caller can show them without a run existing.
 */
export async function runChat(request: ChatRequest, options: RunChatOptions): Promise<void> {
  const { signal, dispatch, onIgnored } = options;
  try {
    for await (const event of streamChat(request, { signal, onIgnored })) dispatch(event);
    dispatch({ type: "stream_ended" });
  } catch (error) {
    if (!isAbort(error)) throw error;
    dispatch({ type: "aborted" });
  }
}
