// @vitest-environment jsdom
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { MessageMarkdown } from "./MessageMarkdown";

describe("MessageMarkdown", () => {
  it("renders markdown and keeps citation markers and incomplete references readable", async () => {
    const open = vi.fn();
    const citations = [{ law_id: "lao-dong-2019", article_no: 25, clause_no: null }];
    const { container } = render(<MessageMarkdown text={"**Lưu ý:** [Điều 25] và [Điều 36, khoản 2]"} citations={citations} onOpenCitation={open} streaming />);
    expect(container.textContent).toContain("Lưu ý:");
    expect(screen.getByText(/\[Điều 36, khoản 2\]/)).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Điều 25" }));
    expect(open).toHaveBeenCalledWith(citations[0], expect.any(String));
  });
  it("does not render raw HTML or images and secures external links", () => {
    const { container } = render(<MessageMarkdown text={'<img src="https://evil.example/pixel"> ![x](https://evil.example/a.png) [link](https://example.com) <script>alert(1)</script>'} citations={[]} onOpenCitation={() => {}} />);
    expect(container.querySelector("img, script")).toBeNull();
    expect(screen.getByRole("link", { name: "link" })).toHaveAttribute("rel", "noopener noreferrer");
    expect(screen.getByRole("link", { name: "link" })).toHaveAttribute("target", "_blank");
  });
  it("keeps incomplete streaming text and placeholders visible as chunks arrive", () => {
    const props = { citations: [], onOpenCitation: () => {}, streaming: true };
    const { rerender, container } = render(<MessageMarkdown {...props} text="Căn cứ **Điều" />);
    expect(container.textContent).toContain("Căn cứ");
    expect(container.textContent).toContain("Điều");
    rerender(<MessageMarkdown {...props} text="Căn cứ **Điều 36** và [Điều 36, khoản 2]" />);
    expect(container.textContent).toContain("[Điều 36, khoản 2]");
    expect(container.querySelector("a")).toBeNull();
  });
  it("shows fenced code and Mermaid as plain text", async () => {
    let container: HTMLElement;
    await act(async () => {
      ({ container } = render(<MessageMarkdown text={"```js\nconst x = 1;\n```\n\n```mermaid\ngraph TD; A-->B\n```"} citations={[]} onOpenCitation={() => {}} />));
    });
    expect(container!.textContent).toContain("const x = 1;");
    expect(container!.textContent).toContain("graph TD; A-->B");
  });
});
