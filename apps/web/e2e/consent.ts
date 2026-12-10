import { test as base, type Page } from "@playwright/test";

export { expect } from "@playwright/test";

/** Accepts the current notice through the API, with the page's own cookies. */
export async function acceptNotice(page: Page): Promise<void> {
  const me = await (await page.request.get("/api/me")).json();
  const reply = await page.request.post("/api/consent", {
    data: { notice_version: me.consent.notice.version },
  });
  if (!reply.ok()) throw new Error(`consent was refused: ${reply.status()}`);
}

/** For tests that are not about consent: each starts as a visitor who accepted. */
export const test = base.extend<{ accepted: void }>({
  accepted: [
    async ({ page }, use) => {
      await acceptNotice(page);
      await use();
    },
    { auto: true },
  ],
});
