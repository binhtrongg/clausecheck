// @vitest-environment jsdom
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { act } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import type { Conversation } from "../api/types";
import { jsonResponse, stubApi } from "../testSupport/mockApi";

const STORED: Conversation = {
  id: "c1",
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
  ],
};
const SUMMARY = { id: "c1", preview: "Thử việc", created_at: "t", updated_at: "t", expires_at: "t" };

afterEach(() => {
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

describe("conversation route", () => {
  it("opens the conversation named by the URL on load and keeps the URL", async () => {
    window.history.replaceState(null, "", "/c/c1");
    stubApi({ "GET /api/conversations/c1": jsonResponse(STORED) });
    render(<App />);
    expect(await screen.findByText("Thử việc bao lâu?")).toBeVisible();
    expect(window.location.pathname).toBe("/c/c1");
  });

  it("falls back to the start page when the conversation cannot be read", async () => {
    window.history.replaceState(null, "", "/c/gone");
    stubApi({
      "GET /api/conversations/gone": jsonResponse({ code: "not_found", request_id: "r" }, 404),
    });
    render(<App />);
    expect(await screen.findByText(/Xin chào/)).toBeVisible();
    expect(window.location.pathname).toBe("/");
  });

  it("puts the id in the URL when a conversation is opened and clears it for a new one", async () => {
    stubApi({
      "GET /api/conversations/c1": jsonResponse(STORED),
      "GET /api/conversations": jsonResponse({ items: [SUMMARY], next_cursor: null }),
    });
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: "Thử việc" }));
    expect(await screen.findByText("Thử việc bao lâu?")).toBeVisible();
    expect(window.location.pathname).toBe("/c/c1");

    await userEvent.click(screen.getByRole("button", { name: /Hội thoại mới/ }));
    expect(window.location.pathname).toBe("/");
  });

  it("follows the back button to the previous conversation", async () => {
    stubApi({
      "GET /api/conversations/c1": jsonResponse(STORED),
      "GET /api/conversations": jsonResponse({ items: [SUMMARY], next_cursor: null }),
    });
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: "Thử việc" }));
    expect(await screen.findByText("Thử việc bao lâu?")).toBeVisible();

    await act(async () => {
      window.history.replaceState(null, "", "/");
      window.dispatchEvent(new PopStateEvent("popstate"));
    });
    expect(screen.queryByText("Thử việc bao lâu?")).not.toBeInTheDocument();
  });
});
