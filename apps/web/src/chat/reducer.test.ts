import { describe, expect, it } from "vitest";
import type { BlockStart, Event } from "../api/types";
import { fixtureEvents, type FixtureName } from "../testSupport/fixtures";
import { runReducer, type RunAction } from "./reducer";
import { initialRunState, type RunState } from "./runState";
import { answerText, citations, outcome } from "./selectors";

function replay(actions: readonly RunAction[]): RunState {
  return actions.reduce(runReducer, initialRunState);
}

function replayFixture(name: FixtureName): RunState {
  return replay(fixtureEvents(name));
}

const META = { v: 1, run_id: "r", ts: "t" } as const;

function start(
  seq: number,
  id: string,
  block: BlockStart["block"],
  parent: string | null = null,
) {
  return { ...META, seq, type: "block_start", id, parent_id: parent, block } satisfies Event;
}

function stop(seq: number, id: string) {
  return { ...META, seq, type: "block_stop", id } satisfies Event;
}

const RUN_START = { ...META, seq: 1, type: "run_start", conversation_id: null } satisfies Event;
const TEXT = { type: "text" } as const;

describe("every recorded fixture", () => {
  const names: FixtureName[] = [
    "answer",
    "tools",
    "long",
    "upstream",
    "budget",
    "quota",
    "blocked",
  ];

  it.each(names)("%s replays without contract violations and with no open block", (name) => {
    const state = replayFixture(name);
    expect(state.violations).toEqual([]);
    expect(Object.values(state.blocks).filter((block) => block.open)).toEqual([]);
    expect(["complete", "error"]).toContain(state.status);
  });
});

describe("answer fixture", () => {
  const state = replayFixture("answer");

  it("builds the step, the text and the citation in order", () => {
    expect(state.rootIds.map((id) => state.blocks[id].spec.type)).toEqual([
      "step",
      "text",
      "citation",
    ]);
    expect(state.blocks.b1.detail).toBe("tìm được 1 điều");
  });

  it("concatenates text deltas without losing any", () => {
    expect(answerText(state)).toBe(
      "Đây là câu trả lời giả để dựng giao diện. Thời gian thử việc xem [Điều 25].",
    );
  });

  it("exposes the citation and the run facts", () => {
    expect(citations(state)).toEqual([
      { law_id: "lao-dong-2019", article_no: 25, clause_no: null },
    ]);
    expect(state).toMatchObject({
      conversationId: "c_answer",
      quotaRemaining: 19,
      usage: { input_tokens: 100, output_tokens: 40 },
      status: "complete",
    });
    expect(outcome(state)).toBe("complete");
  });
});

describe("tools fixture", () => {
  it("nests the tool call under the subagent and keeps the args", () => {
    const state = replayFixture("tools");
    expect(state.rootIds).toEqual(["b1", "b3", "b4"]);
    expect(state.blocks.b1.childIds).toEqual(["b2"]);
    expect(state.blocks.b2).toMatchObject({
      parentId: "b1",
      args: '{"article_no": 25}',
      detail: "đã đọc Điều 25",
    });
  });
});

describe("failed runs", () => {
  it("upstream error after text is partial, and the refunded quota is kept", () => {
    const state = replayFixture("upstream");
    expect(state.error).toMatchObject({ code: "upstream_error", retryable: true });
    expect(state.quotaRemaining).toBe(20);
    expect(outcome(state)).toBe("partial");
  });

  it("budget error before any text is a plain error", () => {
    expect(outcome(replayFixture("budget"))).toBe("error");
  });

  it("quota error leaves the conversation id null, so the turn is local only", () => {
    const state = replayFixture("quota");
    expect(state.conversationId).toBeNull();
    expect(state.error?.code).toBe("quota_exceeded");
  });

  it("blocked turn keeps its closed guard step and the Vietnamese message", () => {
    const state = replayFixture("blocked");
    expect(state.blocks.b1.open).toBe(false);
    expect(state.error?.message).toBe("Câu hỏi bị từ chối vì có nội dung không được phép.");
  });
});

