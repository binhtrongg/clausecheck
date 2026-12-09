import { toApiError } from "./errors";
import type {
  Article,
  ConversationList,
  Conversation,
  Document,
  FeedbackRequest,
  Me,
} from "./types";

const API_ROOT = "/api";

/**
 * The single place where a response body is typed. The types are generated from the
 * server's own schema, so this is a statement about the contract, not a guess.
 */
function asContract<T>(body: unknown): T {
  return body as T; // Contract types are generated from the server schema (see gen:types).
}

async function request(path: string, init: RequestInit = {}): Promise<Response> {
  const response = await fetch(`${API_ROOT}${path}`, { credentials: "same-origin", ...init });
  if (!response.ok) throw await toApiError(response);
  return response;
}

async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await request(path, { signal });
  return asContract<T>(await response.json());
}

function jsonInit(method: string, body: object, signal?: AbortSignal): RequestInit {
  return {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  };
}

export const getMe = (signal?: AbortSignal) => getJson<Me>("/me", signal);

export async function logout(): Promise<void> {
  await request("/auth/logout", { method: "POST" });
}

export const getArticle = (lawId: string, articleNo: number, signal?: AbortSignal) =>
  getJson<Article>(`/laws/${encodeURIComponent(lawId)}/articles/${articleNo}`, signal);

export function listConversations(cursor: string | null, signal?: AbortSignal) {
  const query = cursor === null ? "" : `?cursor=${encodeURIComponent(cursor)}`;
  return getJson<ConversationList>(`/conversations${query}`, signal);
}

export const getConversation = (id: string, signal?: AbortSignal) =>
  getJson<Conversation>(`/conversations/${encodeURIComponent(id)}`, signal);

export async function deleteConversation(id: string): Promise<void> {
  await request(`/conversations/${encodeURIComponent(id)}`, { method: "DELETE" });
}

export async function sendFeedback(feedback: FeedbackRequest): Promise<void> {
  await request("/feedback", jsonInit("POST", feedback));
}

export async function uploadDocument(file: File, signal?: AbortSignal): Promise<Document> {
  const form = new FormData();
  form.append("file", file);
  const response = await request("/upload", { method: "POST", body: form, signal });
  return asContract<Document>(await response.json());
}

export const getDocument = (docId: string, signal?: AbortSignal) =>
  getJson<Document>(`/docs/${encodeURIComponent(docId)}`, signal);

/** Opens the chat stream; non-2xx responses throw ApiError before any event is read. */
export async function openChatStream(
  body: object,
  signal: AbortSignal,
): Promise<ReadableStream<Uint8Array>> {
  const response = await request("/chat", {
    ...jsonInit("POST", body, signal),
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
  });
  if (response.body === null) throw new Error("Chat response has no body");
  return response.body;
}
