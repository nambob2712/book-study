// Read-only visual check of phase 3 on an isolated test server (port 8802). Chrome only.
import { spawn } from "node:child_process";
import { mkdirSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createRequire } from "node:module";

const root = process.argv[2], out = process.argv[3];
mkdirSync(out, { recursive: true });
const require = createRequire(join(root, "frontend", "package.json"));
const { chromium } = require("@playwright/test");
const port = 8802, base = "http://127.0.0.1:" + port, temp = mkdtempSync(join(tmpdir(), "phase3-visual-"));
const env = { ...process.env, BOOK_STUDY_TEST_PORT: String(port), TMPDIR: temp };
delete env.ANTHROPIC_API_KEY; delete env.OPENAI_API_KEY;
const server = spawn(join(root, ".venv", "bin", "python"), ["tests/test_server.py"], { cwd: join(root, "frontend"), env, stdio: "ignore" });

async function addBook(path, name) {
  const bytes = Buffer.from(await (await fetch(base + path)).arrayBuffer());
  const pdf = Buffer.concat([bytes, Buffer.from("\n%" + name + "\n")]);
  const form = new FormData();
  form.append("file", new Blob([pdf], { type: "application/pdf" }), name + ".pdf");
  const prepared = await (await fetch(base + "/api/books/prepare", { method: "POST", body: form })).json();
  const created = await (await fetch(base + "/api/books", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token: prepared.token, included_pages: prepared.included_pages, ingest_model: "fake-a" }) })).json();
  for (let i = 0; i < 240; i++) {
    const b = await (await fetch(base + "/api/books/" + created.id)).json();
    if (b.status === "ready" || b.status === "completed") return created.id;
    await new Promise((r) => setTimeout(r, 500));
  }
  return created.id;
}

try {
  for (let i = 0; i < 150; i++) { try { if ((await (await fetch(base + "/api/health")).json()).status === "ok") break; } catch {} await new Promise((r) => setTimeout(r, 200)); }
  const id = await addBook("/test-fixture-300.pdf", "phase3-visual");
  await fetch(base + "/api/books/" + id + "/reader", { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ last_page: 150 }) });
  const browser = await chromium.launch({ channel: "chrome" });
  const desk = await (await browser.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  const errors = [];
  desk.on("pageerror", (e) => errors.push("pageerror " + e.message.slice(0, 200)));
  desk.on("console", (m) => { if (m.type() === "error") errors.push("console " + m.text().slice(0, 200)); });
  await desk.goto(base + "/#/book/" + id);
  try { await desk.locator(".reader-toolbar").waitFor({ timeout: 90000 }); }
  catch (e) { await desk.screenshot({ path: join(out, "debug-fail.png") }); console.log("BODY " + (await desk.locator("body").innerText()).slice(0, 600)); console.log("ERRORS " + JSON.stringify(errors.slice(0, 5))); throw e; }
  await desk.waitForTimeout(1500);
  await desk.screenshot({ path: join(out, "01-normal-1440.png") });
  await desk.getByRole("button", { name: "Chế độ đọc" }).click();
  await desk.waitForTimeout(1200);
  await desk.screenshot({ path: join(out, "02-reading-1440.png") });
  const reading = await desk.evaluate(() => ({
    pageY: Math.round(document.querySelector(".reader-document .react-pdf__Page")?.getBoundingClientRect().y ?? -1),
    ribbonTicks: document.querySelectorAll(".reader-ribbon button").length,
    fill: document.querySelector(".reader-ribbon-fill")?.style.width,
  }));
  console.log("READING_1440 " + JSON.stringify(reading));
  const phone = await (await browser.newContext({ viewport: { width: 375, height: 812 } })).newPage();
  await phone.goto(base + "/#/book/" + id);
  await phone.locator(".reader-toolbar").waitFor({ timeout: 90000 });
  await phone.waitForTimeout(1200);
  if (await phone.getByRole("button", { name: "Chế độ đọc" }).getAttribute("aria-pressed") !== "true") await phone.getByRole("button", { name: "Chế độ đọc" }).click();
  await phone.waitForTimeout(800);
  const back = await phone.getByRole("button", { name: "← Thư viện" }).boundingBox();
  console.log("BACK_375 " + JSON.stringify(back));
  const toolbar = await phone.evaluate(() => {
    const bar = document.querySelector(".reader-toolbar");
    return { barScrollW: bar.scrollWidth, barClientW: bar.clientWidth, docOverflow: document.documentElement.scrollWidth - innerWidth };
  });
  console.log("TOOLBAR_375 " + JSON.stringify(toolbar));
  await phone.screenshot({ path: join(out, "06-reading-toolbar-375.png") });
  await browser.close();
} finally { server.kill("SIGTERM"); }
