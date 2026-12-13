import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { loadEnv } from "vite";
import { defineConfig } from "vitest/config";

// Public address, used for absolute URLs in link-preview tags; set VITE_SITE_URL at build time.
const DEFAULT_SITE_URL = "https://askdam.tooldi.ai";
const srcDirectory = decodeURIComponent(new URL("./src", import.meta.url).pathname);
const disabledRaw = decodeURIComponent(new URL("./src/lib/disabled-raw.ts", import.meta.url).pathname);
const disabledDiagram = decodeURIComponent(new URL("./src/lib/disabled-diagram.ts", import.meta.url).pathname);

export default defineConfig(({ mode }) => {
  const siteUrl = (loadEnv(mode, ".", "VITE_").VITE_SITE_URL || DEFAULT_SITE_URL).replace(/\/+$/, "");
  return {
    plugins: [
      {
        name: "site-url",
        transformIndexHtml: (html: string) => html.replaceAll("%SITE_URL%", siteUrl),
      },
      {
        name: "disable-streamdown-diagram",
        enforce: "pre",
        resolveId(source, importer) {
          if (importer?.includes("/streamdown/dist/") && /^\.\/mermaid-[^/]+\.js$/.test(source)) {
            return disabledDiagram;
          }
        },
      },
      react(),
      tailwindcss(),
    ],
    resolve: { alias: { "rehype-raw": disabledRaw, "@": srcDirectory } },
    server: {
      // In development, forward /api to the FastAPI service; production goes through Caddy.
      proxy: {
        "/api": "http://localhost:8000",
      },
    },
    test: {
      environment: "node",
      include: ["src/**/*.test.{ts,tsx}"],
      setupFiles: ["./vitest.setup.ts"],
    },
  };
});
