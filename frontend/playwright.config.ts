import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  outputDir: "/tmp/book-study-playwright-results",
  workers: 1,
  use: {
    browserName: "chromium",
    channel: process.env.CI ? undefined : "chrome",
    viewport: { width: 1440, height: 900 },
  },
  projects: [
    {
      name: "book-flow",
      testMatch: "**/book-flow.spec.ts",
      use: { baseURL: "http://127.0.0.1:8766" },
    },
    {
      name: "study-flows",
      testIgnore: ["**/book-flow.spec.ts", "**/brand-theme.spec.ts"],
      dependencies: ["book-flow"],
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
