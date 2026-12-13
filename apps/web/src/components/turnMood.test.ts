import { describe, expect, it } from "vitest";
import type { BlockStart } from "../api/types";
import { runReducer } from "../chat/reducer";
import { initialRunState, type RunState } from "../chat/runState";
import type { Turn } from "../chat/turns";
import { moodOf } from "./turnMood";

const META = { v: 1, run_id: "r", ts: "t" } as const;

function runWith(kind: string | null): RunState {
  const start = { ...META, seq: 1, type: "run_start", conversation_id: null } as const;
  let state = runReducer(initialRunState, start);
  if (kind === null) return state;
  const block = { type: "step", kind, label: "x" } as unknown as BlockStart["block"];
  state = runReducer(state, { ...META, seq: 2, type: "block_start", id: "a", block });
  return state;
}

function turnOf(run: RunState): Turn {
  return { id: "t", question: "q", attachments: [], run, failure: null, stored: null };
}

const moodFor = (run: RunState, celebrating = false) =>
  moodOf({ turn: turnOf(run), hasText: false, waiting: false, celebrating });

describe("moodOf", () => {
  it("searches while a search step runs, for either search kind", () => {
    expect(moodFor(runWith("search_law"))).toBe("searching");
    expect(moodFor(runWith("get_article"))).toBe("searching");
  });

  it("thinks while the model weighs what it found", () => {
    expect(moodFor(runWith("evaluate"))).toBe("thinking");
  });

  it("thinks during the steps that are neither, including an unknown kind", () => {
    expect(moodFor(runWith("plan"))).toBe("thinking");
    expect(moodFor(runWith("kind_from_the_future"))).toBe("thinking");
  });

  it("is happy when the run is done, then idle", () => {
    const run = runReducer(runWith("search_law"), { ...META, seq: 3, type: "run_stop" });
    expect(moodFor(run, true)).toBe("done");
    expect(moodFor(run, false)).toBe("idle");
  });

  it("shows the error face when the run failed", () => {
    const run = runReducer(runWith("search_law"), {
      ...META,
      seq: 3,
      type: "error",
      code: "upstream_error",
      message: "x",
      retryable: true,
    });
    expect(moodFor(run)).toBe("error");
  });

  it("shows the refusing face when the question was blocked", () => {
    const run = runReducer(runWith("guard"), {
      ...META,
      seq: 3,
      type: "error",
      code: "input_blocked",
      message: "x",
      retryable: false,
    });
    expect(moodFor(run)).toBe("refuse");
  });
});
