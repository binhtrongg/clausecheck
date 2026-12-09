import type { InfiniteData, QueryClient } from "@tanstack/react-query";
import { CONVERSATIONS_KEY } from "../api/queries";
import type { ConversationList } from "../api/types";

/** Same limit as the server's PATCH /api/conversations/{id}. */
export const MAX_TITLE_CHARS = 80;

export type TitleCheck =
  | { ok: true; title: string }
  | { ok: false; reason: "empty" | "too_long" };

/** The typed name as it would be saved: trimmed, never empty, at most MAX_TITLE_CHARS. */
export function checkTitle(typed: string): TitleCheck {
  const title = typed.trim();
  if (title === "") return { ok: false, reason: "empty" };
  if ([...title].length > MAX_TITLE_CHARS) return { ok: false, reason: "too_long" };
  return { ok: true, title };
}

export type ListData = InfiniteData<ConversationList, string | null>;

/**
 * The list with one conversation renamed; the same object when nothing changes, so that
 * subscribers do not re-render. A conversation being edited by hand keeps its name: a title
 * that arrives from the model must not replace what the user is typing over.
 */
export function withTitle(
  data: ListData,
  change: { id: string; title: string },
  editingId: string | null,
): ListData {
  if (change.id === editingId) return data;
  const pages = data.pages.map((page) => {
    const found = page.items.some((item) => item.id === change.id && item.title !== change.title);
    if (!found) return page;
    const items = page.items.map((item) =>
      item.id === change.id ? { ...item, title: change.title } : item,
    );
    return { ...page, items };
  });
  return pages.some((page, index) => page !== data.pages[index]) ? { ...data, pages } : data;
}

/** Renames a conversation in the cached list without fetching it again. */
export function setListTitle(
  queryClient: QueryClient,
  change: { id: string; title: string },
  editingId: string | null,
): void {
  queryClient.setQueryData<ListData>(CONVERSATIONS_KEY, (data) =>
    data === undefined ? data : withTitle(data, change, editingId),
  );
}
