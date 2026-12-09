import { useCallback, useRef, useState } from "react";
import { deleteConversation, listConversations } from "../api/client";
import type { ConversationSummary } from "../api/types";

export interface ConversationList {
  items: readonly ConversationSummary[];
  hasMore: boolean;
  loading: boolean;
  loadFailed: boolean;
  /** Reloads the first page (after a turn is saved or a conversation is deleted). */
  reload: () => void;
  loadMore: () => void;
  remove: (id: string) => Promise<void>;
}

/** Cursor-paginated list; "load more" appends, "reload" replaces with the first page. */
export function useConversationList(): ConversationList {
  const [items, setItems] = useState<readonly ConversationSummary[]>([]);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [loadFailed, setLoadFailed] = useState(false);
  const requestRef = useRef(0);

  const fetchPage = useCallback((cursor: string | null) => {
    const requestId = ++requestRef.current;
    setLoading(true);
    listConversations(cursor)
      .then((page) => {
        if (requestId !== requestRef.current) return; // a newer request superseded this one
        setItems((current) => (cursor === null ? page.items : [...current, ...page.items]));
        setNextCursor(page.next_cursor);
        setLoadFailed(false);
      })
      .catch(() => {
        if (requestId === requestRef.current) setLoadFailed(true);
      })
      .finally(() => {
        if (requestId === requestRef.current) setLoading(false);
      });
  }, []);

  const reload = useCallback(() => fetchPage(null), [fetchPage]);
  const loadMore = useCallback(() => {
    if (nextCursor !== null) fetchPage(nextCursor);
  }, [fetchPage, nextCursor]);

  const remove = useCallback(async (id: string) => {
    await deleteConversation(id);
    setItems((current) => current.filter((item) => item.id !== id));
  }, []);

  return { items, hasMore: nextCursor !== null, loading, loadFailed, reload, loadMore, remove };
}
