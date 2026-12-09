import { useCallback, useMemo, useReducer, useRef, type ReactNode } from "react";
import { runChat } from "./runChat";
import { ChatContext, type ChatApi } from "./chatContext";
import { chatReducer, initialChatState } from "./turns";

export function ChatProvider({ children }: { children: ReactNode }) {
  const [state, dispatch] = useReducer(chatReducer, initialChatState);
  const controllerRef = useRef<AbortController | null>(null);
  const turnCounterRef = useRef(0);
  const { conversationId } = state;

  const send = useCallback(async (question: string) => {
    const controller = new AbortController();
    controllerRef.current = controller;
    turnCounterRef.current += 1;
    dispatch({ type: "submit", turnId: `turn-${turnCounterRef.current}`, question });
    try {
      await runChat(
        { question, conversation_id: conversationId },
        { signal: controller.signal, dispatch: (action) => dispatch({ type: "run", action }) },
      );
    } catch (error) {
      const failure = error instanceof Error ? error : new Error(String(error));
      dispatch({ type: "request_failed", error: failure });
    }
  }, [conversationId]);

  const cancel = useCallback(() => controllerRef.current?.abort(), []);

  const api = useMemo<ChatApi>(() => ({ state, send, cancel }), [state, send, cancel]);
  return <ChatContext.Provider value={api}>{children}</ChatContext.Provider>;
}
