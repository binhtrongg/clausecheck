/* global document, getComputedStyle */
// Run with the local Vite and mock API servers running. Restores the palette after capture.
import { chromium } from "@playwright/test";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import console from "node:console";

const here = dirname(fileURLToPath(import.meta.url));
const tokensPath = join(here, "../src/design-tokens.css");
const out = join(here, "screenshots/pr2");
const original = await readFile(tokensPath, "utf8");
const palette = original.replace(/#[\da-f]{6}\b/gi, (hex) => `#${[1, 3, 5].map((i) => ((parseInt(hex.slice(i, i + 2), 16) + 51) % 256).toString(16).padStart(2, "0")).join("")}`);
const oldColors = [...new Set([...original.matchAll(/#[\da-f]{6}\b/gi)].map(([hex]) => hex.toLowerCase()))];
await mkdir(out, { recursive: true });
const browser = await chromium.launch();
try {
  for (const [paletteName, css] of [["original", original], ["test", palette]]) {
    await writeFile(tokensPath, css);
    for (const [sizeName, viewport] of [["desktop", { width: 1440, height: 900 }], ["mobile", { width: 360, height: 780 }]]) {
      for (const theme of ["light", "dark"]) {
        for (const state of ["empty", "stream", "citation", "error", "quota"]) {
          const context = await browser.newContext({ viewport, colorScheme: theme, reducedMotion: "reduce" });
          const page = await context.newPage();
          await page.route("**/api/me", (route) => route.fulfill({ json: { kind: "guest", name: null, email: null, quota: { questions_remaining: 5, uploads_remaining: 0 } } }));
          await page.route("**/api/conversations*", (route) => route.fulfill({ json: { items: [], next_cursor: null } }));
          if (state !== "empty") {
            const scenario = { stream: "mock:long", citation: "mock:answer", error: "mock:upstream", quota: "mock:quota" }[state];
            await page.route("**/api/chat", (route) => {
              const request = route.request();
              const body = { ...request.postDataJSON(), question: scenario };
              return route.continue({ postData: JSON.stringify(body) });
            });
          }
          await page.goto("http://127.0.0.1:5173/");
          await page.getByRole("heading", { name: /tôi là Đam/i }).waitFor();
          const block = theme === "dark" ? css.match(/\.dark\s*\{([^}]*)\}/s)[1] : css.match(/:root\s*\{([^}]*)\}/s)[1];
          const expectedBackground = block.match(/--background:\s*(#[\da-f]{6})/i)[1].toLowerCase();
          await page.waitForFunction((expected) => getComputedStyle(document.documentElement).getPropertyValue("--background").trim().toLowerCase() === expected, expectedBackground);
          if (state !== "empty") {
            await page.getByLabel("Câu hỏi về luật lao động").fill("Thời gian thử việc tối đa là bao lâu?");
            await page.getByRole("button", { name: "Gửi" }).click();
            if (state === "stream") await page.locator(".timeline").waitFor();
            if (state === "citation") await page.locator(".citation-chip").first().waitFor();
            if (state === "error") await page.getByText(/Dịch vụ xử lý đang gặp sự cố/).waitFor();
            if (state === "quota") await page.locator(".turn-warning").waitFor();
          }
          await page.screenshot({ path: join(out, `${paletteName}-${sizeName}-${theme}-${state}.png`), fullPage: true });
          if (paletteName === "test") {
            const retained = await page.evaluate((hexes) => {
              const colors = new Set(hexes.map((hex) => `rgb(${parseInt(hex.slice(1, 3), 16)}, ${parseInt(hex.slice(3, 5), 16)}, ${parseInt(hex.slice(5, 7), 16)})`));
              const properties = ["color", "backgroundColor", "borderTopColor", "borderRightColor", "borderBottomColor", "borderLeftColor"];
              return [...document.querySelectorAll("body *")].flatMap((element) => {
                const style = getComputedStyle(element);
                return properties.filter((property) => colors.has(style[property])).map((property) => `${element.tagName}.${element.className}:${property}=${style[property]}`);
              });
            }, oldColors);
            if (retained.length) throw new Error(`${sizeName}/${theme}/${state}: old token colors remain: ${retained.slice(0, 8).join(", ")}`);
          }
          console.log(`${paletteName} ${sizeName} ${theme} ${state}`);
          await context.close();
        }
      }
    }
  }
} finally {
  await writeFile(tokensPath, original);
  await browser.close();
}
