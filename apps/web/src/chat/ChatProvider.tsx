import { useCallback, useEffect, useMemo, useReducer, useRef, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useNavigate, useParams } from "@tanstack/react-router";
import { isConsentRequired } from "../api/errors";
import { CONVERSATIONS_KEY, conversationQuery, meQuery } from "../api/queries";
import type { ChatRequest } from "../api/types";
import { setListTitle } from "../conversations/titles";
import { ChatContext, type ChatApi } from "./chatContext";
import { describeHttpFailure } from "./failureMessages";
import type { RunAction } from "./reducer";
import { runChat } from "./runChat";
import { conversationToTurns } from "./storedTurns";
import { chatReducer, initialChatState, previewUrlsOf, type TurnAttachment } from "./turns";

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
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const { conversationId: routeId = null } = useParams({ strict: false });
  const [openProblem, setOpenProblem] = useState<string | null>(null);
  const controllerRef = useRef<AbortController | null>(null);
  const turnCounterRef = useRef(0);
  const lastDocumentIdsRef = useRef<readonly string[]>([]);
  const editingTitleIdRef = useRef<string | null>(null);
  const { conversationId } = state;

  // A preview URL lives as long as a turn shows it: the ones that left the turns (a new or
  // another conversation) are revoked, and all of them when the provider goes away.
  const heldUrlsRef = useRef<ReadonlySet<string>>(new Set());
  useEffect(() => {
    const current = previewUrlsOf(state.turns);
    for (const url of heldUrlsRef.current) {
      if (!current.has(url)) URL.revokeObjectURL(url);
    }
    heldUrlsRef.current = current;
  }, [state.turns]);
  useEffect(
    () => () => {
      for (const url of heldUrlsRef.current) URL.revokeObjectURL(url);
    },
    [],
  );

  // The URL is the source of truth for which conversation is open. The latest id is read from
  // a ref so this only reacts to URL changes: a new conversation gets its id from the server
  // before its URL does, and that moment must not look like a navigation away.
  const openIdRef = useRef(conversationId);
  useEffect(() => {
    openIdRef.current = conversationId;
  });
  useEffect(() => {
    if (routeId === openIdRef.current) return;
    controllerRef.current?.abort();
    if (routeId === null) {
      dispatch({ type: "new_conversation" });
      return;
    }
    let current = true;
    queryClient.fetchQuery(conversationQuery(routeId)).then(
      (conversation) => {
        if (!current) return;
        setOpenProblem(null);
        dispatch({
          type: "open_conversation",
          conversationId: conversation.id,
          turns: conversationToTurns(conversation),
        });
      },
      (error: unknown) => {
        if (!current) return;
        setOpenProblem(
          error instanceof Error ? describeHttpFailure(error) : "Đã có lỗi xảy ra.",
        );
        void navigate({ to: "/", replace: true });
      },
    );
    return () => {
      current = false;
    };
  }, [routeId, queryClient, navigate]);

  const cancel = useCallback(() => controllerRef.current?.abort(), []);

  const onRunAction = useCallback(
    (action: RunAction) => {
      dispatch({ type: "run", action });
      // A new conversation gets its link as soon as the server names it.
      if (action.type === "run_start" && action.conversation_id) {
        // The server stored a temporary name before this event: show it in the list now.
        if (openIdRef.current === null) {
          void queryClient.invalidateQueries({ queryKey: CONVERSATIONS_KEY });
        }
        void navigate({
          to: "/c/$conversationId",
          params: { conversationId: action.conversation_id },
          replace: true,
        });
      }
      if (action.type === "title") {
        const change = { id: action.conversation_id, title: action.title };
        setListTitle(queryClient, change, editingTitleIdRef.current);
      }
    },
    [navigate, queryClient],
  );

  const send = useCallback(
    async (
      question: string,
      documentIds: readonly string[] = [],
      attachments: readonly TurnAttachment[] = [],
    ) => {
      const controller = new AbortController();
      controllerRef.current = controller;
      lastDocumentIdsRef.current = documentIds;
      turnCounterRef.current += 1;
      dispatch({
        type: "submit",
        turnId: `turn-${turnCounterRef.current}`,
        question,
        attachments,
      });
      try {
        await runChat(
          {
            question,
            conversation_id: conversationId,
            document_ids: toDocumentIds(documentIds),
          },
          { signal: controller.signal, dispatch: onRunAction },
        );
      } catch (error) {
        const failure = error instanceof Error ? error : new Error(String(error));
        dispatch({ type: "request_failed", error: failure });
        // The notice may have changed while the page was open: reading it again asks again.
        if (isConsentRequired(failure)) {
          void queryClient.invalidateQueries({ queryKey: meQuery.queryKey });
        }
      } finally {
        // The finished turn may have created or updated a conversation.
        void queryClient.invalidateQueries({ queryKey: CONVERSATIONS_KEY });
      }
    },
    [conversationId, onRunAction, queryClient],
  );

  const lastTurn = state.turns[state.turns.length - 1];
  const retry = useCallback(async () => {
    if (lastTurn === undefined) return;
    // Both dispatches land in one render, so the files move to the new turn and their
    // preview URLs are never seen as gone.
    dispatch({ type: "drop_last_turn" });
    await send(lastTurn.question, lastDocumentIdsRef.current, lastTurn.attachments);
  }, [lastTurn, send]);

  const newConversation = useCallback(() => {
    controllerRef.current?.abort();
    dispatch({ type: "new_conversation" });
    setOpenProblem(null);
    void navigate({ to: "/" });
  }, [navigate]);

  const setTitleEditing = useCallback((id: string | null) => {
    editingTitleIdRef.current = id;
  }, []);

  const api = useMemo<ChatApi>(
    () => ({ state, send, cancel, retry, openProblem, newConversation, setTitleEditing }),
    [state, send, cancel, retry, openProblem, newConversation, setTitleEditing],
  );
  return <ChatContext.Provider value={api}>{children}</ChatContext.Provider>;
}
