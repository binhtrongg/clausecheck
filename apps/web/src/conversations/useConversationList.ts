import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { deleteConversation } from "../api/client";
import { CONVERSATIONS_KEY, conversationListQuery } from "../api/queries";
import type { ConversationSummary } from "../api/types";

export interface ConversationList {
  items: readonly ConversationSummary[];
  hasMore: boolean;
  loading: boolean;
  loadFailed: boolean;
  loadMore: () => void;
  remove: (id: string) => Promise<void>;
}

/** Cursor-paginated list; "load more" appends the next page. */
export function useConversationList(): ConversationList {
  const queryClient = useQueryClient();
  const query = useInfiniteQuery(conversationListQuery);
  const { fetchNextPage } = query;

  const remove = async (id: string) => {
    await deleteConversation(id);
    await queryClient.invalidateQueries({ queryKey: CONVERSATIONS_KEY });
  };

  return {
    items: query.data?.pages.flatMap((page) => page.items) ?? [],
    hasMore: query.hasNextPage,
    loading: query.isFetching,
    loadFailed: query.isError,
    loadMore: () => void fetchNextPage(),
    remove,
  };
}
