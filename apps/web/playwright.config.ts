import { defineConfig, devices } from "@playwright/test";

const isCI = Boolean(process.env.CI);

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
  reporter: isCI ? [["github"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3000",
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
