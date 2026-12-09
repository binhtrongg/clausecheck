const CONVERSATION_PATH = /^\/c\/([^/]+)\/?$/;

/** The conversation id a URL path points at, or null for the start page and unknown paths. */
export function conversationIdFromPath(pathname: string): string | null {
  const match = CONVERSATION_PATH.exec(pathname);
  if (match === null) return null;
  try {
    return decodeURIComponent(match[1]);
  } catch {
    return null; // a malformed escape sequence is not a conversation link
  }
}

export function pathForConversation(conversationId: string | null): string {
  return conversationId === null ? "/" : `/c/${encodeURIComponent(conversationId)}`;
}
