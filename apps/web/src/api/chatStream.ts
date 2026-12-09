import type { ChatRequest, Event } from "./types";
import { openChatStream } from "./client";
import { decodeEvent } from "../sse/events";
import { readSse } from "../sse/parser";

export interface ChatStreamOptions {
  signal: AbortSignal;
  /** Called for payloads that were skipped, so nothing is dropped silently. */
  onIgnored?: (reason: string) => void;
}

/**
 * Streams the events of one chat turn. Throws ApiError if the request is rejected
 * before the stream starts (401, 409, 429, ...); throws AbortError when cancelled.
 */
export async function* streamChat(
  request: ChatRequest,
  { signal, onIgnored }: ChatStreamOptions,
): AsyncGenerator<Event> {
  const body = await openChatStream(request, signal);
  for await (const message of readSse(body)) {
    const decoded = decodeEvent(message.data);
    if (decoded.kind === "event") yield decoded.event;
    else onIgnored?.(decoded.reason);
  }
}
