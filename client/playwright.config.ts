// Browser tests (story E01-001). Playwright runs them against the built client and the real server.
// Run with  pnpm --filter @franca/client e2e
// In the pipeline, the browsers are run in Playwright's container (.github/workflows/ci.yml). For local runs, Playwright's
// Chromium, Firefox and WebKit are installed by scripts/setup. On a computer that has Chromium elsewhere, put its path
// in FRANCA_CHROMIUM. The Firefox and WebKit projects are then left out of local runs, and the pipeline runs them.
import { defineConfig, devices } from "@playwright/test";

declare const process: { env: Record<string, string | undefined> };

const chromium = process.env.FRANCA_CHROMIUM;
// The media tests (story E04-004) are run in Firefox and WebKit as well, because audio and video are fetched and sought
// differently in the three engines. The other tests use Chromium's virtual passkeys and are run in Chromium alone.
const mediaEngines = [
  { name: "firefox", use: { ...devices["Desktop Firefox"] }, testMatch: "media.spec.ts" },
  { name: "webkit", use: { ...devices["Desktop Safari"] }, testMatch: "media.spec.ts" },
];

export default defineConfig({
  testDir: "e2e",
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    // localhost and not 127.0.0.1: passkeys belong to a host name, and browsers do not allow an IP address there.
    baseURL: "http://localhost:4173",
    trace: "retain-on-failure",
  },
  projects: [
    // The path in FRANCA_CHROMIUM is for Chromium, so it is given to this project and not to the other two.
    { name: "chromium", use: { ...devices["Desktop Chrome"], launchOptions: chromium ? { executablePath: chromium } : {} } },
    ...(chromium && !process.env.CI ? [] : mediaEngines),
  ],
  webServer: [
    {
      // A new database and media store for each run, in the server folder (both are ignored by Git).
      command:
        "cd ../server && rm -rf e2e.db e2e-media && export PYTHONPATH=src FRANCA_DATABASE_PATH=e2e.db FRANCA_MEDIA_PATH=e2e-media FRANCA_PUBLIC_URL=http://localhost:4173 FRANCA_OWNER_EMAIL=owner@example.org && uv run python -m franca.platform.migrate && uv run uvicorn franca.api:create_app --factory --host 127.0.0.1 --port 8000",
      url: "http://127.0.0.1:8000/api/v1/health",
      reuseExistingServer: !process.env.CI,
    },
    {
      command: "pnpm build && pnpm exec vite preview --host 127.0.0.1 --port 4173 --strictPort",
      url: "http://127.0.0.1:4173",
      reuseExistingServer: !process.env.CI,
    },
    {
      // React Aria components that the client's screens do not use yet, under the same security headers
      // (e2e/pages/vite.config.ts).
      command:
        "pnpm exec vite build --config e2e/pages/vite.config.ts && pnpm exec vite preview --config e2e/pages/vite.config.ts --host 127.0.0.1 --port 4174 --strictPort",
      url: "http://127.0.0.1:4174",
      reuseExistingServer: !process.env.CI,
    },
  ],
});
