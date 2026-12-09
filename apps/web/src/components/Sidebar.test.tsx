// @vitest-environment jsdom
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderApp } from "../testSupport/renderApp";
import type { Conversation, ConversationSummary } from "../api/types";
import { jsonResponse, noContent, requestsTo, stubApi } from "../testSupport/mockApi";

function summary(id: string, preview: string): ConversationSummary {
  return { id, title: preview, preview, created_at: "t", updated_at: "t", expires_at: "t" };
}

function page(items: ConversationSummary[]) {
  return { items, next_cursor: null };
}

const STORED: Conversation = {
  id: "c1",
  title: "Thử việc",
  preview: "Thử việc",
  running: false,
  created_at: "t",
  updated_at: "t",
  expires_at: "t",
  messages: [
    {
      id: "m1",
      role: "user",
      content: "Thử việc bao lâu?",
      run_id: "r0",
      status: "complete",
      created_at: "t",
      feedback: null,
      citations: [],
    },
    {
      id: "m2",
      role: "assistant",
      content: "Xem [Điều 25].",
      run_id: "r1",
      status: "partial",
      created_at: "t",
      feedback: null,
      citations: [{ law_id: "lao-dong-2019", article_no: 25, clause_no: null }],
    },
  ],
};

afterEach(() => vi.unstubAllGlobals());

describe("Sidebar", () => {
  it("pages through the list with next_cursor", async () => {
    const fetchMock = stubApi({
      "GET /api/conversations": (_init, url) =>
        url.includes("cursor=a")
          ? Response.json({ items: [summary("b", "Hội thoại B")], next_cursor: null })
          : Response.json({ items: [summary("a", "Hội thoại A")], next_cursor: "a" }),
    });
    await renderApp();
    expect(await screen.findByText("Hội thoại A")).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Xem thêm" }));
    expect(await screen.findByText("Hội thoại B")).toBeVisible();
    expect(screen.getByText("Hội thoại A")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Xem thêm" })).not.toBeInTheDocument();
    expect(requestsTo(fetchMock, "GET /api/conversations")[1][0]).toContain("cursor=a");
  });

  it("opens a stored conversation with its citations and status note", async () => {
    stubApi({
      "GET /api/conversations/c1": jsonResponse(STORED),
      "GET /api/conversations": jsonResponse(page([summary("c1", "Thử việc")])),
    });
    await renderApp();
    await userEvent.click(await screen.findByRole("button", { name: "Thử việc" }));
    expect(await screen.findByText("Thử việc bao lâu?")).toBeVisible();
    expect(screen.getByRole("button", { name: "Điều 25" })).toBeVisible();
    expect(screen.getByText("Câu trả lời bị gián đoạn giữa chừng.")).toBeVisible();
  });

  it("explains a 409 when deleting a running conversation and keeps it listed", async () => {
    stubApi({
      "GET /api/conversations": jsonResponse(page([summary("c1", "Đang chạy")])),
      "DELETE /api/conversations/c1": jsonResponse(
        { code: "conversation_busy", request_id: "r" },
        409,
      ),
    });
    await renderApp();
    const remove = await screen.findByRole("button", { name: /Xóa hội thoại: Đang chạy/ });
    await userEvent.click(remove);
    expect(await screen.findByText(/Hội thoại đang chạy/)).toBeVisible();
    expect(screen.getByText("Đang chạy")).toBeVisible();
  });

  it("removes a deleted conversation from the list", async () => {
    let deleted = false;
    stubApi({
      "GET /api/conversations": (...args) =>
        jsonResponse(page(deleted ? [] : [summary("c1", "Xóa tôi")]))(...args),
      "DELETE /api/conversations/c1": (...args) => {
        deleted = true;
        return noContent(...args);
      },
    });
    await renderApp();
    const remove = await screen.findByRole("button", { name: /Xóa hội thoại: Xóa tôi/ });
    await userEvent.click(remove);
    await vi.waitFor(() => expect(screen.queryByText("Xóa tôi")).not.toBeInTheDocument());
  });
});
