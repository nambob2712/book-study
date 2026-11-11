// Read-only reader audit on an isolated test server (temporary data, fake models). Chrome only.
// Usage: node reader-audit.mjs <repo-root> <out-dir>
import { spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createRequire } from "node:module";

const root = process.argv[2], out = process.argv[3];
mkdirSync(out, { recursive: true });
const require = createRequire(join(root, "frontend", "package.json"));
const { chromium } = require("@playwright/test");
const port = 8801, base = "http://127.0.0.1:" + port, temp = mkdtempSync(join(tmpdir(), "reader-audit-"));
const env = { ...process.env, BOOK_STUDY_TEST_PORT: String(port), TMPDIR: temp };
delete env.ANTHROPIC_API_KEY; delete env.OPENAI_API_KEY;
const server = spawn(join(root, ".venv", "bin", "python"), ["tests/test_server.py"], { cwd: join(root, "frontend"), env, stdio: "ignore" });
const result = {};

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

// Typography of the visible prose blocks: font size, line height, and characters per line.
const typography = () => {
  const measure = (el) => {
    const cs = getComputedStyle(el);
    const probe = document.createElement("span");
    probe.style.cssText = `position:absolute;visibility:hidden;white-space:nowrap;font:${cs.font};letter-spacing:${cs.letterSpacing}`;
    probe.textContent = "Tóm tắt chương này nói về cách một hệ thống sản xuất được mô phỏng trong nhà máy ";
    document.body.appendChild(probe);
    const perChar = probe.getBoundingClientRect().width / probe.textContent.length;
    probe.remove();
    const width = el.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
    return { sel: el.className.toString().split(" ")[0] || el.tagName.toLowerCase(), fontPx: parseFloat(cs.fontSize),
      lineHeight: +(parseFloat(cs.lineHeight) / parseFloat(cs.fontSize)).toFixed(2), widthPx: Math.round(width), charsPerLine: Math.round(width / perChar) };
  };
  const pick = ["body", ".message-content", ".message-body", ".chat-message p", ".chapter-body p", ".overview-section p", ".study-section-heading p", ".book-card p", ".practice-row", ".notes-row p"];
  const seen = [];
  for (const sel of pick) { const el = [...document.querySelectorAll(sel)].find((e) => e.getClientRects().length && (e.innerText || "").trim().length > 20); if (el) seen.push({ query: sel, ...measure(el) }); }
  return seen;
};

const layout = () => {
  const q = (s) => document.querySelector(s);
  const rect = (s) => { const e = q(s); if (!e) return null; const r = e.getBoundingClientRect(); return { x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height) }; };
  return { vw: innerWidth, vh: innerHeight, overflowX: document.documentElement.scrollWidth - innerWidth,
    header: rect(".workspace-header"), toolbar: rect(".reader-toolbar"), pdfPage: rect(".reader-document .react-pdf__Page"),
    study: rect(".workspace-study"), tabs: rect(".tab-list"),
    pdfPageBg: q(".reader-document canvas") ? "canvas" : null, stageBg: q(".reader-stage") ? getComputedStyle(q(".reader-stage")).backgroundColor : null };
};

