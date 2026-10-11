import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  outputDir: "/tmp/book-study-playwright-results",
  use: {
    browserName: "chromium",
    channel: "chrome",
    viewport: { width: 1440, height: 900 },
  },
  projects: [
    {
      name: "study-flows",
      testIgnore: "**/brand-theme.spec.ts",
      use: { baseURL: "http://127.0.0.1:8766" },
    },
    {
      name: "brand-theme",
      testMatch: "**/brand-theme.spec.ts",
      use: { baseURL: "http://127.0.0.1:8767" },
    },
  ],
  webServer: [
    {
      command: "../.venv/bin/python tests/test_server.py",
      url: "http://127.0.0.1:8766/api/health",
      reuseExistingServer: false,
      timeout: 60000,
    },
    {
      command: "../.venv/bin/python tests/test_server.py",
      env: { BOOK_STUDY_TEST_PORT: "8767" },
      url: "http://127.0.0.1:8767/api/health",
      reuseExistingServer: false,
      timeout: 60000,
    },
  ],
});
