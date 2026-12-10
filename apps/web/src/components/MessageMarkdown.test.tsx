// @vitest-environment jsdom
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { Citation } from "../api/types";
import type { CitationSources } from "../chat/citationSources";
import { MessageMarkdown } from "./MessageMarkdown";

function done(citations: Citation[], unverified: number[] = []): CitationSources {
  return { citations, unverified: new Set(unverified), phase: "complete" };
}

const NOOP = () => {};

describe("MessageMarkdown", () => {
  it("renders markdown and turns cited markers into chips", async () => {
    const open = vi.fn();
    const citations = [{ law_id: "lao-dong-2019", article_no: 25, clause_no: null }];
    const { container } = render(
      <MessageMarkdown
        text={"**Lưu ý:** [Điều 25] và [Điều 36, khoản 2]"}
        sources={done(citations)}
        onOpenCitation={open}
      />,
    );
    expect(container.textContent).toContain("Lưu ý:");
    expect(screen.getByText("Điều 36 · khoản 2")).toHaveAttribute("data-citation", "unverified");
    await userEvent.click(screen.getByRole("button", { name: "Điều 25" }));
    expect(open).toHaveBeenCalledWith(citations[0], expect.objectContaining({ key: "/Điều 25" }));
  });

  it("turns markers into chips in headings, lists, tables and bold text", async () => {
    const open = vi.fn();
    const text = [
      "## Căn cứ [Điều 42, khoản 1]",
      "- mục **đậm [Điều 42, khoản 2]**",
      "",
      "| Căn cứ |",
      "| --- |",
      "| [Điều 42, khoản 3] |",
      "",
      "`[Điều 42, khoản 4]` và [liên kết [Điều 42]](https://example.com)",
    ].join("\n");
    const citations = [{ law_id: "lao-dong-2019", article_no: 42, clause_no: "1" }];
    await act(async () => {
      render(<MessageMarkdown text={text} sources={done(citations)} onOpenCitation={open} />);
    });
    for (const clause of ["1", "2", "3"]) {
      await userEvent.click(screen.getByRole("button", { name: `Điều 42 · khoản ${clause}` }));
    }
    expect(open.mock.calls.map(([citation]) => citation.clause_no)).toEqual(["1", "2", "3"]);
    expect(screen.getByText("[Điều 42, khoản 4]").closest("button")).toBeNull();
    expect(screen.getByRole("link")).toHaveTextContent("liên kết [Điều 42]");
  });

  it("shows an unverified citation as text with a warning that opens nothing", async () => {
    await act(async () => {
      render(
        <MessageMarkdown text="Xem [Điều 99]." sources={done([], [99])} onOpenCitation={NOOP} />,
      );
    });
    expect(screen.getByTitle("Điều này chưa được tra cứu")).toHaveTextContent("Điều 99");
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("does not render raw HTML or images and secures external links", () => {
    const text =
      '<img src="https://evil.example/pixel"> ![x](https://evil.example/a.png) ' +
      "[link](https://example.com) <script>alert(1)</script>";
    const { container } = render(
      <MessageMarkdown text={text} sources={done([])} onOpenCitation={NOOP} />,
    );
    expect(container.querySelector("img, script")).toBeNull();
    expect(screen.getByRole("link", { name: "link" })).toHaveAttribute("rel", "noopener noreferrer");
    expect(screen.getByRole("link", { name: "link" })).toHaveAttribute("target", "_blank");
  });

  it("keeps incomplete streaming text and placeholders visible as chunks arrive", () => {
    const sources: CitationSources = { ...done([]), phase: "streaming" };
    const props = { sources, onOpenCitation: NOOP, streaming: true };
    const { rerender, container } = render(<MessageMarkdown {...props} text="Căn cứ **Điều" />);
    expect(container.textContent).toContain("Căn cứ");
    expect(container.textContent).toContain("Điều");
    rerender(<MessageMarkdown {...props} text="Căn cứ **Điều 36** và [Điều 36, khoản 2]" />);
    expect(container.textContent).toContain("Điều 36 · khoản 2");
    expect(container.querySelector("a")).toBeNull();
  });

  it("shows fenced code and Mermaid as plain text", async () => {
    const text = "```js\nconst x = 1;\n```\n\n```mermaid\ngraph TD; A-->B\n```";
    let container!: HTMLElement;
    await act(async () => {
      ({ container } = render(
        <MessageMarkdown text={text} sources={done([])} onOpenCitation={NOOP} />,
      ));
    });
    expect(container.textContent).toContain("const x = 1;");
    expect(container.textContent).toContain("graph TD; A-->B");
  });
});
