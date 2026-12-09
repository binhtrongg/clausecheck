import { defineConfig, devices } from "@playwright/test";

const WEB_PORT = 5173;
const API_PORT = 8000;

// reuseExistingServer lets you keep servers you started by hand (see README).
// End-to-end tests run against the contract's mock server; no real API or keys are used.
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  reporter: "list",
  use: { baseURL: `http://localhost:${WEB_PORT}`, trace: "retain-on-failure" },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    { name: "mobile", use: { ...devices["Pixel 5"] } },
  ],
  webServer: [
    {
      command: `uv run uvicorn contract.mock.app:app --port ${API_PORT}`,
      cwd: "../api",
      url: `http://localhost:${API_PORT}/api/me`,
      reuseExistingServer: true,
    },
    {
      command: `pnpm dev --port ${WEB_PORT} --strictPort`,
      url: `http://localhost:${WEB_PORT}`,
      reuseExistingServer: true,
    },
  ],
});
