// Imported from Playwright itself: these tests start as a visitor who has not accepted.
import { expect, test, type Page } from "@playwright/test";

const QUESTION_LABEL = "Câu hỏi về luật lao động";

const dialog = (page: Page) => page.getByRole("alertdialog");
const send = (page: Page) => page.getByRole("button", { name: "Gửi" });

async function ask(page: Page) {
  await page.getByLabel(QUESTION_LABEL).fill("mock:answer");
  await send(page).click();
}

test("a visitor who has not accepted cannot send", async ({ page }) => {
  const sent: string[] = [];
  page.on("request", (request) => {
    if (request.method() === "POST" && request.url().endsWith("/api/chat")) sent.push("chat");
  });
  await page.goto("/");
  await expect(dialog(page)).toContainText("DeepSeek (Trung Quốc) và Cloudflare Workers AI");
  const policyLink = dialog(page).getByRole("link", { name: "Chính sách dữ liệu" });
  await expect(policyLink).toHaveAttribute("href", "/data-policy");
  // The page is served by the app itself, so it opens whether or not any repository is public.
  const [policy] = await Promise.all([page.context().waitForEvent("page"), policyLink.click()]);
  await expect(policy.getByRole("heading", { name: "Chính sách dữ liệu", level: 1 })).toBeVisible();
  await expect(policy.getByText("lưu và xử lý tại Trung Quốc")).toBeVisible();
  await expect(policy.getByText(/không phải tư vấn pháp lý/).first()).toBeVisible();
  await policy.close();
  await page.getByRole("button", { name: "Không đồng ý" }).click();

  await page.getByLabel(QUESTION_LABEL).fill("mock:answer");
  await page.getByLabel(QUESTION_LABEL).press("Enter");
  await expect(send(page)).toBeDisabled();
  await expect(page.getByText(/chế độ chỉ xem/)).toBeVisible();
  expect(sent).toEqual([]);

  // The server refuses too, whatever the page does.
  const direct = await page.request.post("/api/chat", { data: { question: "mock:answer" } });
  expect(direct.status()).toBe(403);
  expect((await direct.json()).code).toBe("consent_required");
});

test("after accepting, a question is answered and a reload does not ask again", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Đồng ý", exact: true }).click();
  await expect(dialog(page)).toBeHidden();
  await ask(page);
  await expect(page.getByText(/Thời gian thử việc xem/)).toBeVisible();

  await page.reload();
  await expect(page.getByText("mock:answer", { exact: true }).first()).toBeVisible();
  await expect(dialog(page)).toBeHidden();
});

test("a new notice version asks again, on load and in an open page", async ({ page, context }) => {
  // The mock keeps the accepted version in a cookie, so an older one stands for an older notice.
  const acceptOldVersion = () =>
    context.addCookies([{ name: "mock_consent", value: "2000-01-01", url: page.url() }]);
  await page.goto("/");
  await page.getByRole("button", { name: "Đồng ý", exact: true }).click();
  await expect(dialog(page)).toBeHidden();

  await acceptOldVersion();
  await page.reload();
  await expect(dialog(page)).toBeVisible();
  await page.getByRole("button", { name: "Đồng ý", exact: true }).click();
  await expect(dialog(page)).toBeHidden();

  await acceptOldVersion();
  await ask(page);
  await expect(dialog(page)).toBeVisible();
});
