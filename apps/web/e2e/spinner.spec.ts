import { type Page } from "@playwright/test";
import { expect, test } from "./consent";

declare global {
  interface Window {
    __push?: (event: object) => void;
  }
}

/** Answers POST /api/chat with a stream the test keeps open, so that a step stays running. */
async function holdChatOpen(page: Page) {
  await page.addInitScript(() => {
    const realFetch = window.fetch.bind(window);
    window.fetch = (input, init) => {
      const url = typeof input === "string" ? input : input instanceof Request ? input.url : String(input);
      if (!url.endsWith("/chat") || init?.method !== "POST") return realFetch(input, init);
      const encoder = new TextEncoder();
      const body = new ReadableStream<Uint8Array>({
        start(controller) {
          window.__push = (event) => {
            const { seq, type } = event as { seq: number; type: string };
            const frame = `id: ${seq}\nevent: ${type}\ndata: ${JSON.stringify(event)}\n\n`;
            controller.enqueue(encoder.encode(frame));
          };
        },
      });
      const headers = { "content-type": "text/event-stream" };
      return Promise.resolve(new Response(body, { status: 200, headers }));
    };
  });
}

async function startRunningStep(page: Page) {
  await holdChatOpen(page);
  await page.goto("/");
  await page.getByLabel("Câu hỏi về luật lao động").fill("Báo trước bao nhiêu ngày?");
  await page.getByRole("button", { name: "Gửi" }).click();
  await page.waitForFunction(() => typeof window.__push === "function");
  const meta = { v: 1, run_id: "r1", ts: "2026-01-01T00:00:00Z" };
  await page.evaluate((m) => {
    window.__push?.({ ...m, seq: 1, type: "run_start" });
    window.__push?.({
      ...m,
      seq: 2,
      type: "block_start",
      id: "b1",
      block: { type: "step", kind: "search_law", label: "Đang tìm: báo trước", status: "running" },
    });
  }, meta);
  await expect(page.getByRole("button", { name: /Đang tìm: báo trước/ })).toBeVisible();
}

test.describe("the step spinner", () => {
  test("turns once a second, linearly, when motion is allowed", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "no-preference" });
    await startRunningStep(page);
    const ring = page.locator("article [data-spinner] svg");
    const style = await ring.evaluate((el) => {
      const computed = getComputedStyle(el);
      return {
        name: computed.animationName,
        duration: computed.animationDuration,
        timing: computed.animationTimingFunction,
        running: el.getAnimations().length,
      };
    });
    expect(style).toEqual({ name: "spin", duration: "1s", timing: "linear", running: 1 });
    const angle = () => ring.evaluate((el) => getComputedStyle(el).transform);
    const first = await angle();
    await page.waitForTimeout(250);
    expect(await angle()).not.toBe(first);
    await expect(page.locator("article [data-spinner-still]")).toBeHidden();
  });

  test("stops turning and shows three still dots when motion is reduced", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await startRunningStep(page);
    await expect(page.locator("article [data-spinner] svg")).toBeHidden();
    const dots = page.locator("article [data-spinner-still]");
    await expect(dots).toBeVisible();
    await expect(dots.locator("span")).toHaveCount(3);
    expect(await dots.evaluate((el) => el.getAnimations({ subtree: true }).length)).toBe(0);
  });
});
