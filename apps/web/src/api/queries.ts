import { infiniteQueryOptions, QueryClient, queryOptions } from "@tanstack/react-query";
import { getArticle, getConversation, getMe, listConversations } from "./client";

export const CONVERSATIONS_KEY = ["conversations"] as const;

/** A function, so the cursor type stays string | null instead of narrowing to null. */
const firstPageCursor = (): string | null => null;

export const meQuery = queryOptions({
  queryKey: ["me"],
  queryFn: ({ signal }) => getMe(signal),
});

/** An article's wording does not change while the app is open, so it is never refetched. */
export const articleQuery = (lawId: string, articleNo: number) =>
  queryOptions({
    queryKey: ["article", lawId, articleNo],
    queryFn: ({ signal }) => getArticle(lawId, articleNo, signal),
    staleTime: Infinity,
  });

export const conversationQuery = (id: string) =>
  queryOptions({
    queryKey: ["conversation", id],
    queryFn: ({ signal }) => getConversation(id, signal),
  });

export const conversationListQuery = infiniteQueryOptions({
  queryKey: CONVERSATIONS_KEY,
  queryFn: ({ pageParam, signal }) => listConversations(pageParam, signal),
  initialPageParam: firstPageCursor(),
  getNextPageParam: (page) => page.next_cursor,
});

/** No automatic retries or focus refetches: failures are shown, and quota state is local. */
export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } },
  });
}
