import { useCallback, useMemo, useReducer, useRef, type ReactNode } from "react";
import { getConversation } from "../api/client";
import type { ChatRequest } from "../api/types";
import { ChatContext, type ChatApi } from "./chatContext";
import { runChat } from "./runChat";
import { conversationToTurns } from "./storedTurns";
import { chatReducer, initialChatState } from "./turns";

type DocumentIds = NonNullable<ChatRequest["document_ids"]>;
const MAX_DOCUMENTS = 5;

/** The contract caps the list at five; the tuple type is built here once. */
function toDocumentIds(ids: readonly string[]): DocumentIds {
  const [a, b, c, d, e] = ids.slice(0, MAX_DOCUMENTS);
  if (e !== undefined) return [a, b, c, d, e];
  if (d !== undefined) return [a, b, c, d];
  if (c !== undefined) return [a, b, c];
  if (b !== undefined) return [a, b];
  return a === undefined ? [] : [a];
}

export function ChatProvider({ children }: { children: ReactNode }) {
  const [state, dispatch] = useReducer(chatReducer, initialChatState);
  const controllerRef = useRef<AbortController | null>(null);
  const turnCounterRef = useRef(0);
  const lastDocumentIdsRef = useRef<readonly string[]>([]);
  const { conversationId } = state;

  const cancel = useCallback(() => controllerRef.current?.abort(), []);

  const send = useCallback(
    async (question: string, documentIds: readonly string[] = []) => {
      const controller = new AbortController();
      controllerRef.current = controller;
      lastDocumentIdsRef.current = documentIds;
      turnCounterRef.current += 1;
      dispatch({ type: "submit", turnId: `turn-${turnCounterRef.current}`, question });
      try {
        await runChat(
          {
            question,
            conversation_id: conversationId,
            document_ids: toDocumentIds(documentIds),
          },
          { signal: controller.signal, dispatch: (action) => dispatch({ type: "run", action }) },
        );
      } catch (error) {
        const failure = error instanceof Error ? error : new Error(String(error));
        dispatch({ type: "request_failed", error: failure });
      }
    },
    [conversationId],
  );

  const lastQuestion = state.turns[state.turns.length - 1]?.question;
  const retry = useCallback(async () => {
    if (lastQuestion === undefined) return;
    dispatch({ type: "drop_last_turn" });
    await send(lastQuestion, lastDocumentIdsRef.current);
  }, [lastQuestion, send]);

  const openConversation = useCallback(async (id: string) => {
    controllerRef.current?.abort();
    const conversation = await getConversation(id);
    dispatch({
      type: "open_conversation",
      conversationId: conversation.id,
      turns: conversationToTurns(conversation),
    });
  }, []);

  const newConversation = useCallback(() => {
    controllerRef.current?.abort();
    dispatch({ type: "new_conversation" });
  }, []);

  const api = useMemo<ChatApi>(
    () => ({ state, send, cancel, retry, openConversation, newConversation }),
    [state, send, cancel, retry, openConversation, newConversation],
  );
  return <ChatContext.Provider value={api}>{children}</ChatContext.Provider>;
}