describe("stream integrity", () => {
  it("ignores a duplicated event with the same seq", () => {
    const events = fixtureEvents("answer");
    const duplicated = [...events.slice(0, 8), events[7], ...events.slice(8)];
    const state = replay(duplicated);
    expect(answerText(state)).toBe(answerText(replayFixture("answer")));
    expect(state.violations).toEqual([]);
  });

  it("applies interleaved blocks by id", () => {
    const state = replay([
      RUN_START,
      start(2, "a", { type: "step", kind: "search_law", label: "A" }),
      start(3, "b", { type: "step", kind: "get_article", label: "B" }),
      { ...META, seq: 4, type: "block_delta", id: "a", delta: { type: "status", text: "a1" } },
      stop(5, "b"),
      stop(6, "a"),
    ]);
    expect(state.blocks.a).toMatchObject({ detail: "a1", open: false });
    expect(state.blocks.b).toMatchObject({ detail: null, open: false });
  });

  it("records a violation for a delta on an unknown block and drops it", () => {
    const state = replay([
      RUN_START,
      {
        ...META,
        seq: 2,
        type: "block_delta",
        id: "ghost",
        delta: { type: "status", text: "x" },
      },
    ]);
    expect(state.violations).toEqual(["delta_unknown_block:ghost"]);
    expect(state.blocks).toEqual({});
  });

  it("records a violation for text delivered to a non-text block", () => {
    const state = replay([
      RUN_START,
      start(2, "s", { type: "step", kind: "plan", label: "S" }),
      {
        ...META,
        seq: 3,
        type: "block_delta",
        id: "s",
        delta: { type: "text_delta", text: "x" },
      },
    ]);
    expect(state.violations).toEqual(["text_in_step"]);
    expect(state.blocks.s.text).toBe("");
  });

  it("flags a run_stop that leaves a block open, then closes it", () => {
    const state = replay([RUN_START, start(2, "t", TEXT), { ...META, seq: 3, type: "run_stop" }]);
    expect(state.violations).toEqual(["run_stop_with_open_blocks"]);
    expect(state.blocks.t.open).toBe(false);
  });

  it("flags a gap in seq but still applies the event", () => {
    const state = replay([RUN_START, start(5, "t", TEXT)]);
    expect(state.violations).toEqual(["seq_gap:5"]);
    expect(state.blocks.t).toBeDefined();
  });

  it("falls back to a root block when the parent is unknown", () => {
    const state = replay([RUN_START, start(2, "c", TEXT, "nope")]);
    expect(state.rootIds).toEqual(["c"]);
    expect(state.violations).toEqual(["unknown_parent:nope"]);
  });

  it("ignores events of another run", () => {
    const state = replay([RUN_START, { ...META, run_id: "other", seq: 2, type: "run_stop" }]);
    expect(state.status).toBe("running");
    expect(state.violations).toEqual(["foreign_run:other"]);
  });

  it("lets a title event pass without changing the turn", () => {
    const before = replay([RUN_START]);
    const after = replay([
      RUN_START,
      { ...META, seq: 2, type: "title", conversation_id: "c1", title: "Thử việc" },
    ]);
    // Only the sequence moves: the name is for the conversation list, not for the turn.
    expect(after).toEqual({ ...before, lastSeq: 2 });
    expect(after.violations).toEqual([]);
  });

  it("flags events that arrive after the run has ended", () => {
    const state = replay([
      RUN_START,
      { ...META, seq: 2, type: "run_stop" },
      { ...META, seq: 3, type: "quota_update", remaining: 1 },
    ]);
    expect(state.violations).toEqual(["event_after_end:quota_update"]);
    expect(state.quotaRemaining).toBeNull();
  });
});

describe("local endings", () => {
  const midRun: RunAction[] = [RUN_START, start(2, "t", TEXT)];

  it("marks a user cancel as cancelled and closes open blocks", () => {
    const state = replay([...midRun, { type: "aborted" }]);
    expect(state.status).toBe("cancelled");
    expect(state.blocks.t.open).toBe(false);
    expect(outcome(state)).toBe("cancelled");
  });

  it("marks a connection that ends silently as interrupted", () => {
    expect(outcome(replay([...midRun, { type: "stream_ended" }]))).toBe("interrupted");
  });

  it("does not overwrite a finished run when the stream then ends", () => {
    const state = replayFixture("answer");
    expect(runReducer(state, { type: "stream_ended" })).toBe(state);
    expect(runReducer(state, { type: "aborted" })).toBe(state);
  });

  it("resets to the initial state", () => {
    expect(runReducer(replayFixture("answer"), { type: "reset" })).toBe(initialRunState);
  });
});

