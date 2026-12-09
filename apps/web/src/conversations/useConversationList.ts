import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { deleteConversation, renameConversation } from "../api/client";
import { CONVERSATIONS_KEY, conversationListQuery } from "../api/queries";
import type { ConversationSummary } from "../api/types";
import { setListTitle } from "./titles";

export interface ConversationList {
  items: readonly ConversationSummary[];
  hasMore: boolean;
  loading: boolean;
  loadFailed: boolean;
  loadMore: () => void;
  remove: (id: string) => Promise<void>;
  /** Shows the new name at once; puts the old one back and throws if the server refuses. */
  rename: (id: string, title: string) => Promise<void>;
}

/** Cursor-paginated list; "load more" appends the next page. */
export function useConversationList(): ConversationList {
  const queryClient = useQueryClient();
  const query = useInfiniteQuery(conversationListQuery);
  const { fetchNextPage } = query;
  const items = query.data?.pages.flatMap((page) => page.items) ?? [];

  const remove = async (id: string) => {
    await deleteConversation(id);
    await queryClient.invalidateQueries({ queryKey: CONVERSATIONS_KEY });
  };

  const rename = async (id: string, title: string) => {
    const before = items.find((item) => item.id === id)?.title;
    // The user's own edit is applied whatever is being edited, hence no editing id.
    setListTitle(queryClient, { id, title }, null);
    try {
      const saved = await renameConversation(id, title);
      setListTitle(queryClient, { id, title: saved.title }, null);
    } catch (error) {
      if (before !== undefined) setListTitle(queryClient, { id, title: before }, null);
      throw error;
    }
  };

  return {
    items,
    hasMore: query.hasNextPage,
    loading: query.isFetching,
    loadFailed: query.isError,
    loadMore: () => void fetchNextPage(),
    remove,
    rename,
  };
}
