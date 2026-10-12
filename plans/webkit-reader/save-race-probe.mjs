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
  const log = [];
  page.on("request", (r) => { if (r.method() === "PATCH") log.push("sent " + r.postData()); });
  page.on("requestfinished", (r) => { if (r.method() === "PATCH") log.push("done " + r.postData()); });
  page.on("requestfailed", (r) => { if (r.method() === "PATCH") log.push("FAILED " + r.postData() + " " + (r.failure()?.errorText || "")); });
  await page.goto(base + "/#/book/" + created.id);
  await page.locator(".reader-document .react-pdf__Page__textContent").filter({ hasText: "Cover" }).waitFor();
  let lost = 0; const samples = [];
  for (let i = 0; i < 10; i++) {
    log.length = 0;
    await page.getByLabel("Trang PDF").fill("3");
    await page.getByLabel("Trang PDF").press("Enter");
    await page.waitForFunction(() => document.querySelector("#reader-page-input")?.value === "3");
    await page.getByRole("button", { name: "Trang trước" }).click();
    await page.waitForFunction(() => document.querySelector("#reader-page-input")?.value === "2");
    await page.reload();
    await page.locator(".reader-document .react-pdf__Page__textContent span").first().waitFor();
    const saved = (await (await fetch(base + "/api/books/" + created.id)).json()).last_page;
    if (saved !== 2) lost += 1;
    samples.push(saved + " [" + log.join(", ") + "]");
  }
  console.log(JSON.stringify({ lostSavesOf10: lost }));
  console.log(samples.slice(0, 4).join("\n"));
  await browser.close();
} finally {
  server.kill("SIGTERM");
}
