import { expect, test } from "@playwright/test";

const CLAUSES = ["1", "2", "3", "4", "5", "6"];

const ANSWER = [
  "Phương án sử dụng lao động [Điều 42, khoản 1, 2].",
  "",
  "- Thay đổi cơ cấu [Điều 42, khoản 3]",
  "- Lý do kinh tế [Điều 42, khoản 4]",
  "",
  "| Việc phải làm | Căn cứ |",
  "| --- | --- |",
  "| Trao đổi với công đoàn | [Điều 42, khoản 5] |",
  "| Trả trợ cấp mất việc làm | [Điều 42, khoản 6] |",
  "",
  "Xem thêm [Điều 99].",
].join("\n");

function cite(article_no: number, clause_no: string | null, unverified?: boolean) {
  return { type: "citation", law_id: "lao-dong-2019", article_no, clause_no, unverified };
}

function replyStream(): string {
  const blocks = [...CLAUSES.map((clause) => cite(42, clause)), cite(99, null, true)];
  const events = [
    { type: "run_start", conversation_id: "c_test" },
    { type: "block_start", id: "t", parent_id: null, block: { type: "text" } },
    { type: "block_delta", id: "t", delta: { type: "text_delta", text: ANSWER } },
    { type: "block_stop", id: "t" },
    ...blocks.flatMap((block, index) => [
      { type: "block_start", id: `c${index}`, parent_id: null, block },
      { type: "block_stop", id: `c${index}` },
    ]),
    { type: "run_stop" },
  ];
  return events
    .map((event, index) => {
      const data = { v: 1, run_id: "r_test", seq: index + 1, ts: "2026-01-01T00:00:00Z", ...event };
      return `data: ${JSON.stringify(data)}\n\n`;
    })
    .join("");
}

test("every citation form is a chip inline, and an unverified one only warns", async ({ page }) => {
  await page.route("**/api/chat", (route) =>
    route.fulfill({ contentType: "text/event-stream", body: replyStream() }),
  );
  await page.goto("/");
  await page.getByLabel("Câu hỏi về luật lao động").fill("Công ty tái cơ cấu thì sao?");
  await page.getByRole("button", { name: "Gửi" }).click();

  const answer = page.locator("[data-slot=answer-text]");
  for (const clause of CLAUSES) {
    await expect(answer.getByRole("button", { name: `Điều 42 · khoản ${clause}` })).toBeVisible();
  }
  await expect(answer).not.toContainText("[Điều");
  await expect(answer.getByTitle("Điều này chưa được tra cứu")).toContainText("Điều 99");
  await expect(page.getByRole("list", { name: "Điều luật được trích dẫn" })).toHaveCount(0);

  const chip = answer.getByRole("button", { name: "Điều 42 · khoản 5" });
  await chip.click();
  const panel = page.getByRole("complementary");
  await expect(panel.getByRole("heading", { level: 2 })).toHaveText("Điều 42 · khoản 5");
  await panel.getByRole("button", { name: "Đóng panel điều luật" }).click();
  await expect(chip).toBeFocused();
});
