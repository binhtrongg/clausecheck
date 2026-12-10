// @vitest-environment jsdom
import { act, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AnswerText, preloadMarkdown } from "./AnswerText";

const CITATIONS = [{ law_id: "lao-dong-2019", article_no: 46, clause_no: "1" }];
const ANSWER = "Trợ cấp theo [Điều 46, khoản 1] nhé.";

function view(text: string, citations = CITATIONS, phase: "streaming" | "complete" = "streaming") {
  const sources = { citations, unverified: new Set<number>(), phase };
  return <AnswerText text={text} sources={sources} onOpenCitation={() => {}} />;
}

describe("AnswerText while streaming", () => {
  it("never shows a half written or unresolved marker as raw text", async () => {
    await preloadMarkdown();
    let rendered!: ReturnType<typeof render>;
    await act(async () => {
      rendered = render(view("", []));
    });
    for (let end = 1; end <= ANSWER.length; end++) {
      await act(async () => rendered.rerender(view(ANSWER.slice(0, end), [])));
      expect(rendered.container.textContent).not.toMatch(/\[|\]/);
      expect(screen.queryByRole("button")).toBeNull();
    }
    expect(screen.getByText("Điều 46 · khoản 1")).toHaveAttribute("data-citation", "pending");
    await act(async () => rendered.rerender(view(ANSWER, CITATIONS, "complete")));
    expect(screen.getByRole("button", { name: "Điều 46 · khoản 1" })).toBeVisible();
  });
});
