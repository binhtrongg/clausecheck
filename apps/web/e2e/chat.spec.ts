import { expect, test, type Page } from "@playwright/test";

const QUESTION_LABEL = "Câu hỏi về luật lao động";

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
  await expect(page.getByText(/Các bước đã thực hiện/)).toBeVisible();

  await page.getByRole("button", { name: "[Điều 25]" }).click();
  const panel = page.getByRole("complementary");
  await expect(panel).toBeVisible();
  await expect(panel.getByRole("heading", { level: 2 })).toHaveText("Điều 25");
  await expect(panel.getByRole("heading", { level: 3 })).toBeVisible();

  // On a phone the panel is a bottom sheet over the chat, so it is closed before rating.
  await panel.getByRole("button", { name: "Đóng panel điều luật" }).click();
  await expect(panel).toBeHidden();

  await page.getByRole("button", { name: "Câu trả lời hữu ích" }).click();
  await expect(page.getByText(/Đã gửi đánh giá/)).toBeVisible();
});

test("a nested tool call shows under its subagent", async ({ page }) => {
  await ask(page, "mock:tools");
  await page.getByText(/Các bước đã thực hiện/).click();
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
  await page.getByRole("banner").getByRole("link", { name: "Đăng nhập với Google" }).click();
  await expect(page.getByText("Mock User")).toBeVisible();
  await expect(page.getByRole("button", { name: /Đính kèm PDF hoặc ảnh/ })).toBeVisible();
  await page.getByRole("button", { name: "Đăng xuất" }).click();
  await expect(
    page.getByRole("banner").getByRole("link", { name: "Đăng nhập với Google" }),
  ).toBeVisible();
});

test("the legal disclaimer is always visible", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("note")).toHaveText("Đây không phải tư vấn pháp lý.");
});
