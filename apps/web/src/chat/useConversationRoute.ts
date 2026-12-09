import { useEffect, useRef } from "react";
import { useChat } from "./chatContext";
import { conversationIdFromPath, pathForConversation } from "./conversationRoute";

/**
 * Keeps the address bar and the open conversation in step, so a conversation has a link that
 * survives a reload and the back button moves between conversations. Renders nothing.
 */
export function useConversationRoute(): void {
  const { state, openConversation, newConversation } = useChat();
  const { conversationId } = state;
  // True while a conversation named by the URL is loading; the state still says "none" then,
  // and writing that to the URL would erase the link being opened.
  const loadingFromUrl = useRef(false);

  useEffect(() => {
    const load = (id: string | null) => {
      if (id === null) {
        newConversation();
        return;
      }
      loadingFromUrl.current = true;
      openConversation(id)
        .catch(() => {
          // An unknown, expired or foreign id: fall back to the start page.
          window.history.replaceState(null, "", pathForConversation(null));
          newConversation();
        })
        .finally(() => {
          loadingFromUrl.current = false;
        });
    };
    const openFromLocation = () => load(conversationIdFromPath(window.location.pathname));

    if (conversationIdFromPath(window.location.pathname) !== null) openFromLocation();
    window.addEventListener("popstate", openFromLocation);
    return () => window.removeEventListener("popstate", openFromLocation);
  }, [openConversation, newConversation]);

  useEffect(() => {
    if (loadingFromUrl.current) return;
    const target = pathForConversation(conversationId);
    if (window.location.pathname !== target) window.history.pushState(null, "", target);
  }, [conversationId]);
}
