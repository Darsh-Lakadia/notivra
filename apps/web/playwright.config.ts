import { defineConfig, devices } from "@playwright/test";

const isCI = Boolean(process.env.CI);
const allBrowsers = Boolean(process.env.E2E_ALL_BROWSERS);
const MOBILE = /mobile\.spec\.ts/;

// The stack must already be running: `pnpm dev` at the repository root.
export default defineConfig({
  testDir: "./tests/e2e",
  // The dev server compiles each page on its first visit.
  timeout: 120_000,
  expect: { timeout: 20_000 },
  fullyParallel: true,
  // One dev server compiles for all of them. With more, pages take longer than the timeout.
  workers: 3,
  forbidOnly: isCI,
  retries: isCI ? 1 : 0,
  // "list" shows the measured times in the log.
  reporter: isCI ? [["list"], ["github"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3000",
    trace: "retain-on-failure",
  },
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] }, testIgnore: MOBILE },
    // Phones get their own tests: the rest assume a desktop with the sidebar beside the page.
    { name: "mobile-chrome", use: { ...devices["Pixel 7"] }, testMatch: MOBILE },
    // Every night (see .github/workflows/browsers.yml), or with E2E_ALL_BROWSERS=1.
    ...(allBrowsers
      ? [
          { name: "firefox", use: { ...devices["Desktop Firefox"] }, testIgnore: MOBILE },
          { name: "webkit", use: { ...devices["Desktop Safari"] }, testIgnore: MOBILE },
          { name: "mobile-safari", use: { ...devices["iPhone 15"] }, testMatch: MOBILE },
        ]
      : []),
  ],
});
