// @vitest-environment jsdom
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ChatProvider } from "../chat/ChatProvider";
import { chunkedStream, fixtureText, type FixtureName } from "../testSupport/fixtures";
import { ChatView } from "./ChatView";

const ARTICLE = {
  article_no: 25,
  chapter: "Chương III",
  section: null,
  law_id: "lao-dong-2019",
  title: "Điều 25. Thử việc",
  text: "",
  clauses: [{ clause_no: "1", text: "Nội dung.", points: [] }],
};

function stubServer(scenario: FixtureName) {
  const fetchMock = vi.fn((...args: Parameters<typeof fetch>) =>
    Promise.resolve(
      String(args[0]).startsWith("/api/chat")
        ? new Response(chunkedStream(fixtureText(scenario), 40), { status: 200 })
        : Response.json(ARTICLE),
    ),
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

async function type(question: string) {
  await userEvent.type(screen.getByLabelText("Câu hỏi về luật lao động"), question);
  await userEvent.click(screen.getByRole("button", { name: "Gửi" }));
}

async function ask(question: string) {
  render(
    <ChatProvider>
      <ChatView />
    </ChatProvider>,
  );
  await type(question);
}

afterEach(() => vi.unstubAllGlobals());

describe("ChatView", () => {
  it("shows steps, the streamed answer and a citation, and opens the article panel", async () => {
    stubServer("answer");
    await ask("Thử việc bao lâu?");
    expect(await screen.findByText(/Thời gian thử việc xem/)).toBeVisible();
    expect(screen.getByText("Thử việc bao lâu?")).toBeVisible();
    expect(screen.getByText("Các bước đã thực hiện (1)")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "[Điều 25]" }));
    expect(await screen.findByText("Điều 25. Thử việc")).toBeVisible();
    expect(screen.getByRole("complementary")).toBeVisible();
  });

  it("sends the conversation id on the next question", async () => {
    const fetchMock = stubServer("answer");
    await ask("một");
    await screen.findByText(/Thời gian thử việc xem/);
    await type("hai");
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    expect(JSON.parse(String(fetchMock.mock.calls[1][1]?.body))).toEqual({
      question: "hai",
      conversation_id: "c_answer",
    });
  });

  it("shows the server's Vietnamese message when the run fails", async () => {
    stubServer("quota");
    await ask("hỏi");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Bạn đã hết lượt hỏi trong hôm nay.",
    );
    expect(screen.getByText(/chưa được lưu vào lịch sử/)).toBeVisible();
  });

  it("shows the wait time from Retry-After on a 429", async () => {
    const limited = Response.json(
      { code: "rate_limited", request_id: "r" },
      { status: 429, headers: { "Retry-After": "30" } },
    );
    vi.stubGlobal("fetch", () => Promise.resolve(limited));
    await ask("hỏi");
    expect(await screen.findByRole("alert")).toHaveTextContent("sau 30 giây");
  });
});
