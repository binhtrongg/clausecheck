// @vitest-environment jsdom
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderApp } from "../testSupport/renderApp";
import { FeedbackBar } from "./FeedbackBar";
import { chatStream, jsonResponse, noContent, requestsTo, stubApi } from "../testSupport/mockApi";

async function answered(feedback: ReturnType<typeof jsonResponse>) {
  const fetchMock = stubApi({
    "POST /api/chat": chatStream("answer"),
    "POST /api/feedback": feedback,
  });
  await renderApp();
  await userEvent.type(screen.getByLabelText("Câu hỏi về luật lao động"), "hỏi");
  await userEvent.click(screen.getByRole("button", { name: "Gửi" }));
  await screen.findByRole("group", { name: "Đánh giá câu trả lời" });
  return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

describe("feedback", () => {
  it("shows the restored rating as already sent", () => {
    render(<FeedbackBar runId="saved" initialFeedback="down" />);
    expect(screen.getByRole("button", { name: "Câu trả lời chưa tốt" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText(/Đã gửi đánh giá/)).toBeVisible();
  });
  it("sends thumbs-up with the run id and a note", async () => {
    const fetchMock = await answered(noContent);
    await userEvent.type(screen.getByLabelText("Ghi chú (không bắt buộc)"), "rất rõ");
    await userEvent.click(screen.getByRole("button", { name: "Câu trả lời hữu ích" }));
    expect(await screen.findByText(/Đã gửi đánh giá/)).toBeVisible();
    const body = requestsTo(fetchMock, "POST /api/feedback")[0][1]?.body;
    expect(JSON.parse(String(body))).toEqual({ run_id: "r_answer", value: "up", note: "rất rõ" });
  });

  it("caps the note at 500 characters", async () => {
    await answered(noContent);
    expect(screen.getByLabelText("Ghi chú (không bắt buộc)")).toHaveAttribute("maxlength", "500");
  });

  it("shows an error when the rating is refused", async () => {
    await answered(jsonResponse({ code: "forbidden", request_id: "r" }, 403));
    await userEvent.click(screen.getByRole("button", { name: "Câu trả lời chưa tốt" }));
    expect(await screen.findByText(/Yêu cầu bị từ chối/)).toBeVisible();
  });

  it("offers no rating for a turn the server did not store", async () => {
    stubApi({ "POST /api/chat": chatStream("quota") });
    await renderApp();
    await userEvent.type(screen.getByLabelText("Câu hỏi về luật lao động"), "hỏi");
    await userEvent.click(screen.getByRole("button", { name: "Gửi" }));
    await screen.findByText(/chưa được lưu/);
    expect(screen.queryByRole("group", { name: "Đánh giá câu trả lời" })).not.toBeInTheDocument();
  });
});
