import { expect, test } from "./consent";

const EXPECTED_TITLE = "Hỏi Đam | Hỏi đáp Bộ luật Lao động có trích dẫn";
const OG_IMAGE_URL = "https://askdam.tooldi.ai/og-image.png";

test("page head carries the title, description and icons, and each file is served", async ({
  page,
  request,
}) => {
  await page.goto("/");
  await expect(page).toHaveTitle(EXPECTED_TITLE);
  await expect(page.locator("html")).toHaveAttribute("lang", "vi");

  const description = page.locator('meta[name="description"]');
  await expect(description).toHaveAttribute("content", /Bộ luật Lao động 2019/);
  await expect(page.locator('meta[property="og:image"]')).toHaveAttribute("content", OG_IMAGE_URL);
  await expect(page.locator('meta[property="og:locale"]')).toHaveAttribute("content", "vi_VN");
  await expect(page.locator('meta[name="twitter:card"]')).toHaveAttribute(
    "content",
    "summary_large_image",
  );

  const linked = await page
    .locator('link[rel~="icon"], link[rel="apple-touch-icon"], link[rel="manifest"]')
    .evaluateAll((links) => links.map((link) => link.getAttribute("href") ?? ""));
  expect(linked).toEqual(
    expect.arrayContaining(["/favicon.svg", "/favicon.ico", "/apple-touch-icon.png", "/site.webmanifest"]),
  );
  // The preview image is an absolute URL on the public domain; its file is served by this origin.
  for (const path of [...linked, "/icon-192.png", "/icon-512.png", "/og-image.png"]) {
    const reply = await request.get(path);
    expect(reply.status(), path).toBe(200);
  }
});

test("web manifest names the app and lists the 192 and 512 icons", async ({ request }) => {
  const manifest: unknown = await (await request.get("/site.webmanifest")).json();
  expect(manifest).toMatchObject({
    name: "Hỏi Đam",
    display: "standalone",
    icons: [
      { src: "/icon-192.png", sizes: "192x192" },
      { src: "/icon-512.png", sizes: "512x512" },
    ],
  });
});
