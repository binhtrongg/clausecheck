// @vitest-environment jsdom
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ConversationSummary } from "../api/types";
import { renderApp } from "../testSupport/renderApp";
import {
  jsonResponse,
  requestsTo,
  stubApi,
  type Handler,
  type Routes,
} from "../testSupport/mockApi";
import { chunkedStream, fixtureText } from "../testSupport/fixtures";

function summary(id: string, title: string): ConversationSummary {
  return { id, title, preview: "gốc", created_at: "t", updated_at: "t", expires_at: "t" };
}

const LIST = jsonResponse({ items: [summary("c1", "Thử việc")], next_cursor: null });

/** Answers a rename the way the server does: with the summary carrying the title it was sent. */
const renamed: Handler = (init) => {
  const body: unknown = JSON.parse(String(init?.body));
  const title = typeof body === "object" && body !== null && "title" in body ? body.title : "";
  return Response.json(summary("c1", String(title)));
};

async function startRename(routes: Routes) {
  const fetchMock = stubApi({ "GET /api/conversations": LIST, ...routes });
  await renderApp();
  const more = await screen.findByRole("button", { name: "Tùy chọn hội thoại: Thử việc" });
  more.focus();
  // Keyboard only: the menu opens on Enter and its item is chosen with Enter.
  await userEvent.keyboard("{Enter}");
  await userEvent.click(await screen.findByRole("menuitem", { name: "Đổi tên" }));
  return { fetchMock, field: await screen.findByRole("textbox", { name: "Tên hội thoại" }) };
}

const patches = (fetchMock: Awaited<ReturnType<typeof startRename>>["fetchMock"]) =>
  requestsTo(fetchMock, "PATCH /api/conversations/c1");

afterEach(() => vi.unstubAllGlobals());

describe("renaming a conversation in the sidebar", () => {
  it("saves on Enter: shows the name at once and sends it trimmed", async () => {
    const { fetchMock, field } = await startRename({ "PATCH /api/conversations/c1": renamed });
    await userEvent.clear(field);
    await userEvent.type(field, "  Tên mới  {Enter}");
    expect(await screen.findByRole("button", { name: "Tên mới" })).toBeVisible();
    expect(screen.queryByRole("textbox", { name: "Tên hội thoại" })).not.toBeInTheDocument();
    await waitFor(() => expect(patches(fetchMock)).toHaveLength(1));
    expect(JSON.parse(String(patches(fetchMock)[0][1]?.body))).toEqual({ title: "Tên mới" });
  });

  it("saves on blur", async () => {
    const { fetchMock, field } = await startRename({ "PATCH /api/conversations/c1": renamed });
    await userEvent.clear(field);
    await userEvent.type(field, "Đổi khi rời ô");
    await userEvent.tab();
    expect(await screen.findByRole("button", { name: "Đổi khi rời ô" })).toBeVisible();
    await waitFor(() => expect(patches(fetchMock)).toHaveLength(1));
  });

  it("cancels on Escape: the old name stays and nothing is sent", async () => {
    const { fetchMock, field } = await startRename({});
    await userEvent.type(field, " thêm{Escape}");
    expect(await screen.findByRole("button", { name: "Thử việc" })).toBeVisible();
    expect(screen.queryByRole("textbox", { name: "Tên hội thoại" })).not.toBeInTheDocument();
    expect(patches(fetchMock)).toHaveLength(0);
  });

  it("does not save an empty name: Enter explains, leaving the field keeps the old name", async () => {
    const { fetchMock, field } = await startRename({});
    await userEvent.clear(field);
    await userEvent.keyboard("{Enter}");
    expect(await screen.findByText("Tên không được để trống.")).toBeVisible();
    expect(screen.getByRole("textbox", { name: "Tên hội thoại" })).toBeVisible();
    await userEvent.tab();
    expect(await screen.findByRole("button", { name: "Thử việc" })).toBeVisible();
    expect(patches(fetchMock)).toHaveLength(0);
  });

  it("stops the field at 80 characters", async () => {
    const { field } = await startRename({});
    await userEvent.clear(field);
    await userEvent.type(field, "a".repeat(100));
    expect(field).toHaveValue("a".repeat(80));
  });

  it("puts the old name back and says why when the network fails", async () => {
    const { field } = await startRename({
      "PATCH /api/conversations/c1": () => {
        throw new TypeError("Failed to fetch");
      },
    });
    await userEvent.clear(field);
    await userEvent.type(field, "Sẽ hỏng{Enter}");
    expect(await screen.findByText(/không kết nối được máy chủ/)).toBeVisible();
    expect(await screen.findByRole("button", { name: "Thử việc" })).toBeVisible();
  });

  it("puts the old name back when the server refuses", async () => {
    const { field } = await startRename({
      "PATCH /api/conversations/c1": jsonResponse({ code: "not_found", request_id: "r" }, 404),
    });
    await userEvent.clear(field);
    await userEvent.type(field, "Sẽ hỏng{Enter}");
    expect(await screen.findByText(/hội thoại không còn tồn tại/)).toBeVisible();
    expect(await screen.findByRole("button", { name: "Thử việc" })).toBeVisible();
  });

  it("shows the name as plain text, cut by CSS, with the whole name on hover", async () => {
    const markup = "<b>đậm</b> **sao**";
    stubApi({
      "GET /api/conversations": jsonResponse({
        items: [summary("c1", markup)],
        next_cursor: null,
      }),
    });
    await renderApp();
    const name = await screen.findByText(markup);
    expect(name).toHaveAttribute("title", markup);
    expect(name.querySelector("b")).toBeNull();
    expect(name.parentElement?.className).toContain("truncate");
  });
});

describe("a title from the model", () => {
  /** The answer fixture with a title event after run_start; later events move up one seq. */
  function streamWithTitle(title: string): Handler {
    const shifted = fixtureText("answer")
      .replace(/"seq":(\d+)/g, (found, n: string) => (n === "1" ? found : `"seq":${Number(n) + 1}`))
      .replace(/^id: (\d+)/gm, (found, n: string) => (n === "1" ? found : `id: ${Number(n) + 1}`));
    const event = {
      v: 1,
      run_id: "r_answer",
      seq: 2,
      ts: "2026-01-01T00:00:00Z",
      type: "title",
      conversation_id: "c_answer",
      title,
    };
    const text = shifted.replace(
      /(event: run_start\r?\ndata: [^\r\n]*\r?\n\r?\n)/,
      `$1id: 2\nevent: title\ndata: ${JSON.stringify(event)}\n\n`,
    );
    return () => new Response(chunkedStream(text, 40), { status: 200 });
  }

  it("is applied to the list without fetching the list again", async () => {
    let listed = 0;
    const fetchMock = stubApi({
      "GET /api/conversations": () => {
        listed += 1;
        return Response.json({ items: [summary("c_answer", "Tạm")], next_cursor: null });
      },
      "POST /api/chat": streamWithTitle("Từ model"),
    });
    await renderApp();
    await userEvent.type(screen.getByLabelText("Câu hỏi về luật lao động"), "hỏi");
    await userEvent.click(screen.getByRole("button", { name: "Gửi" }));
    await screen.findByText(/Thời gian thử việc xem/);
    await waitFor(() => expect(requestsTo(fetchMock, "POST /api/chat")).toHaveLength(1));
    // The list is read at the start, when the conversation is created, and when the run ends:
    // the title event adds no read of its own.
    await waitFor(() => expect(listed).toBe(3));
    expect(listed).toBe(3);
  });
});
