// @vitest-environment jsdom
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryHistory } from "@tanstack/react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Conversation } from "../api/types";
import { jsonResponse, stubApi } from "../testSupport/mockApi";
import { renderApp } from "../testSupport/renderApp";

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
  ],
};
const SUMMARY = { id: "c1", title: "Thử việc", preview: "Thử việc", created_at: "t", updated_at: "t", expires_at: "t" };
const LIST = jsonResponse({ items: [SUMMARY], next_cursor: null });

afterEach(() => vi.unstubAllGlobals());

describe("conversation route", () => {
  it("opens the conversation named by the URL on load", async () => {
    stubApi({ "GET /api/conversations/c1": jsonResponse(STORED) });
    const history = createMemoryHistory({ initialEntries: ["/c/c1"] });
    await renderApp({ history });
    expect(await screen.findByText("Thử việc bao lâu?")).toBeVisible();
    expect(history.location.pathname).toBe("/c/c1");
  });

  it("falls back to the start page when the conversation cannot be read", async () => {
    stubApi({
      "GET /api/conversations/gone": jsonResponse({ code: "not_found", request_id: "r" }, 404),
    });
    const history = createMemoryHistory({ initialEntries: ["/c/gone"] });
    await renderApp({ history });
    expect(await screen.findByText(/Xin chào/)).toBeVisible();
    expect(history.location.pathname).toBe("/");
  });

  it("treats an unknown path as the start page", async () => {
    stubApi({});
    const history = createMemoryHistory({ initialEntries: ["/nowhere/at/all"] });
    await renderApp({ history });
    expect(history.location.pathname).toBe("/");
  });

  it("puts the id in the URL when a conversation is opened and clears it for a new one", async () => {
    stubApi({ "GET /api/conversations/c1": jsonResponse(STORED), "GET /api/conversations": LIST });
    const history = createMemoryHistory({ initialEntries: ["/"] });
    await renderApp({ history });
    await userEvent.click(await screen.findByRole("button", { name: "Thử việc" }));
    expect(await screen.findByText("Thử việc bao lâu?")).toBeVisible();
    expect(history.location.pathname).toBe("/c/c1");

    await userEvent.click(screen.getByRole("button", { name: /Hội thoại mới/ }));
    expect(history.location.pathname).toBe("/");
    expect(screen.queryByText("Thử việc bao lâu?")).not.toBeInTheDocument();
  });

  it("follows the back button between conversations", async () => {
    stubApi({ "GET /api/conversations/c1": jsonResponse(STORED), "GET /api/conversations": LIST });
    const history = createMemoryHistory({ initialEntries: ["/"] });
    await renderApp({ history });
    await userEvent.click(await screen.findByRole("button", { name: "Thử việc" }));
    expect(await screen.findByText("Thử việc bao lâu?")).toBeVisible();

    history.back();
    await vi.waitFor(() =>
      expect(screen.queryByText("Thử việc bao lâu?")).not.toBeInTheDocument(),
    );
    expect(history.location.pathname).toBe("/");
  });
});
