// @vitest-environment jsdom
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Article } from "../api/types";
import { renderWithQuery } from "../testSupport/renderApp";
import { ArticlePanel } from "./ArticlePanel";

const ARTICLE: Article = {
  article_no: 25,
  chapter: "Chương III",
  section: null,
  law_id: "lao-dong-2019",
  title: "Điều 25. Thử việc",
  text: "",
  clauses: [
    { clause_no: "1", text: "Hai bên có thể thỏa thuận.", points: [] },
    { clause_no: "2", text: "Nội dung thử việc.", points: [{ letter: "a", text: "Thời gian." }] },
  ],
};
const CITATION = { law_id: "lao-dong-2019", article_no: 25, clause_no: "2" };

afterEach(() => vi.unstubAllGlobals());

describe("ArticlePanel", () => {
  it("loads the article from the laws endpoint and highlights the cited clause", async () => {
    const fetchMock = vi.fn(() => Promise.resolve(Response.json(ARTICLE)));
    vi.stubGlobal("fetch", fetchMock);
    renderWithQuery(<ArticlePanel citation={CITATION} onClose={() => undefined} />);
    expect(await screen.findByText("Điều 25. Thử việc")).toBeVisible();
    expect(fetchMock.mock.calls[0]).toContain("/api/laws/lao-dong-2019/articles/25");
    const clause = screen.getByText(/Nội dung thử việc/).closest("li");
    expect(clause).toHaveAttribute("data-highlight", "true");
    expect(screen.getByText(/a\) Thời gian/)).toBeVisible();
  });

  it("says so when the article cannot be loaded", async () => {
    const notFound = Response.json({ code: "not_found" }, { status: 404 });
    vi.stubGlobal("fetch", () => Promise.resolve(notFound));
    renderWithQuery(<ArticlePanel citation={CITATION} onClose={() => undefined} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Không tải được nguyên văn");
  });

  it("closes with the button and with Escape", async () => {
    vi.stubGlobal("fetch", () => new Promise(() => undefined));
    const onClose = vi.fn();
    renderWithQuery(<ArticlePanel citation={CITATION} onClose={onClose} />);
    await userEvent.click(screen.getByRole("button", { name: "Đóng panel điều luật" }));
    await userEvent.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalledTimes(2);
  });
});
