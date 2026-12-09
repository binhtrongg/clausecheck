// @vitest-environment jsdom
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderApp } from "../testSupport/renderApp";
import type { Document } from "../api/types";
import { chatStream, jsonResponse, requestsTo, stubApi, USER } from "../testSupport/mockApi";

const DOC: Document = {
  doc_id: "d1", filename: "hd.pdf", status: "pending", pages: 2, pages_done: 0,
  error_code: null, expires_at: "t",
};

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("attachments", () => {
  it("asks a guest to sign in instead of offering the picker", async () => {
    stubApi({});
    await renderApp();
    expect(await screen.findByText(/Cần đăng nhập để đính kèm/)).toBeVisible();
    expect(screen.queryByLabelText("Chọn tệp PDF hoặc ảnh")).not.toBeInTheDocument();
  });

  it("reminds a signed-in user to mask sensitive data", async () => {
    stubApi({ "GET /api/me": jsonResponse(USER) });
    await renderApp();
    expect(await screen.findByText(/Hãy che thông tin nhạy cảm/)).toBeVisible();
  });

  it("uploads, waits for ready, then sends the document id with the question", async () => {
    let polls = 0;
    const fetchMock = stubApi({
      "GET /api/me": jsonResponse(USER),
      "POST /api/upload": jsonResponse(DOC, 202),
      "GET /api/docs/d1": () =>
        Response.json({ ...DOC, status: ++polls < 2 ? "pending" : "ready", pages_done: 2 }),
      "POST /api/chat": chatStream("answer"),
    });
    await renderApp();
    const picker = await screen.findByLabelText("Chọn tệp PDF hoặc ảnh");
    await userEvent.upload(picker, new File(["x"], "hd.pdf", { type: "application/pdf" }));
    const question = screen.getByLabelText("Câu hỏi về luật lao động");
    await userEvent.type(question, "hợp đồng này ổn không?");
    expect(await screen.findByText("Sẵn sàng", {}, { timeout: 6000 })).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Gửi" }));
    await screen.findByText(/Thời gian thử việc xem/);
    const body = requestsTo(fetchMock, "POST /api/chat")[0][1]?.body;
    expect(JSON.parse(String(body))).toMatchObject({ document_ids: ["d1"] });
  }, 10000);

  it("blocks sending while a file is still processing", async () => {
    stubApi({
      "GET /api/me": jsonResponse(USER),
      "POST /api/upload": jsonResponse(DOC, 202),
      "GET /api/docs/d1": jsonResponse(DOC),
    });
    await renderApp();
    const picker = await screen.findByLabelText("Chọn tệp PDF hoặc ảnh");
    await userEvent.upload(picker, new File(["x"], "hd.pdf", { type: "application/pdf" }));
    await userEvent.type(screen.getByLabelText("Câu hỏi về luật lao động"), "hỏi");
    expect(screen.getByRole("button", { name: "Gửi" })).toBeDisabled();
  });

  it("shows why a document failed", async () => {
    stubApi({
      "GET /api/me": jsonResponse(USER),
      "POST /api/upload": jsonResponse({ ...DOC, status: "failed", error_code: "ocr_failed" }, 202),
    });
    await renderApp();
    const picker = await screen.findByLabelText("Chọn tệp PDF hoặc ảnh");
    await userEvent.upload(picker, new File(["x"], "hd.pdf", { type: "application/pdf" }));
    expect(await screen.findByText(/Không đọc được chữ trong tệp/)).toBeVisible();
  });

  it("explains an upload rejected with 413", async () => {
    stubApi({
      "GET /api/me": jsonResponse(USER),
      "POST /api/upload": jsonResponse({ code: "payload_too_large", request_id: "r" }, 413),
    });
    await renderApp();
    const picker = await screen.findByLabelText("Chọn tệp PDF hoặc ảnh");
    await userEvent.upload(picker, new File(["x"], "to.pdf", { type: "application/pdf" }));
    expect(await screen.findByText("Tệp quá lớn.")).toBeVisible();
  });

  it("explains 409 document_not_ready from chat", async () => {
    stubApi({
      "GET /api/me": jsonResponse(USER),
      "POST /api/chat": jsonResponse({ code: "document_not_ready", request_id: "r" }, 409),
    });
    await renderApp();
    await userEvent.type(await screen.findByLabelText("Câu hỏi về luật lao động"), "hỏi");
    await userEvent.click(screen.getByRole("button", { name: "Gửi" }));
    expect(await screen.findByText(/chưa xử lý xong/)).toBeVisible();
  });
});
