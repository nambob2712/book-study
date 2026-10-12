import { defineConfig } from "@playwright/test";

// Runs this lane's reader-save tests against the server and frontend build of the main checkout.
export default defineConfig({
  testDir: "./tests",
  testMatch: "**/reader-save.spec.ts",
  outputDir: "/tmp/book-study-playwright-negative-control",
  workers: 1,
  use: { browserName: "chromium", channel: "chrome", viewport: { width: 1440, height: 900 }, baseURL: "http://127.0.0.1:8766" },
  webServer: [{
    command: "/Users/nambob/Projects/portfolio/03-book-study-assistant/.venv/bin/python tests/test_server.py",
    cwd: "/Users/nambob/Projects/portfolio/03-book-study-assistant/frontend",
    url: "http://127.0.0.1:8766/api/health",
    reuseExistingServer: false,
    timeout: 60000,
  }],
});
