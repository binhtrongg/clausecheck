import type { Citation, Conversation, Message } from "../api/types";
import type { TurnAttachment } from "./turns";
import { initialRunState } from "./runState";
import type { Turn } from "./turns";

/** The saved assistant message of a turn loaded from history. */
export interface StoredAnswer {
  runId: string;
  content: string;
  citations: readonly Citation[];
  status: Message["status"];
  feedback: Message["feedback"];
}

function storedAnswer(message: Message): StoredAnswer {
  return {
    runId: message.run_id,
    content: message.content,
    citations: message.citations,
    status: message.status,
    feedback: message.feedback,
  };
}

/** The files of a user message as the API lists them; no file is fetched again. */
function storedAttachments(message: Message): TurnAttachment[] {
  return (message.attachments ?? []).map((file) => ({
    key: file.id,
    filename: file.name,
    kind: file.kind,
    size: file.size_bytes,
    previewUrl: null,
    expired: file.status === "expired",
  }));
}

/**
 * Pairs each user message with the assistant message that follows it. An assistant
 * message with no question before it still gets a turn (empty question), so no stored
 * content is dropped.
 */
export function conversationToTurns(conversation: Conversation): Turn[] {
  const turns: Turn[] = [];
  for (const message of conversation.messages) {
    const last = turns[turns.length - 1];
    if (message.role === "assistant" && last !== undefined && last.stored === null) {
      turns[turns.length - 1] = { ...last, stored: storedAnswer(message) };
      continue;
    }
    turns.push({
      id: message.id,
      question: message.role === "user" ? message.content : "",
      attachments: storedAttachments(message),
      run: initialRunState,
      failure: null,
      stored: message.role === "assistant" ? storedAnswer(message) : null,
    });
  }
  return turns;
}