describe("step labels and status", () => {
  const SEARCH = {
    type: "step",
    kind: "search_law",
    label: "Đang tìm: nghĩa vụ báo trước",
    status: "running",
  } as const;

  function statusDelta(
    seq: number,
    id: string,
    delta: {
      text: string;
      label?: string | null;
      step_status?: "running" | "done" | "error" | null;
      article_ids?: number[] | null;
    },
  ) {
    return { ...META, seq, type: "block_delta", id, delta: { type: "status", ...delta } } satisfies Event;
  }

  it("starts a step as running with the label the server sent", () => {
    const state = replay([RUN_START, start(2, "a", SEARCH)]);
    expect(state.blocks.a).toMatchObject({
      label: "Đang tìm: nghĩa vụ báo trước",
      stepStatus: "running",
      open: true,
    });
  });

  it("turns the same step from running to done with the closing label and the detail", () => {
    const state = replay([
      RUN_START,
      start(2, "a", SEARCH),
      statusDelta(3, "a", { text: "Điều 36 và Điều 35", label: "Tìm được 2 điều", step_status: "done" }),
      stop(4, "a"),
    ]);
    expect(state.rootIds).toEqual(["a"]);
    expect(state.blocks.a).toMatchObject({
      label: "Tìm được 2 điều",
      stepStatus: "done",
      detail: "Điều 36 và Điều 35",
      open: false,
    });
    expect(state.violations).toEqual([]);
  });

  it("turns a running step into an error", () => {
    const state = replay([
      RUN_START,
      start(2, "a", SEARCH),
      statusDelta(3, "a", { text: "", label: "Tra cứu không thành công", step_status: "error" }),
      stop(4, "a"),
    ]);
    expect(state.blocks.a).toMatchObject({ label: "Tra cứu không thành công", stepStatus: "error" });
  });

  it("keeps the label and treats a stop as done when the server sends no step_status", () => {
    const state = replay([
      RUN_START,
      start(2, "a", { type: "step", kind: "search_law", label: "Đang tìm điều luật" }),
      statusDelta(3, "a", { text: "tìm được 1 điều" }),
      stop(4, "a"),
    ]);
    expect(state.blocks.a).toMatchObject({
      label: "Đang tìm điều luật",
      stepStatus: "done",
      detail: "tìm được 1 điều",
    });
  });

  it("reads null label and step_status, as the recorded fixtures carry them, as absent", () => {
    const state = replay([
      RUN_START,
      start(2, "a", SEARCH),
      statusDelta(3, "a", { text: "x", label: null, step_status: null }),
    ]);
    expect(state.blocks.a).toMatchObject({ label: SEARCH.label, stepStatus: "running" });
  });

  it("keeps an unknown kind and a very long label as they came", () => {
    const label = "Đang tìm: " + "quyền đơn phương chấm dứt hợp đồng ".repeat(12);
    const unknown = { type: "step", kind: "kind_from_the_future", label } as unknown as BlockStart["block"];
    const state = replay([RUN_START, start(2, "a", unknown)]);
    expect(state.blocks.a.label).toBe(label);
    expect(state.violations).toEqual([]);
  });

  it("does not show a step cut off by a failed run as done", () => {
    const state = replay([
      RUN_START,
      start(2, "a", SEARCH),
      { ...META, seq: 3, type: "error", code: "upstream_error", message: "x", retryable: true },
    ]);
    expect(state.blocks.a).toMatchObject({ open: false, stepStatus: "error" });
  });
});

describe("articles found by the searches", () => {
  const search = (kind: "search_law" | "get_article" | "plan") =>
    ({ type: "step", kind, label: "x", status: "running" }) as const;

  function afterSearches(...found: (number[] | null | undefined)[]): RunState {
    const actions: RunAction[] = [RUN_START];
    let seq = 1;
    found.forEach((ids, index) => {
      const id = `s${index}`;
      actions.push(start(++seq, id, search("search_law")));
      const delta = { text: "t", step_status: "done" as const, article_ids: ids };
      actions.push({ ...META, seq: ++seq, type: "block_delta", id, delta: { type: "status", ...delta } });
      actions.push(stop(++seq, id));
    });
    return replay(actions);
  }

  it("collects the articles of one search", () => {
    expect([...afterSearches([35, 36]).foundArticleNos].sort()).toEqual([35, 36]);
  });

  it("joins two searches without counting an article twice", () => {
    const state = afterSearches([35, 36], [36, 37]);
    expect([...state.foundArticleNos].sort()).toEqual([35, 36, 37]);
    expect(state.foundArticleNos.size).toBe(3);
  });

  it("counts nothing for an empty list, a null, or a payload without the field", () => {
    expect(afterSearches([]).foundArticleNos.size).toBe(0);
    expect(afterSearches(null).foundArticleNos.size).toBe(0);
    expect(afterSearches(undefined).foundArticleNos.size).toBe(0);
  });

  it("does not count the articles of a step that ended in error", () => {
    const state = replay([
      RUN_START,
      start(2, "a", search("search_law")),
      {
        ...META,
        seq: 3,
        type: "block_delta",
        id: "a",
        delta: { type: "status", text: "", step_status: "error", article_ids: [1, 2] },
      },
      stop(4, "a"),
    ]);
    expect(state.foundArticleNos.size).toBe(0);
  });

  it("takes get_article steps but not the ids of other kinds of step", () => {
    const delta = (id: string, seq: number) =>
      ({
        ...META,
        seq,
        type: "block_delta",
        id,
        delta: { type: "status", text: "", step_status: "done", article_ids: [7] },
      }) satisfies Event;
    const state = replay([
      RUN_START,
      start(2, "a", search("plan")),
      delta("a", 3),
      start(4, "b", search("get_article")),
      delta("b", 5),
    ]);
    expect([...state.foundArticleNos]).toEqual([7]);
  });

  it("keeps the set of the turn only: a new run starts empty", () => {
    expect(afterSearches([1]).foundArticleNos.size).toBe(1);
    expect(replay([RUN_START]).foundArticleNos.size).toBe(0);
  });
});
