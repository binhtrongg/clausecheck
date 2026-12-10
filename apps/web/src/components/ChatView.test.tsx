// @vitest-environment jsdom
import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderApp } from "../testSupport/renderApp";
import {
  chatStream,
  jsonResponse,
  requestsTo,
  stubApi,
  type Routes,
} from "../testSupport/mockApi";
import { fixtureText } from "../testSupport/fixtures";

async function ask(question: string, routes: Routes) {
  const fetchMock = stubApi(routes);
  await renderApp();
  await userEvent.type(screen.getByLabelText("Câu hỏi về luật lao động"), question);
  await userEvent.click(screen.getByRole("button", { name: "Gửi" }));
  return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

describe("chat", () => {
  it("shows steps, the streamed answer and a citation, and opens the article panel", async () => {
    await ask("Thử việc bao lâu?", { "POST /api/chat": chatStream("answer") });
    await waitFor(() => expect(screen.getByText(/Thời gian thử việc xem/)).toBeVisible());
    expect(screen.getByText("Thử việc bao lâu?")).toBeVisible();
    expect(screen.getByText("Đã thực hiện 1 bước")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Điều 25" }));
    expect(await screen.findByText("Điều 25. Thử việc")).toBeVisible();
    expect(screen.getByRole("complementary")).toBeVisible();
  });

  it("keeps focus on the citation when the reply ends after the panel closed", async () => {
    // Everything but the last event arrives; the test decides when the stream ends.
    const text = fixtureText("answer");
    const cut = text.lastIndexOf("data:");
    const encoder = new TextEncoder();
    let finish = () => {};
    const body = new ReadableStream({
      start(controller) {
        controller.enqueue(encoder.encode(text.slice(0, cut)));
        finish = () => {
          controller.enqueue(encoder.encode(text.slice(cut)));
          controller.close();
        };
      },
    });
    await ask("Thử việc bao lâu?", { "POST /api/chat": () => new Response(body) });
    await userEvent.click(await screen.findByRole("button", { name: "Điều 25" }));
    await userEvent.click(screen.getByRole("button", { name: "Đóng panel điều luật" }));
    expect(screen.getByRole("button", { name: "Điều 25" })).toHaveFocus();

    await act(async () => finish());

    expect(await screen.findByText("Đã trả lời xong.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Điều 25" })).toHaveFocus();
  });

  it("sends the conversation id on the next question", async () => {
    const fetchMock = await ask("một", { "POST /api/chat": chatStream("answer") });
    await screen.findByText(/Thời gian thử việc xem/);
    await userEvent.type(screen.getByLabelText("Câu hỏi về luật lao động"), "hai");
    await userEvent.click(screen.getByRole("button", { name: "Gửi" }));
    await vi.waitFor(() => expect(requestsTo(fetchMock, "POST /api/chat")).toHaveLength(2));
    const body = requestsTo(fetchMock, "POST /api/chat")[1][1]?.body;
    expect(JSON.parse(String(body))).toMatchObject({
      question: "hai",
      conversation_id: "c_answer",
    });
  });

  it("updates the remaining questions from quota_update", async () => {
    await ask("hỏi", { "POST /api/chat": chatStream("answer") });
    expect(await screen.findByText("Còn 19 lượt hỏi hôm nay")).toBeVisible();
  });
});

describe("failures", () => {
  it("quota: server message, local reset time, unsaved note, draft restored", async () => {
    await ask("câu của tôi", { "POST /api/chat": chatStream("quota") });
    expect(await screen.findByText("Bạn đã hết lượt hỏi trong hôm nay.")).toBeVisible();
    expect(screen.getByText(/đặt lại lúc \d\d:\d\d/)).toBeVisible();
    expect(screen.getByText(/chưa được lưu vào lịch sử/)).toBeVisible();
    expect(screen.getByLabelText("Câu hỏi về luật lao động")).toHaveValue("câu của tôi");
  });

  it("guard block keeps the Vietnamese message and restores the draft", async () => {
    await ask("nội dung xấu", { "POST /api/chat": chatStream("blocked") });
    expect(await screen.findByText(/bị từ chối vì có nội dung không được phép/)).toBeVisible();
    expect(screen.getByLabelText("Câu hỏi về luật lao động")).toHaveValue("nội dung xấu");
  });

  it("budget exceeded offers no retry", async () => {
    await ask("hỏi", { "POST /api/chat": chatStream("budget") });
    expect(await screen.findByText(/hạn mức chi phí/)).toBeVisible();
    expect(screen.queryByRole("button", { name: "Thử lại" })).not.toBeInTheDocument();
  });

  it("upstream error after text keeps the text, marks it partial and offers a retry", async () => {
    await ask("hỏi", { "POST /api/chat": chatStream("upstream") });
    expect(await screen.findByText(/Dịch vụ xử lý đang gặp sự cố/)).toBeVisible();
    await waitFor(() => expect(screen.getByText(/Đây là câu trả lời giả/)).toBeVisible());
    expect(screen.getByText("Câu trả lời bị gián đoạn giữa chừng.")).toBeVisible();

    const answered = chatStream("answer");
    stubApi({ "POST /api/chat": answered });
    await userEvent.click(screen.getByRole("button", { name: "Thử lại" }));
    await waitFor(() => expect(screen.getByText(/Thời gian thử việc xem/)).toBeVisible());
    expect(screen.getAllByText("hỏi")).toHaveLength(1);
  });

  it("429 shows the wait time from Retry-After and restores the draft", async () => {
    const limited = jsonResponse({ code: "rate_limited", request_id: "r" }, 429, {
      "Retry-After": "30",
    });
    await ask("hỏi", { "POST /api/chat": limited });
    expect(await screen.findByRole("alert")).toHaveTextContent("sau 30 giây");
    expect(screen.getByLabelText("Câu hỏi về luật lao động")).toHaveValue("hỏi");
  });

  it("409 conversation_busy is explained", async () => {
    const busy = jsonResponse({ code: "conversation_busy", request_id: "r" }, 409);
    await ask("hỏi", { "POST /api/chat": busy });
    expect(await screen.findByText(/đang xử lý một câu hỏi khác/)).toBeVisible();
  });

  it("401 invites the guest to sign in", async () => {
    const unauthorized = jsonResponse({ code: "unauthorized", request_id: "r" }, 401);
    await ask("hỏi", { "POST /api/chat": unauthorized });
    const [turnLogin] = await screen.findAllByRole("link", { name: "Đăng nhập với Google" });
    expect(turnLogin).toHaveAttribute("href", "/api/auth/google/login");
  });

  it("403 shows a generic refusal", async () => {
    const forbidden = jsonResponse({ code: "forbidden", request_id: "r" }, 403);
    await ask("hỏi", { "POST /api/chat": forbidden });
    expect(await screen.findByText(/Yêu cầu bị từ chối/)).toBeVisible();
  });

  it("an unknown error code gets the generic sentence", async () => {
    await ask("hỏi", { "POST /api/chat": jsonResponse({ code: "teapot" }, 418) });
    expect(await screen.findByText("Đã có lỗi xảy ra. Vui lòng thử lại.")).toBeVisible();
  });
});