try {
  for (let i = 0; i < 150; i++) { try { if ((await (await fetch(base + "/api/health")).json()).status === "ok") break; } catch {} await new Promise((r) => setTimeout(r, 200)); }
  const browser = await chromium.launch({ channel: "chrome" });
  const shot = async (page, name) => { await page.waitForTimeout(700); await page.screenshot({ path: join(out, name + ".png") }); };

  // Empty library and import error (before any book exists).
  {
    const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    await page.goto(base + "/"); await page.waitForTimeout(800); await shot(page, "01-empty-library");
    result.emptyLibrary = await page.locator("main").innerText();
    await page.locator('input[type="file"]').setInputFiles({ name: "broken.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.4 not really a pdf") });
    await page.waitForTimeout(2500); await shot(page, "02-import-error");
    result.importError = await page.locator('[role="dialog"]').innerText().catch(() => "(no dialog)");
    await page.close();
  }

  const id = await addBook("/test-fixture.pdf", "reader-audit-book");
  const longId = await addBook("/test-fixture-300.pdf", "reader-audit-300");
  await fetch(base + "/api/books/" + id + "/reader", { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ last_page: 2 }) });

  for (const scheme of ["light", "dark"]) {
    const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: scheme })).newPage();
    await page.goto(base + "/"); await page.waitForTimeout(800);
    if (scheme === "dark") await shot(page, "03-library-dark");
    if (scheme === "light") { await shot(page, "03-library"); result.libraryText = (await page.locator(".book-card").first().innerText()).replace(/\n/g, " | "); }
    await page.goto(base + "/#/book/" + id); await page.waitForTimeout(2500);
    await shot(page, `04-reader-${scheme}`);
    result[`layout1440_${scheme}`] = await page.evaluate(layout);
    if (scheme === "dark") {
      await page.getByRole("tab", { name: "Chương", exact: true }).click(); await page.waitForTimeout(800);
      await shot(page, "06-chapter-dark");
      await page.getByRole("button", { name: "Tùy chọn sách" }).click(); await page.getByRole("menuitem", { name: "Cài đặt" }).click(); await page.waitForTimeout(800);
      await page.locator("details.settings-advanced > summary").click(); await page.waitForTimeout(300);
      await shot(page, "08-settings-dark");
      await page.keyboard.press("Escape");
    }
    // Chat answer for prose measurement.
    if (scheme === "light") {
      const compose = page.getByRole("textbox").last();
      await compose.fill("Chương này nói về điều gì?"); await compose.press("Enter");
      await page.waitForTimeout(4000); await shot(page, "05-reader-chat-answer");
      result.typographyChat = await page.evaluate(typography);
      await page.getByRole("tab", { name: "Chương", exact: true }).click(); await page.waitForTimeout(800);
      const head = page.locator(".chapter-heading").first(); if (await head.getAttribute("aria-expanded") !== "true") await head.click();
      await page.waitForTimeout(600); await shot(page, "06-chapter");
      result.typographyChapter = await page.evaluate(typography);
      await page.getByRole("tab", { name: "Ghi chú" }).click(); await page.waitForTimeout(600); await shot(page, "07-notes");
      result.notesText = (await page.locator(".workspace-study").innerText()).slice(0, 400);
      await page.getByRole("tab", { name: "Luyện tập" }).click(); await page.waitForTimeout(800); await shot(page, "07-practice");
      await page.getByRole("button", { name: "Tùy chọn sách" }).click(); await page.getByRole("menuitem", { name: "Cài đặt" }).click(); await page.waitForTimeout(800); await shot(page, "08-settings");
      await page.keyboard.press("Escape");
      // Zoom range and keyboard.
      result.zoom = await page.evaluate(() => [...document.querySelectorAll(".reader-toolbar button")].map((b) => b.getAttribute("aria-label") || b.innerText).filter(Boolean));
      const stage = page.locator(".reader-stage"); await stage.focus();
      for (const key of ["ArrowRight", "Space", "ArrowDown", "Meta+f", "Meta+o", "Meta+Backslash"]) {
        const before = await page.evaluate(() => ({ page: document.querySelector(".reader-page-input")?.value, scroll: document.querySelector(".reader-stage")?.scrollTop, active: document.activeElement?.className?.toString().slice(0, 30) }));
        await page.keyboard.press(key); await page.waitForTimeout(400);
        const after = await page.evaluate(() => ({ page: document.querySelector(".reader-page-input")?.value, scroll: document.querySelector(".reader-stage")?.scrollTop, active: document.activeElement?.className?.toString().slice(0, 30), dialogs: document.querySelectorAll('[role=dialog]').length }));
        (result.keys ??= []).push({ key, before, after });
      }
      result.focusVisibleRule = await page.evaluate(() => { stage: { const el = document.querySelector(".reader-stage"); el.focus(); return getComputedStyle(el).outlineStyle + " " + getComputedStyle(el).outlineWidth; } });
    }
    await page.close();
  }

  // Narrow window (700 px), 200 % zoom equivalent (720 × 450 CSS px), reduced motion.
  for (const [name, viewport] of [["700", { width: 700, height: 800 }], ["zoom200", { width: 720, height: 450 }]]) {
    const page = await (await browser.newContext({ viewport, reducedMotion: "reduce" })).newPage();
    await page.goto(base + "/#/book/" + id); await page.waitForTimeout(2500);
    await shot(page, `09-reader-${name}`);
    result[`layout_${name}`] = await page.evaluate(layout);
    result[`chromeShare_${name}`] = await page.evaluate(() => { const p = document.querySelector(".reader-document .react-pdf__Page"); return p ? Math.round(p.getBoundingClientRect().y) : null; });
    if (name === "700") {
      result.reducedMotionAnimation = await page.evaluate(() => { const d = document.createElement("div"); d.className = "annotation-flash"; document.body.appendChild(d); const v = getComputedStyle(d).animationDuration + " " + getComputedStyle(d).animationName; d.remove(); return v; });
    }
    await page.close();
  }

  // Long book: page jump time and DOM size.
  {
    const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    await page.goto(base + "/#/book/" + longId); await page.waitForTimeout(3000);
    const input = page.locator(".reader-page-input");
    const t0 = Date.now(); await input.fill("250"); await input.press("Enter");
    await page.waitForFunction(() => document.querySelector(".reader-stage")?.getAttribute("aria-label")?.includes("250/"), null, { timeout: 15000 });
    result.longBook = { jumpMs: Date.now() - t0, pdfPagesInDom: await page.locator(".reader-document .react-pdf__Page").count(), outline: await page.getByRole("button", { name: /Mục lục/ }).count() };
    await shot(page, "10-reader-300-pages");
    await page.close();
  }
  await browser.close();
} finally { server.kill("SIGTERM"); }
writeFileSync(join(out, "reader-audit.json"), JSON.stringify(result, null, 1));
console.log(JSON.stringify(result, null, 1));
