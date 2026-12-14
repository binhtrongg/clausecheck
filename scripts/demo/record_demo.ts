/**
 * Records one guest session on the deployed app as a .webm, plus marks.json with the
 * time of each phase so make_gif.sh can fast-forward the wait. Costs one real question.
 *
 *   node scripts/demo/record_demo.ts            (Node >= 22.18, run from the repo root)
 *
 * Env: DEMO_URL (default https://askdam.tooldi.ai), DEMO_OUT_DIR (default
 * $TMPDIR/clausecheck-demo, kept outside git), DEMO_WEB_DIR (where @playwright/test is
 * installed, default apps/web).
 */
import { mkdirSync, readdirSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import path from "node:path";
import type { Page } from "@playwright/test";

const BASE_URL = process.env.DEMO_URL ?? "https://askdam.tooldi.ai";
const OUT_DIR = process.env.DEMO_OUT_DIR ?? path.join(tmpdir(), "clausecheck-demo");
const WEB_DIR = path.resolve(process.env.DEMO_WEB_DIR ?? "apps/web");

const VIEWPORT = { width: 1280, height: 720 };
const QUESTION =
  "Tôi làm 5 năm 3 tháng, lương 10 triệu, công ty cho nghỉ vì cắt giảm việc. " +
  "Tôi được trợ cấp bao nhiêu?";
const TYPING_DELAY_MS = 35;
const ANSWER_TIMEOUT_MS = 60_000;
const CONSENT_PAUSE_MS = 1_500;
const FINAL_PAUSE_MS = 2_000;

function loadPlaywright(): typeof import("@playwright/test") {
  // Resolved from the web app so the script needs no install of its own.
  return createRequire(path.join(WEB_DIR, "package.json"))("@playwright/test");
}

async function scrollToCitations(page: Page): Promise<void> {
  const list = page.getByRole("list", { name: "Điều luật được trích dẫn" });
  const chips = page.locator("[data-slot=answer-text]").getByRole("button", { name: /^Điều \d+/ });
  const target = (await list.count()) > 0 ? list.first() : chips.last();
  // Smooth, so the viewer follows the scroll instead of seeing a jump.
  await target.evaluate((element) =>
    element.scrollIntoView({ behavior: "smooth", block: "center" }),
  );
  await page.waitForTimeout(1_000);
}

async function main(): Promise<void> {
  const { chromium } = loadPlaywright();
  rmSync(OUT_DIR, { recursive: true, force: true });
  mkdirSync(OUT_DIR, { recursive: true });

  const browser = await chromium.launch();
  // A fresh context is a fresh guest: no cookies, no stored consent.
  const context = await browser.newContext({
    viewport: VIEWPORT,
    baseURL: BASE_URL,
    recordVideo: { dir: OUT_DIR, size: VIEWPORT },
  });
  const page = await context.newPage();
  const startedAt = Date.now();
  const marks: Record<string, number> = {};
  const mark = (name: string): void => {
    marks[name] = (Date.now() - startedAt) / 1000;
  };

  try {
    await page.goto("/");
    const dialog = page.getByRole("alertdialog");
    await dialog.waitFor({ state: "visible" });
    mark("consent_shown");
    await page.waitForTimeout(CONSENT_PAUSE_MS);
    await dialog.getByRole("button", { name: "Đồng ý", exact: true }).click();
    await dialog.waitFor({ state: "hidden" });
    mark("consent_accepted");

    const composer = page.getByLabel("Câu hỏi về luật lao động");
    await composer.click();
    mark("typing_start");
    await composer.pressSequentially(QUESTION, { delay: TYPING_DELAY_MS });
    mark("typing_end");
    await page.getByRole("button", { name: "Gửi" }).click();
    mark("submitted");

    await page
      .locator("[data-slot=answer-text]")
      .first()
      .waitFor({ state: "visible", timeout: ANSWER_TIMEOUT_MS });
    mark("first_text");
    // The rating bar only appears once the run has ended.
    await page
      .getByRole("group", { name: "Đánh giá câu trả lời" })
      .waitFor({ state: "visible", timeout: ANSWER_TIMEOUT_MS });
    mark("answer_done");

    await scrollToCitations(page);
    mark("scrolled");
    await page.waitForTimeout(FINAL_PAUSE_MS);
    mark("end");
  } finally {
    await context.close();
    await browser.close();
  }

  const video = readdirSync(OUT_DIR).find((name) => name.endsWith(".webm"));
  if (video === undefined) throw new Error("Playwright wrote no video");
  renameSync(path.join(OUT_DIR, video), path.join(OUT_DIR, "demo.webm"));
  writeFileSync(path.join(OUT_DIR, "marks.json"), JSON.stringify(marks, null, 2));
  console.log(`Recorded ${path.join(OUT_DIR, "demo.webm")}`);
}

main().catch((error: unknown) => {
  console.error("Recording failed; not retrying (each run costs a real question):", error);
  process.exit(1);
});
