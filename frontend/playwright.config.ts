
import { defineConfig } from "@playwright/test";

// Set PLAYWRIGHT_BASE_URL to run against a site that's already up.
const baseURL = process.env.PLAYWRIGHT_BASE_URL;
const PORT = 3100;

const desktop = { viewport: { width: 1440, height: 900 } };

const mobile = {
  viewport: { width: 390, height: 844 },
  isMobile: true,
  hasTouch: true,
  deviceScaleFactor: 3,
};

export default defineConfig({
  testDir: "./tests",
  testMatch: "**/*.spec.ts",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  workers: process.env.CI ? 2 : undefined,

  reporter: process.env.CI
    ? [["github"], ["html", { open: "never" }]]
    : "list",

  use: {
    baseURL: baseURL ?? `http://127.0.0.1:${PORT}`,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },

  projects: [
    {
      name: "desktop",
      use: { browserName: "chromium", ...desktop },
    },
    {
      name: "mobile",
      use: { browserName: "chromium", ...mobile },
    },
  ],

  webServer: baseURL
    ? undefined
    : {
        command: process.env.CI
          ? "npm run build && node scripts/playwright-standalone.mjs"
          : `npm run dev -- -p ${PORT}`,

        url: `http://127.0.0.1:${PORT}`,

        env: {
          PLAYWRIGHT_TEST: "1",
          PORT: String(PORT),
          HOSTNAME: "127.0.0.1",
        },

        reuseExistingServer: !process.env.CI,
        timeout: 180_000,
      },
});
