// @vitest-environment jsdom
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { runReducer } from "../chat/reducer";
import { initialRunState } from "../chat/runState";
import { fixtureEvents } from "../testSupport/fixtures";
import { Timeline } from "./Timeline";

function runAfter(count?: number) {
  return fixtureEvents("tools").slice(0, count).reduce(runReducer, initialRunState);
}

describe("Timeline", () => {
  it("shows a running subagent with its running tool call, expanded", () => {
    render(<Timeline run={runAfter(4)} />);
    expect(screen.getByText("Đang kiểm tra điều khoản thử việc")).toBeVisible();
    expect(screen.getByText("Đọc Điều 25")).toBeVisible();
    expect(screen.getAllByLabelText("Đang chạy")).toHaveLength(2);
  });

  it("shows finished steps as done and collapsed", () => {
    const { container } = render(<Timeline run={runAfter()} />);
    expect(screen.getAllByLabelText("Đã xong")).toHaveLength(2);
    expect(screen.getByText("đã đọc Điều 25")).toBeInTheDocument();
    expect(container.querySelector("details")).not.toHaveAttribute("open");
  });

  it("renders nothing when the run has no steps", () => {
    const { container } = render(<Timeline run={initialRunState} />);
    expect(container).toBeEmptyDOMElement();
  });
});
