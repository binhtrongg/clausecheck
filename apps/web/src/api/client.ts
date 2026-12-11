import {
  parseArticle,
  parseConversation,
  parseConversationList,
  parseConversationSummary,
  parseDocument,
  parseMe,
} from "./contract";
import { toApiError } from "./errors";
import type { Document, FeedbackRequest } from "./types";

const API_ROOT = "/api";

async function request(path: string, init: RequestInit = {}): Promise<Response> {
  const response = await fetch(`${API_ROOT}${path}`, { credentials: "same-origin", ...init });
  if (!response.ok) throw await toApiError(response);
  return response;
}

async function getJson<T>(
  path: string,
  parse: (body: unknown) => T,
  signal?: AbortSignal,
): Promise<T> {
  const response = await request(path, { signal });
  return parse(await response.json());
}

function jsonInit(method: string, body: object, signal?: AbortSignal): RequestInit {
  return {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  };
}

export const getMe = (signal?: AbortSignal) => getJson("/me", parseMe, signal);

export async function acceptConsent(noticeVersion: string): Promise<void> {
  await request("/consent", jsonInit("POST", { notice_version: noticeVersion }));
}

export async function logout(): Promise<void> {
  await request("/auth/logout", { method: "POST" });
}

export const getArticle = (lawId: string, articleNo: number, signal?: AbortSignal) =>
  getJson(`/laws/${encodeURIComponent(lawId)}/articles/${articleNo}`, parseArticle, signal);

export function listConversations(cursor: string | null, signal?: AbortSignal) {
  const query = cursor === null ? "" : `?cursor=${encodeURIComponent(cursor)}`;
  return getJson(`/conversations${query}`, parseConversationList, signal);
}

export const getConversation = (id: string, signal?: AbortSignal) =>
  getJson(`/conversations/${encodeURIComponent(id)}`, parseConversation, signal);

export async function renameConversation(id: string, title: string) {
  const response = await request(
    `/conversations/${encodeURIComponent(id)}`,
    jsonInit("PATCH", { title }),
  );
  return parseConversationSummary(await response.json());
}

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
  return parseDocument(await response.json());
}

export const getDocument = (docId: string, signal?: AbortSignal) =>
  getJson(`/docs/${encodeURIComponent(docId)}`, parseDocument, signal);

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
