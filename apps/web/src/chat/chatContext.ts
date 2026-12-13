import { createContext, useContext } from "react";
import type { ChatState, TurnAttachment } from "./turns";

export interface ChatApi {
  state: ChatState;
  /** Starts a turn; document ids are the ready attachments to ask about, and `attachments`
   * are the same files as the message shows them (the turn then owns their preview URLs). */
  send: (
    question: string,
    documentIds?: readonly string[],
    attachments?: readonly TurnAttachment[],
  ) => Promise<void>;
  cancel: () => void;
  /** Re-asks the last question after a retryable failure, replacing that turn. */
  retry: () => Promise<void>;
  /** Why the conversation named by the URL could not be opened; null when it could. */
  openProblem: string | null;
  /** Leaves the current conversation for an empty one. */
  newConversation: () => void;
  /** Tells which conversation's name is being typed (null for none): a title that the model
   * sends for it meanwhile is ignored. */
  setTitleEditing: (conversationId: string | null) => void;
}

export const ChatContext = createContext<ChatApi | null>(null);

export function useChat(): ChatApi {
  const api = useContext(ChatContext);
  if (api === null) throw new Error("useChat must be used inside ChatProvider");
  return api;
}
