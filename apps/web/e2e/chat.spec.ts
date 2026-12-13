import { type Page } from "@playwright/test";
import { expect, test } from "./consent";

const QUESTION_LABEL = "Câu hỏi về luật lao động";

/** On a phone the conversation list is a drawer behind the menu button. */
async function openHistory(page: Page) {
  const menu = page.getByRole("button", { name: "Mở danh sách hội thoại" });
  if (await menu.isVisible()) await menu.click();
}

test("focus on the composer preloads the Markdown renderer", async ({ page }) => {
  await page.goto("/");
  const renderer = page.waitForResponse((response) =>
    response.url().includes("/src/components/MessageMarkdown.tsx") && response.ok(),
  );
  await page.getByLabel(QUESTION_LABEL).focus();
  await renderer;
});

async function ask(page: Page, question: string) {
  await page.goto("/");
  await page.getByLabel(QUESTION_LABEL).fill(question);
  await page.getByRole("button", { name: "Gửi" }).click();
}

test("ask, see the steps, see the citation, open the article and send feedback", async ({
  page,
}) => {
  await ask(page, "mock:answer");

  await expect(page.getByText(/Thời gian thử việc xem/)).toBeVisible();
  await expect(page.getByRole("button", { name: /Đã thực hiện 1 bước/ })).toBeVisible();

  const citation = page.getByRole("button", { name: "Điều 25", exact: true }).first();
  await citation.click();
  const panel = page.getByRole("complementary");
  await expect(panel).toBeVisible();
  await expect(panel.getByRole("heading", { level: 2 })).toHaveText("Điều 25");
  await expect(panel.getByRole("heading", { level: 3 })).toBeVisible();

  // On a phone the panel is a bottom sheet over the chat, so it is closed before rating.
  await panel.getByRole("button", { name: "Đóng panel điều luật" }).click();
  await expect(panel).toBeHidden();
  await expect(citation).toBeFocused();

  await page.getByRole("button", { name: "Câu trả lời hữu ích" }).click();
  await expect(page.getByText(/Đã gửi đánh giá/)).toBeVisible();
});

test("a nested tool call shows under its subagent", async ({ page }) => {
  await ask(page, "mock:tools");
  await page.getByRole("button", { name: /Đã (tra cứu|thực hiện)/ }).click();
  await expect(page.getByText("Đọc Điều 25", { exact: true })).toBeVisible();
});

test("running out of questions shows the message and keeps the typed text", async ({ page }) => {
  await ask(page, "mock:quota");
  await expect(page.getByText("Bạn đã hết lượt hỏi trong hôm nay.")).toBeVisible();
  await expect(page.getByLabel(QUESTION_LABEL)).toHaveValue("mock:quota");
});

test("signing in with the mock account shows the user and the attach button", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText(/Cần đăng nhập để đính kèm/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Đính kèm tệp" })).toBeDisabled();
  await page.getByRole("link", { name: "Đăng nhập với Google" }).first().click();
  await expect(page.getByText("Mock User")).toBeVisible();
  await expect(page.getByRole("button", { name: "Đính kèm tệp" })).toBeEnabled();
  await page.getByRole("button", { name: "Đăng xuất" }).click();
  await expect(page.getByRole("link", { name: "Đăng nhập với Google" }).first()).toBeVisible();
});

test("the legal disclaimer is always visible", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("note")).toHaveText("Đây không phải tư vấn pháp lý.");
});

test("restores a saved feedback after reloading a conversation", async ({ page }) => {
  await ask(page, "mock:answer");
  await page.getByRole("button", { name: "Câu trả lời hữu ích" }).click();
  await expect(page.getByText(/Đã gửi đánh giá/)).toBeVisible();
  await page.reload();
  await openHistory(page);
  await page.getByRole("navigation", { name: "Lịch sử hội thoại" }).getByRole("button", { name: "mock:answer", exact: true }).first().click();
  await expect(page.getByRole("button", { name: "Câu trả lời hữu ích" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByText(/Đã gửi đánh giá/)).toBeVisible();
});

test("a conversation has its own link that survives a reload and the back button", async ({ page }) => {
  await ask(page, "mock:answer");
  await expect(page).toHaveURL(/\/c\/[^/]+$/);
  const link = page.url();
  await page.reload();
  await expect(page.getByText("mock:answer", { exact: true }).first()).toBeVisible();
  await expect(page).toHaveURL(link);

  await page.getByRole("button", { name: "Hội thoại mới" }).first().click();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole("heading", { name: /Xin chào/ })).toBeVisible();
  await page.goBack();
  await expect(page).toHaveURL(link);
  await expect(page.getByText("mock:answer", { exact: true }).first()).toBeVisible();
});

test("does not pull a reader down while a reply streams", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 640 });
  await ask(page, "mock:answer");
  for (let i = 0; i < 3; i++) {
    await expect(page.getByRole("button", { name: "Dừng" })).toBeHidden();
    await page.getByLabel(QUESTION_LABEL).fill("mock:answer");
    await page.getByRole("button", { name: "Gửi" }).click();
  }
  await expect(page.getByRole("button", { name: "Dừng" })).toBeHidden();
  await page.getByLabel(QUESTION_LABEL).fill("mock:long");
  await page.getByRole("button", { name: "Gửi" }).click();
  // The conversation log wraps the element that actually scrolls.
  const scroller = page.getByLabel("Nội dung hội thoại").locator("> div").first();
  await expect.poll(() => scroller.evaluate((element) => element.scrollHeight > element.clientHeight)).toBe(true);
  await scroller.hover();
  await page.mouse.wheel(0, -10000);
  await expect(page.getByRole("button", { name: "Xuống cuối" })).toBeVisible();
  await expect(page.getByText("Đoạn 1.", { exact: false })).toBeAttached({ timeout: 15000 });
  // Still at the top. The reader sits a few px below 0 (9-13 px measured, with or without
  // the avatar); being pulled down by the stream would put this near the bottom, about 1000.
  expect(await scroller.evaluate((element) => element.scrollTop)).toBeLessThan(60);
  await page.getByRole("button", { name: "Xuống cuối" }).click();
  await expect(page.getByRole("button", { name: "Xuống cuối" })).toBeHidden();
  await page.getByRole("button", { name: "Dừng" }).click();
  await expect(page.getByRole("button", { name: "Dừng" })).toBeHidden();
});

