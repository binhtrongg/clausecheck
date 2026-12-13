// @vitest-environment jsdom
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryHistory } from "@tanstack/react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Conversation, Document } from "../api/types";
import {
  chatStream,
  jsonResponse,
  requestsTo,
  stubApi,
  USER,
  type Routes,
} from "../testSupport/mockApi";
import { renderApp } from "../testSupport/renderApp";

const readyDocument = (name: string): Document => ({
  doc_id: `d-${name}`, filename: name, status: "ready", pages: 1, pages_done: 1,
  error_code: null, expires_at: "t",
});

const uploadRoute: Routes = {
  "POST /api/upload": (init) => {
    const file = (init?.body as FormData).get("file") as File;
    return Response.json(readyDocument(file.name), { status: 202 });
  },
};

const IMAGE = new File(["i".repeat(2048)], "anh.png", { type: "image/png" });
const PDF = new File(["p".repeat(1536)], "hop-dong.pdf", { type: "application/pdf" });

let revoke: ReturnType<typeof vi.spyOn>;
let lastView: Awaited<ReturnType<typeof renderApp>>;

beforeEach(() => {
  vi.spyOn(URL, "createObjectURL").mockImplementation((file) => `blob:${(file as File).name}`);
  revoke = vi.spyOn(URL, "revokeObjectURL");
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

async function start(routes: Routes = {}) {
  stubApi({ "GET /api/me": jsonResponse(USER), ...uploadRoute, ...routes });
  const view = await renderApp();
  lastView = view;
  return await screen.findByLabelText("Chọn tệp PDF hoặc ảnh");
}

async function attach(picker: HTMLElement, ...files: File[]) {
  for (const file of files) {
    await userEvent.upload(picker, file);
    await screen.findAllByText("Sẵn sàng");
  }
}

const sendQuestion = async (text: string) => {
  await userEvent.type(screen.getByLabelText("Câu hỏi về luật lao động"), text);
  await userEvent.click(screen.getByRole("button", { name: "Gửi" }));
};

describe("attachments in the composer", () => {
  it("shows an image as a thumbnail and a PDF as a name with its size", async () => {
    const picker = await start();
    await attach(picker, IMAGE, PDF);
    expect(screen.getByRole("img", { name: "anh.png" })).toHaveAttribute("src", "blob:anh.png");
    expect(screen.getByText("hop-dong.pdf")).toBeVisible();
    expect(screen.getByText("1,5 KB")).toBeVisible();
  });

  it("removes a file with a labelled button and revokes its URL", async () => {
    const picker = await start();
    await attach(picker, IMAGE);
    await userEvent.click(screen.getByRole("button", { name: "Bỏ tệp anh.png" }));
    expect(screen.queryByRole("img", { name: "anh.png" })).not.toBeInTheDocument();
    expect(revoke).toHaveBeenCalledWith("blob:anh.png");
  });
});

describe("attachments in the sent message", () => {
  it("moves an image and a PDF into the bubble of the message they were sent with", async () => {
    const picker = await start({ "POST /api/chat": chatStream("answer") });
    await attach(picker, IMAGE, PDF);
    await sendQuestion("hỏi");
    await screen.findByText(/Thời gian thử việc xem/);
    const turn = screen.getByText("hỏi").closest("article") as HTMLElement;
    const files = within(turn).getByRole("list", { name: "Tệp đính kèm" });
    expect(within(files).getByRole("button", { name: "Xem ảnh anh.png" })).toBeVisible();
    expect(within(files).getByRole("link", { name: /hop-dong\.pdf/ })).toBeVisible();
    // The composer is empty again, and the sent files' URLs are still alive.
    expect(screen.queryByRole("button", { name: "Bỏ tệp anh.png" })).not.toBeInTheDocument();
    expect(revoke).not.toHaveBeenCalled();
  });

  it("keeps the files on the message when a failed send is tried again", async () => {
    const picker = await start({ "POST /api/chat": chatStream("upstream") });
    await attach(picker, IMAGE, PDF);
    await sendQuestion("hỏi");
    const retryButton = await screen.findByRole("button", { name: "Thử lại" });
    stubApi({ "GET /api/me": jsonResponse(USER), "POST /api/chat": chatStream("answer") });
    await userEvent.click(retryButton);
    await screen.findByText(/Thời gian thử việc xem/);
    expect(screen.getAllByText("hỏi")).toHaveLength(1);
    const files = screen.getByRole("list", { name: "Tệp đính kèm" });
    expect(within(files).getAllByRole("listitem")).toHaveLength(2);
    expect(revoke).not.toHaveBeenCalled();
  });

  it("revokes the URLs when the conversation is left", async () => {
    const picker = await start({ "POST /api/chat": chatStream("answer") });
    await attach(picker, IMAGE);
    await sendQuestion("hỏi");
    await screen.findByText(/Thời gian thử việc xem/);
    await userEvent.click(screen.getAllByRole("button", { name: /Hội thoại mới/ })[0]);
    await waitFor(() => expect(revoke).toHaveBeenCalledWith("blob:anh.png"));
  });

  it("revokes the URLs when the page unmounts", async () => {
    const picker = await start({ "POST /api/chat": chatStream("answer") });
    await attach(picker, PDF);
    await sendQuestion("hỏi");
    await screen.findByText(/Thời gian thử việc xem/);
    lastView.unmount();
    expect(revoke).toHaveBeenCalledWith("blob:hop-dong.pdf");
  });
});

describe("a stored conversation", () => {
  const STORED: Conversation = {
    id: "c1", title: "t", preview: "t", running: false,
    created_at: "t", updated_at: "t", expires_at: "t",
    messages: [
      {
        id: "m1", role: "user", content: "Hợp đồng này ổn không?", run_id: "r0",
        status: "complete", created_at: "t", feedback: null, citations: [],
        attachments: [
          { id: "d1", name: "hop-dong.pdf", kind: "pdf", size_bytes: 1536, status: "available" },
          { id: "d2", name: "cu.png", kind: "image", size_bytes: 2048, status: "expired" },
          { id: "d3", name: null, kind: null, size_bytes: null, status: "expired" },
        ],
      },
      {
        id: "m2", role: "assistant", content: "Trả lời.", run_id: "r0",
        status: "complete", created_at: "t", feedback: null, citations: [], attachments: [],
      },
    ],
  };

  it("shows each stored file by its state and fetches nothing about them", async () => {
    const fetchMock = stubApi({
      "GET /api/me": jsonResponse(USER),
      "GET /api/conversations/c1": jsonResponse(STORED),
    });
    const history = createMemoryHistory({ initialEntries: ["/c/c1"] });
    await renderApp({ history });
    expect(await screen.findByText("Hợp đồng này ổn không?")).toBeVisible();
    const files = screen.getByRole("list", { name: "Tệp đính kèm" });
    const [available, expired, unknown] = within(files).getAllByRole("listitem");
    expect(within(available).getByText("hop-dong.pdf")).toBeVisible();
    expect(within(available).getByText("1,5 KB")).toBeVisible();
    expect(within(available).queryByText("file không còn lưu")).not.toBeInTheDocument();
    expect(within(expired).getByText("file không còn lưu")).toBeVisible();
    expect(within(unknown).getByText("Tệp đính kèm")).toBeVisible();
    // The answer has none: one list on the page, and no request for a file.
    expect(screen.getAllByRole("list", { name: "Tệp đính kèm" })).toHaveLength(1);
    expect(requestsTo(fetchMock, "GET /api/docs")).toHaveLength(0);
  });
});
