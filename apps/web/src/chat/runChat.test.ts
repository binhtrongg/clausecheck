import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "../api/errors";
import { chunkedStream, fixtureText } from "../testSupport/fixtures";
import { runChat } from "./runChat";
import type { RunAction } from "./reducer";

const REQUEST = { question: "mock:answer" };

function stubFetch(response: Response | (() => Promise<Response>)): void {
  const impl = typeof response === "function" ? response : () => Promise.resolve(response);
  vi.stubGlobal("fetch", vi.fn(impl));
}

afterEach(() => vi.unstubAllGlobals());

describe("runChat", () => {
  it("dispatches every event of the stream and then stream_ended", async () => {
    stubFetch(new Response(chunkedStream(fixtureText("answer"), 50), { status: 200 }));
    const actions: RunAction[] = [];
    const signal = new AbortController().signal;
    await runChat(REQUEST, { signal, dispatch: (action) => actions.push(action) });
    const types = actions.map((action) => action.type);
    expect(types).toHaveLength(14);
    expect(types.slice(0, 2)).toEqual(["run_start", "quota_update"]);
    expect(types.slice(-3)).toEqual(["run_delta", "run_stop", "stream_ended"]);
  });

  it("sends the question as JSON and asks for an event stream", async () => {
    stubFetch(new Response(chunkedStream("", 1), { status: 200 }));
    await runChat(REQUEST, { signal: new AbortController().signal, dispatch: () => undefined });
    const [url, init] = vi.mocked(fetch).mock.calls[0];
    expect(url).toBe("/api/chat");
    expect(init?.method).toBe("POST");
    expect(init?.body).toBe(JSON.stringify(REQUEST));
    expect(init?.headers).toMatchObject({ Accept: "text/event-stream" });
  });

  it("throws ApiError with Retry-After on a 429 and dispatches nothing", async () => {
    stubFetch(
      new Response(JSON.stringify({ code: "rate_limited", request_id: "q" }), {
        status: 429,
        headers: { "Retry-After": "9" },
      }),
    );
    const dispatch = vi.fn();
    const failure = runChat(REQUEST, { signal: new AbortController().signal, dispatch });
    await expect(failure).rejects.toMatchObject({ status: 429, retryAfterSeconds: 9 });
    await expect(failure).rejects.toBeInstanceOf(ApiError);
    expect(dispatch).not.toHaveBeenCalled();
  });

  it("dispatches aborted when the caller cancels mid-stream", async () => {
    const controller = new AbortController();
    stubFetch(() => {
      const body = new ReadableStream<Uint8Array>({
        start(stream) {
          stream.enqueue(new TextEncoder().encode(fixtureText("answer").slice(0, 300)));
          controller.signal.addEventListener("abort", () =>
            stream.error(new DOMException("Aborted", "AbortError")),
          );
        },
      });
      return Promise.resolve(new Response(body, { status: 200 }));
    });
    const actions: RunAction[] = [];
    const done = runChat(REQUEST, { signal: controller.signal, dispatch: (a) => actions.push(a) });
    await vi.waitFor(() => expect(actions.length).toBeGreaterThan(0));
    controller.abort();
    await done;
    expect(actions.at(-1)).toEqual({ type: "aborted" });
  });

  it("reports payloads it had to skip", async () => {
    const wire = 'data: {"v":9,"run_id":"r","seq":1,"type":"run_stop"}\n\n';
    stubFetch(new Response(chunkedStream(wire, 10), { status: 200 }));
    const ignored: string[] = [];
    await runChat(REQUEST, {
      signal: new AbortController().signal,
      dispatch: () => undefined,
      onIgnored: (reason) => ignored.push(reason),
    });
    expect(ignored).toEqual(["unsupported_event:run_stop"]);
  });
});
