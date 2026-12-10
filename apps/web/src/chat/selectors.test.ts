import { describe, expect, it } from "vitest";
import type { Event } from "../api/types";
import { runReducer } from "./reducer";
import { initialRunState } from "./runState";
import { citations } from "./selectors";

const META = { v: 1, run_id: "r", ts: "t" } as const;

function cited(seq: number, article_no: number, unverified?: boolean) {
  const block = { type: "citation", law_id: "l", article_no, unverified } as const;
  return { ...META, seq, type: "block_start", id: `b${seq}`, block } satisfies Event;
}

describe("citations", () => {
  it("leaves out what the server marked as unverified", () => {
    const state = [cited(1, 42), cited(2, 99, true), cited(3, 47, false)].reduce(
      runReducer,
      initialRunState,
    );

    expect(citations(state).map((item) => item.article_no)).toEqual([42, 47]);
  });
});
