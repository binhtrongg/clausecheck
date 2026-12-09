import { describe, expect, it } from "vitest";
import { ApiError } from "../api/errors";
import { fixtureEvents, type FixtureName } from "../testSupport/fixtures";
import { chatReducer, initialChatState, isSaved, type ChatState } from "./turns";

function submit(state: ChatState, turnId: string): ChatState {
  return chatReducer(state, { type: "submit", turnId, question: "q" });
}

function playInto(state: ChatState, name: FixtureName): ChatState {
  return fixtureEvents(name).reduce(
    (current, event) => chatReducer(current, { type: "run", action: event }),
    state,
  );
}

function play(name: FixtureName): ChatState {
  return playInto(submit(initialChatState, "t1"), name);
}

describe("chatReducer", () => {
  it("is busy from submit until the run ends, and remembers the conversation", () => {
    expect(submit(initialChatState, "t1").busy).toBe(true);
    const done = play("answer");
    expect(done.busy).toBe(false);
    expect(done.conversationId).toBe("c_answer");
  });

  it("keeps the reported quota after opening or starting a conversation", () => {
    const answered = play("answer");
    expect(answered.quotaRemaining).not.toBeNull();
    const opened = chatReducer(answered, {
      type: "open_conversation",
      conversationId: "c_old",
      turns: [],
    });
    expect(opened.quotaRemaining).toBe(answered.quotaRemaining);
    const fresh = chatReducer(opened, { type: "new_conversation" });
    expect(fresh.quotaRemaining).toBe(answered.quotaRemaining);
    expect(fresh.turns).toEqual([]);
  });

  it("keeps the previous conversation id when a later run reports null", () => {
    const state = playInto(submit(play("answer"), "t2"), "quota");
    expect(state.conversationId).toBe("c_answer");
    expect(state.turns).toHaveLength(2);
  });

  it("stops being busy when the request is rejected", () => {
    const error = new ApiError(429, "rate_limited", null, 5);
    const state = chatReducer(submit(initialChatState, "t1"), { type: "request_failed", error });
    expect(state.busy).toBe(false);
    expect(state.turns[0].failure).toBeInstanceOf(ApiError);
  });
});

describe("isSaved", () => {
  it.each([
    ["answer", true],
    ["upstream", true],
    ["budget", true],
    ["quota", false],
    ["blocked", false],
  ] as const)("%s -> %s", (name, saved) => {
    expect(isSaved(play(name).turns[0])).toBe(saved);
  });

  it("treats a turn rejected over HTTP as unsaved", () => {
    const failed = chatReducer(submit(initialChatState, "t1"), {
      type: "request_failed",
      error: new Error("x"),
    });
    expect(isSaved(failed.turns[0])).toBe(false);
  });
});