test("fits a 360 px screen with reduced motion", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 780 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /mình là Đam/i })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
});

test("streams unfinished Markdown, restored text, citations and plain code safely", async ({ page }) => {
  await page.addInitScript(() => {
    const original = window.fetch.bind(window);
    window.fetch = (input, init) => {
      if (!String(input).endsWith("/api/chat")) return original(input, init);
      const events = [
        { type: "run_start", conversation_id: "c_test" },
        { type: "block_start", id: "b", parent_id: null, block: { type: "text" } },
        { type: "block_delta", id: "b", delta: { type: "text_delta", text: "Căn cứ **Điều" } },
        { type: "block_delta", id: "b", delta: { type: "text_delta", text: " 36** [Điều 36, khoản 2]. Số đã khôi phục: 0912 345 678.\n\n```js\nconst x = 1;\n```\n\n```mermaid\ngraph TD; A-->B\n```\n\n<img src=\"https://invalid.example/x\">" } },
        { type: "block_stop", id: "b" },
        { type: "run_stop" },
      ];
      const encoder = new TextEncoder();
      const stream = new ReadableStream({
        async start(controller) {
          for (const [index, event] of events.entries()) {
            const data = { v: 1, run_id: "r_test", seq: index + 1, ts: "2026-01-01T00:00:00Z", ...event };
            controller.enqueue(encoder.encode(`data: ${JSON.stringify(data)}\n\n`));
            await new Promise((resolve) => setTimeout(resolve, 200));
          }
          controller.close();
        },
      });
      return Promise.resolve(new Response(stream, { headers: { "Content-Type": "text/event-stream" } }));
    };
  });
  await page.goto("/");
  await page.getByLabel(QUESTION_LABEL).fill("Kiểm tra văn bản");
  await page.getByRole("button", { name: "Gửi" }).click();
  const answer = page.locator("[data-slot=answer-text]");
  await expect(answer).toContainText("Căn cứ");
  await expect(answer.locator("[data-streamdown]").first()).toBeAttached();
  await expect(answer).toContainText("Điều 36 · khoản 2");
  await expect(answer).toContainText("0912 345 678");
  await expect(answer).toContainText("const x = 1;");
  await expect(answer).toContainText("graph TD; A-->B");
  await expect(page.getByRole("button", { name: "Dừng" })).toBeHidden();
  await expect(answer).toContainText("graph TD; A-->B");
  await expect(answer.locator("img, script")).toHaveCount(0);
  await expect(answer.getByRole("link", { name: "Điều 36, khoản 2" })).toHaveCount(0);
});

test("files go into the bubble of the message they were sent with, on a narrow screen", async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto("/");
  await page.getByRole("link", { name: "Đăng nhập với Google" }).first().click();
  await expect(page.getByRole("button", { name: "Đính kèm tệp" })).toBeEnabled();

  const picker = page.getByLabel("Chọn tệp PDF hoặc ảnh");
  await picker.setInputFiles("e2e/fixtures/anh.png");
  await expect(page.getByRole("img", { name: "anh.png" })).toBeVisible();
  await picker.setInputFiles("e2e/fixtures/hop-dong-lao-dong-nguyen-van-a-2026-ban-cuoi.pdf");
  await expect(page.getByText("Sẵn sàng")).toHaveCount(2, { timeout: 15000 });

  await page.getByLabel(QUESTION_LABEL).fill("mock:answer");
  await page.getByRole("button", { name: "Gửi" }).click();
  const files = page.getByRole("list", { name: "Tệp đính kèm" });
  await expect(files.getByRole("button", { name: "Xem ảnh anh.png" })).toBeVisible();
  await expect(files.getByRole("link", { name: /hop-dong-lao-dong/ })).toBeVisible();
  await expect(page.getByRole("button", { name: "Bỏ tệp anh.png" })).toHaveCount(0);

  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
  );
  expect(overflow).toBe(false);

  const thumbnail = files.getByRole("button", { name: "Xem ảnh anh.png" });
  await thumbnail.click();
  await expect(page.getByRole("dialog", { name: "anh.png" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(thumbnail).toBeFocused();
});
