import { resolve } from "node:path";
import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";
import { screenshotDirectory } from "./screenshot-directory";

async function openFromBookMenu(page: Page, name: string): Promise<void> {
  await page.getByRole("button", { name: /Tùy chọn sách|Book options/ }).click();
  await page.getByRole("menuitem", { name }).click();
}

test.skip(process.env.BOOK_STUDY_CAPTURE_V7 !== "1", "Run only when capturing thesis evidence.");

const settingsOnly = process.env.BOOK_STUDY_CAPTURE_SETTINGS_ONLY === "1";

async function addEvidenceLabel(page: Page, syntheticCitation = false): Promise<void> {
  await page.evaluate((hasSyntheticCitation) => {
    document.getElementById("capture-fake-provider")?.remove();
    const label = document.createElement("div");
    label.id = "capture-fake-provider";
    label.textContent = "FakeProvider · " + (hasSyntheticCitation ? "Injected synthetic citation · " : "UI demonstration · ")
      + "Think Python, 2nd Edition · Allen B. Downey · CC BY-NC 3.0";
    Object.assign(label.style, {
      position: "fixed", top: hasSyntheticCitation ? "310px" : "auto",
      bottom: hasSyntheticCitation ? "auto" : "8px", right: "8px", zIndex: "10000",
      background: "#fff", color: "#17202a", border: "1px solid #39424c",
      padding: "6px 9px", font: "12px -apple-system, BlinkMacSystemFont, sans-serif",
    });
    document.body.append(label);
  }, syntheticCitation);
}

test("capture English FakeProvider screens on Think Python", async ({ page, request }, testInfo) => {
  test.setTimeout(240_000);
  const output = screenshotDirectory(testInfo, "../../plans/book-study-mvp/screenshots/");
  const settings = await (await request.get("/api/settings")).json() as {
    default_ingest_model: string; default_chat_model: string;
  };
  expect((await request.patch("/api/settings", { data: {
    default_ingest_model: "claude-haiku-5-5", default_chat_model: "claude-haiku-5-5",
    app_language: "en",
  } })).ok()).toBeTruthy();
  const fixture = await request.get("/test-eval-book.pdf");
  expect(fixture.ok()).toBeTruthy();
  const pdf = await fixture.body();

  await page.goto("/");
  await page.locator('input[type="file"]').setInputFiles({
    name: "Think Python, 2nd Edition.pdf", mimeType: "application/pdf", buffer: pdf,
  });
  const dialog = page.getByRole("dialog", { name: "Add PDF book" });
  await expect(dialog).toBeVisible();
  await dialog.locator(".range-fields input[type=number]").first().fill("23");
  await dialog.locator(".range-fields input[type=number]").nth(1).fill("232");
  await expect(dialog.getByRole("button", { name: "Start reading" })).toBeEnabled({ timeout: 30_000 });
  await dialog.getByRole("button", { name: "Start reading" }).click();
  await expect(page.getByRole("heading", { name: "Think Python, 2nd Edition" })).toBeVisible({ timeout: 30_000 });
  const bookId = decodeURIComponent(new URL(page.url()).hash.slice("#/book/".length));
  await page.getByRole("button", { name: "← Library" }).click();
  await expect.poll(async () => {
    const book = await (await request.get("/api/books/" + bookId)).json() as { status: string };
    return book.status;
  }, { timeout: 180_000, intervals: [1000, 2000, 3000] }).toBe("ready");
  await page.reload();
  await expect(page.locator(".book-card").filter({ hasText: "Think Python" })).toContainText("Ready");
  await addEvidenceLabel(page);
  if (!settingsOnly) await page.screenshot({ path: resolve(output, "v7-en-library-fake-provider.png"), fullPage: true });

  await page.locator(".book-card").filter({ hasText: "Think Python" }).getByRole("button", { name: "Open Think Python, 2nd Edition" }).click();
  await page.route("**/api/books/*/messages", async (route) => {
    if (!route.request().url().endsWith("/api/books/" + bookId + "/messages")) return route.continue();
    await route.fulfill({ json: [{
      id: "capture-citation", role: "assistant", status: "complete", model_id: "claude-haiku-5-5",
      content: "This book introduces the practice of thinking like a computer scientist.",
      citations: [23], citation_details: [{
        page: 23, page_start: 23, page_end: 23,
        cited_text: "The goal of this book is to teach you to think like a computer scientist.",
        branch: "retrieved", document_kind: "retrieved", verified: true,
      }],
    }] });
  });
  await page.reload();
  await page.getByRole("tab", { name: "Chat" }).click();
  await page.getByLabel("PDF page").fill("23");
  await page.getByLabel("PDF page").press("Enter");
  await expect(page.locator(".react-pdf__Page__textContent span").filter({ hasText: "The goal of this book" }).first()).toBeVisible({ timeout: 30_000 });
  await page.locator(".message-assistant .citation-chip").first().click();
  await expect(page.locator("[data-citation-highlight=true]").first()).toBeVisible();
  await addEvidenceLabel(page, true);
  if (!settingsOnly) await page.screenshot({ path: resolve(output, "v7-en-workspace-citation-fake-provider.png"), fullPage: true });

  await openFromBookMenu(page, "Settings");
  const settingsDialog = page.getByRole("dialog", { name: "Settings" });
  await expect(settingsDialog).toBeVisible();
  await expect(settingsDialog.locator(".settings-runtime-list")).toContainText("Medium · Anthropic");
  await addEvidenceLabel(page);
  await page.screenshot({ path: resolve(output, "v7-en-settings-fake-provider.png"), fullPage: true });
});
