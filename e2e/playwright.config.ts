import { defineConfig, devices } from "@playwright/test";

/**
 * AT-DEMO-01 runs against a stack that is already up — nothing is started
 * from here. `make test-e2e` brings up the disposable fake-LLM stack on
 * E2E_FRONTEND_PORT (default 4173, infra/docker-compose.test.yml); setting
 * E2E_BASE_URL points the specs at any other running stack instead (the specs
 * RESET its data through POST /dev/reset - synthetic data only, never pilot).
 */
const baseURL = process.env.E2E_BASE_URL ?? "http://localhost:4173";
// Browsers download from cdn.playwright.dev, which answers 403 "not available
// in your location" in some regions. E2E_BROWSER_CHANNEL=chrome (or msedge)
// drives an installed browser instead — CI keeps the downloaded Chromium.
const channel = process.env.E2E_BROWSER_CHANNEL || undefined;

export default defineConfig({
  testDir: "./tests",
  // One serial story over shared server state (tests/at-demo-01.spec.ts).
  fullyParallel: false,
  workers: 1,
  forbidOnly: !!process.env.CI,
  // No retries: a rerun starts from the seeded state anyway, and a retry that
  // passes would hide a real regression in the demo path.
  retries: 0,
  timeout: 60_000,
  expect: { timeout: 15_000 },
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], channel } }],
});
