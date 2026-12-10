import { vi } from "vitest";
import type { Article, ConsentStatus, ConversationList, Me } from "../api/types";
import { chunkedStream, fixtureText, type FixtureName } from "./fixtures";

export const NOTICE: ConsentStatus["notice"] = {
  version: "v1",
  text: "Nội dung thông báo.",
  policy_url: "https://example.com/policy",
};
const ACCEPTED: ConsentStatus = { notice: NOTICE, accepted: true };

export const GUEST: Me = {
  consent: ACCEPTED,
  kind: "guest",
  email: null,
  name: null,
  quota: { questions_remaining: 5, uploads_remaining: 0 },
};
export const USER: Me = {
  consent: ACCEPTED,
  kind: "user",
  email: "user@example.com",
  name: "Mock User",
  quota: { questions_remaining: 30, uploads_remaining: 5 },
};
export const ARTICLE_25: Article = {
  article_no: 25,
  chapter: "Chương III",
  section: null,
  law_id: "lao-dong-2019",
  title: "Điều 25. Thử việc",
  text: "",
  clauses: [{ clause_no: "1", text: "Nội dung.", points: [] }],
};
export const EMPTY_LIST: ConversationList = { items: [], next_cursor: null };

export type Handler = (init: RequestInit | undefined, url: string) => Response | Promise<Response>;
/** Routes are keyed "METHOD /path"; the longest matching prefix wins. */
export type Routes = Record<string, Handler>;

export const chatStream =
  (scenario: FixtureName): Handler =>
  () =>
    new Response(chunkedStream(fixtureText(scenario), 40), { status: 200 });

export const jsonResponse =
  (body: object, status = 200, headers: Record<string, string> = {}): Handler =>
  () =>
    Response.json(body, { status, headers });

export const noContent: Handler = () => new Response(null, { status: 204 });

/** Replaces fetch with a router over the given routes (plus guest-friendly defaults). */
export function stubApi(routes: Routes) {
  const table: Routes = {
    "GET /api/me": jsonResponse(GUEST),
    "GET /api/conversations": jsonResponse(EMPTY_LIST),
    "GET /api/laws/lao-dong-2019/articles/25": jsonResponse(ARTICLE_25),
    ...routes,
  };
  const fetchMock = vi.fn(async (...args: Parameters<typeof fetch>) => {
    const url = String(args[0]);
    const method = args[1]?.method ?? "GET";
    const key = `${method} ${url.split("?")[0]}`;
    const match = Object.keys(table)
      .filter((route) => key.startsWith(route))
      .sort((a, b) => b.length - a.length)[0];
    if (match === undefined) throw new Error(`Unrouted request: ${method} ${url}`);
    return table[match](args[1], url);
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

export function requestsTo(fetchMock: ReturnType<typeof stubApi>, route: string) {
  return fetchMock.mock.calls.filter(
    ([url, init]) => `${init?.method ?? "GET"} ${String(url).split("?")[0]}`.startsWith(route),
  );
}
