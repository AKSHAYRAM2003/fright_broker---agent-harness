import { defineConfig, devices } from "@playwright/test";

// Starts its own copy of everything on its own ports, with the free practice agent and an empty data folder.
// First build the site for that copy: HARNESS_API=http://127.0.0.1:8110 npm run build
const API = "http://127.0.0.1:8110";
const WEB = "http://127.0.0.1:3110";
const CI = !!process.env.CI;

export default defineConfig({
  testDir: "./e2e",
  outputDir: "./test-results",
  fullyParallel: true,
  forbidOnly: CI,
  retries: CI ? 1 : 0,
  workers: CI ? 2 : 3,
  timeout: 45_000,
  expect: { timeout: 15_000 }, // the dashboard looks for news every few seconds
  use: { baseURL: WEB, channel: "chrome", trace: "retain-on-failure" },
  projects: [
    { name: "computer", use: { ...devices["Desktop Chrome"], channel: "chrome" }, testIgnore: /phone/ },
    { name: "phone", use: { ...devices["Pixel 7"], channel: "chrome" }, testMatch: /phone/ },
  ],
  webServer: [
    { command: 'cd ../.. && uv run python -m harness.api --practice --port 8110 --data "$(mktemp -d)"', url: `${API}/api/health`, reuseExistingServer: false },
    { command: "node_modules/.bin/next start -H 127.0.0.1 -p 3110", url: `${WEB}/login`, reuseExistingServer: false },
  ],
});
