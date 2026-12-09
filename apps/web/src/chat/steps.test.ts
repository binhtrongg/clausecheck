import { describe, expect, it } from "vitest";
import type { BlockStart, CitationBlock, Event } from "../api/types";
import { runReducer, type RunAction } from "./reducer";
import { initialRunState, type RunState } from "./runState";
import { citedArticleCount, currentStep, hasRunningStep, stepGroup } from "./steps";

const META = { v: 1, run_id: "r", ts: "t" } as const;
let seq = 1;

function replay(blocks: [string, BlockStart["block"]][], stopped: string[] = []): RunState {
  seq = 1;
  const actions: RunAction[] = [{ ...META, seq, type: "run_start", conversation_id: null }];
  for (const [id, block] of blocks) {
    actions.push({ ...META, seq: ++seq, type: "block_start", id, block } satisfies Event);
  }
  for (const id of stopped) actions.push({ ...META, seq: ++seq, type: "block_stop", id });
  return actions.reduce(runReducer, initialRunState);
}

function step(kind: string, label = kind): BlockStart["block"] {
  return { type: "step", kind, label } as unknown as BlockStart["block"];
}

describe("stepGroup", () => {
  it.each([
    ["search_law", "search"],
    ["get_article", "search"],
    ["evaluate", "evaluate"],
    ["plan", "other"],
    ["guard", "other"],
    ["calc", "other"],
    ["kind_from_the_future", "other"],
  ])("puts kind %s in %s", (kind, group) => {
    const state = replay([["a", step(kind)]]);
    expect(stepGroup(state.blocks.a)).toBe(group);
  });
});

describe("currentStep", () => {
  it("is null without steps and the running step otherwise", () => {
    expect(currentStep(initialRunState)).toBeNull();
    const state = replay([["a", step("plan")], ["b", step("search_law")]], ["a"]);
    expect(currentStep(state)?.id).toBe("b");
    expect(hasRunningStep(state)).toBe(true);
  });

  it("is the last step when none is running", () => {
    const state = replay([["a", step("plan")], ["b", step("evaluate")]], ["a", "b"]);
    expect(currentStep(state)?.id).toBe("b");
    expect(hasRunningStep(state)).toBe(false);
  });
});

describe("citedArticleCount", () => {
  it("counts an article once however many clauses are cited", () => {
    const cite = (clause: string | null): CitationBlock => ({
      type: "citation",
      law_id: "l",
      article_no: 25,
      clause_no: clause,
    });
    const state = replay([["a", cite("1")], ["b", cite("2")], ["c", { ...cite(null), article_no: 26 }]]);
    expect(citedArticleCount(state)).toBe(2);
  });
});
