import { createContext, useContext } from "react";
import type { ChatState } from "./turns";

export interface ChatApi {
  state: ChatState;
  /** Starts a turn; document ids are the ready attachments to ask about. */
  send: (question: string, documentIds?: readonly string[]) => Promise<void>;
  cancel: () => void;
  /** Re-asks the last question after a retryable failure, replacing that turn. */
  retry: () => Promise<void>;
  /** Loads a stored conversation; rejects with ApiError if it cannot be read. */
  openConversation: (id: string) => Promise<void>;
  newConversation: () => void;
}

export const ChatContext = createContext<ChatApi | null>(null);

export function useChat(): ChatApi {
  const api = useContext(ChatContext);
  if (api === null) throw new Error("useChat must be used inside ChatProvider");
  return api;
}
