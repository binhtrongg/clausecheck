// @vitest-environment jsdom
import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { useCitationPanel } from "./useCitationPanel";

const CITATION = { law_id: "lao-dong-2019", article_no: 42, clause_no: "1" };

function chip(): HTMLButtonElement {
  return document.body.appendChild(document.createElement("button"));
}

describe("useCitationPanel", () => {
  it("returns focus to the used chip, even when another has the same label", () => {
    const { result } = renderHook(() => useCitationPanel());
    const used = chip();
    act(() => result.current.registerChip("t/a", chip()));
    act(() => result.current.open(CITATION, { element: used, key: "t/a" }));
    act(() => result.current.close());
    expect(document.activeElement).toBe(used);
  });

  it("finds the replacement of a chip that was mounted again", () => {
    const { result } = renderHook(() => useCitationPanel());
    const used = chip();
    act(() => result.current.open(CITATION, { element: used, key: "t/a" }));
    const replacement = chip();
    used.remove();
    act(() => result.current.registerChip("t/a", replacement));
    act(() => result.current.close());
    expect(document.activeElement).toBe(replacement);
  });
});
