// @vitest-environment jsdom
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { BlockStart, Event } from "../api/types";
import { runReducer, type RunAction } from "../chat/reducer";
import { initialRunState, type RunState } from "../chat/runState";
import { fixtureEvents } from "../testSupport/fixtures";
import { Timeline } from "./Timeline";

const META = { v: 1, run_id: "r", ts: "t" } as const;

type Item =
  | { start: BlockStart["block"]; id: string }
  | { id: string; done: { label: string; text: string; status?: "done" | "error"; ids?: number[] | null } };

/** A run built from steps; a step with no `done` item is still running. */
function runOf(items: Item[], finish = false): RunState {
  let seq = 0;
  const actions: RunAction[] = [{ ...META, seq: ++seq, type: "run_start", conversation_id: null }];
  for (const item of items) {
    if ("start" in item) {
      actions.push({ ...META, seq: ++seq, type: "block_start", id: item.id, block: item.start });
      continue;
    }
    const { label, text, status = "done", ids } = item.done;
    actions.push({
      ...META,
      seq: ++seq,
      type: "block_delta",
      id: item.id,
      delta: { type: "status", text, label, step_status: status, article_ids: ids },
    } satisfies Event);
    actions.push({ ...META, seq: ++seq, type: "block_stop", id: item.id });
  }
  if (finish) actions.push({ ...META, seq: seq + 1, type: "run_stop" });
  return actions.reduce(runReducer, initialRunState);
}

const PLAN = { type: "step", kind: "plan", label: "Đang phân tích câu hỏi", status: "running" } as const;
const SEARCH = { type: "step", kind: "search_law", label: "Đang tìm: báo trước", status: "running" } as const;
const FINISHED: Item[] = [
  { id: "a", start: PLAN },
  { id: "a", done: { label: "Phân tích xong", text: "cần tra 1 lượt" } },
  { id: "b", start: SEARCH },
  { id: "b", done: { label: "Tìm được 2 điều", text: "Điều 36 và Điều 35" } },
];

describe("Timeline, closed", () => {
  it("shows only the step in progress, with its label as the server worded it", () => {
    render(<Timeline run={runOf([...FINISHED.slice(0, 2), { id: "b", start: SEARCH }])} />);
    const toggle = screen.getByRole("button");
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(toggle).toHaveTextContent("Đang tìm: báo trước");
    expect(toggle.querySelector("[data-spinner]")).not.toBeNull();
    expect(screen.queryByText("Phân tích xong")).not.toBeInTheDocument();
  });

  function searchesFinding(...found: (number[] | null | undefined)[]): Item[] {
    return found.flatMap((ids, index): Item[] => [
      { id: `s${index}`, start: SEARCH },
      { id: `s${index}`, done: { label: "Tìm được", text: "Điều", ids } },
    ]);
  }

  it("summarises a finished run by the articles the searches found, once each", () => {
    render(<Timeline run={runOf(searchesFinding([35, 36], [36, 37]), true)} />);
    expect(screen.getByRole("button")).toHaveTextContent("Đã tra cứu 3 điều luật");
    expect(screen.getByRole("button")).toHaveAttribute("aria-expanded", "false");
  });

  it("uses the same sentence for a single article", () => {
    render(<Timeline run={runOf(searchesFinding([36]), true)} />);
    expect(screen.getByRole("button")).toHaveTextContent("Đã tra cứu 1 điều luật");
  });

  it("counts many articles", () => {
    const ids = Array.from({ length: 24 }, (_, index) => index + 1);
    render(<Timeline run={runOf(searchesFinding(ids), true)} />);
    expect(screen.getByRole("button")).toHaveTextContent("Đã tra cứu 24 điều luật");
  });

  it("does not count the articles the answer cites", () => {
    const cited: Item = {
      id: "c",
      start: { type: "citation", law_id: "l", article_no: 36, clause_no: null },
    };
    render(<Timeline run={runOf([...FINISHED, cited], true)} />);
    expect(screen.getByRole("button")).toHaveTextContent("Đã thực hiện 2 bước");
  });

  it.each([[[]], [null], [undefined]])(
    "falls back to the number of steps when the searches found %s",
    (ids) => {
      render(<Timeline run={runOf(searchesFinding(ids, ids), true)} />);
      expect(screen.getByRole("button")).toHaveTextContent("Đã thực hiện 2 bước");
    },
  );

  it("renders nothing when the run has no steps", () => {
    const { container } = render(<Timeline run={initialRunState} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("Timeline, opened", () => {
  it("titles a finished run with the number of steps and lists each with its detail", async () => {
    render(<Timeline run={runOf(FINISHED, true)} />);
    const toggle = screen.getByRole("button");
    await userEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(toggle).toHaveTextContent("Các bước đã thực hiện (2)");
    expect(screen.getByText("Phân tích xong")).toBeVisible();
    expect(screen.getByText("cần tra 1 lượt")).toBeVisible();
    expect(screen.getByText("Tìm được 2 điều")).toBeVisible();
    expect(screen.getByText("Điều 36 và Điều 35")).toBeVisible();
    expect(screen.getAllByText(/Đã xong/)).toHaveLength(2);
  });

  it("titles a run with a running step 'Đang thực hiện…' and shows its spinner", async () => {
    render(<Timeline run={runOf([...FINISHED, { id: "c", start: PLAN }])} />);
    await userEvent.click(screen.getByRole("button"));
    expect(screen.getByRole("button")).toHaveTextContent("Đang thực hiện…");
    expect(screen.getByText(/Đang chạy/)).toBeInTheDocument();
    expect(document.querySelectorAll("[data-spinner]")).toHaveLength(1);
  });

  it("shows an error step with its fixed sentence and an error mark", async () => {
    const run = runOf([
      { id: "a", start: SEARCH },
      { id: "a", done: { label: "Tra cứu không thành công", text: "", status: "error" } },
    ]);
    render(<Timeline run={run} />);
    await userEvent.click(screen.getByRole("button"));
    expect(screen.getByText("Tra cứu không thành công")).toBeVisible();
    expect(screen.getByText(/Lỗi/)).toBeInTheDocument();
  });

  it("cuts a long label to one line and keeps it whole in the tooltip", async () => {
    const label = "Đang tìm: " + "quyền đơn phương chấm dứt hợp đồng lao động ".repeat(4).trim();
    render(<Timeline run={runOf([{ id: "a", start: { ...SEARCH, label } }])} />);
    await userEvent.click(screen.getByRole("button"));
    const row = screen.getAllByTitle(label).at(-1);
    expect(row).toHaveClass("truncate");
  });

  it("keeps the nested tool call of a subagent under it", async () => {
    const events = fixtureEvents("tools").slice(0, 4);
    const run = events.reduce<RunState>(runReducer, initialRunState);
    render(<Timeline run={run} />);
    await userEvent.click(screen.getByRole("button"));
    expect(screen.getByText("Đang kiểm tra điều khoản thử việc")).toBeVisible();
    expect(screen.getByText("Đọc Điều 25")).toBeVisible();
  });
});
