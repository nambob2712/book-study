// Usage: node page-turn-probe.mjs <repo-root>
// Starts the repo's isolated test server, opens the fixture book in Chrome, turns one page and reports
// whether the PDF document element survived and how many times the PDF was requested.
import { spawn } from "node:child_process";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createRequire } from "node:module";

const root = process.argv[2];
const require = createRequire(join(root, "frontend", "package.json"));
const { chromium } = require("@playwright/test");
const port = 8791;
const base = "http://127.0.0.1:" + port;
const temp = mkdtempSync(join(tmpdir(), "page-turn-probe-"));
const env = { ...process.env, BOOK_STUDY_TEST_PORT: String(port), TMPDIR: temp };
delete env.ANTHROPIC_API_KEY; delete env.OPENAI_API_KEY;
const server = spawn(join(root, ".venv", "bin", "python"), ["tests/test_server.py"], { cwd: join(root, "frontend"), env, stdio: "ignore" });

async function waitHealthy() {
  for (let i = 0; i < 150; i++) {
    try { if ((await (await fetch(base + "/api/health")).json()).status === "ok") return; } catch { /* not up yet */ }
    await new Promise((r) => setTimeout(r, 200));
  }
  throw new Error("server not healthy");
}

try {
  await waitHealthy();
  const pdf = Buffer.from(await (await fetch(base + "/test-fixture.pdf")).arrayBuffer());
  const form = new FormData();
  form.append("file", new Blob([pdf], { type: "application/pdf" }), "page-turn.pdf");
  const prepared = await (await fetch(base + "/api/books/prepare", { method: "POST", body: form })).json();
  const created = await (await fetch(base + "/api/books", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token: prepared.token, included_pages: prepared.included_pages, ingest_model: "fake-a" }) })).json();
  await fetch(base + "/api/books/" + created.id + "/reader", { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ last_page: 1 }) });

  const browser = await chromium.launch({ channel: "chrome" });
  const page = await browser.newPage();
  let pdfRequests = 0;
  page.on("request", (request) => { if (new URL(request.url()).pathname.endsWith("/pdf")) pdfRequests += 1; });
  await page.goto(base + "/#/book/" + created.id);
  await page.locator(".reader-document .react-pdf__Page__textContent").filter({ hasText: "Cover" }).waitFor();
  const churn = await page.evaluate(() => new Promise((resolve) => { let n = 0; const target = document.querySelector(".reader-document"); const o = new MutationObserver((records) => { n += records.length; }); o.observe(target, { childList: true, subtree: true }); setTimeout(() => { o.disconnect(); resolve({ domMutationRecordsIn3s: n, spansNow: document.querySelectorAll(".reader-document .react-pdf__Page__textContent span").length }); }, 3000); })); console.log("IDLE:", JSON.stringify(churn)); const before = pdfRequests;
  await page.evaluate(() => { window.__documentNode = document.querySelector(".reader-document"); });
  await page.getByRole("button", { name: "Trang sau" }).click();
  await page.locator(".reader-document .react-pdf__Page__textContent").filter({ hasText: "Chapter One" }).waitFor();
  const sameNode = await page.evaluate(() => document.querySelector(".reader-document") === window.__documentNode);
  console.log(JSON.stringify({ documentElementSurvivedPageTurn: sameNode, pdfRequestsBeforeTurn: before, pdfRequestsAfterTurn: pdfRequests }));
  await browser.close();
} finally {
  server.kill("SIGTERM");
}
