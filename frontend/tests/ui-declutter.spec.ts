import { expect, test } from "@playwright/test";
import type { APIRequestContext, Page } from "@playwright/test";

async function openFromBookMenu(page: Page, name: string): Promise<void> {
  await page.getByRole("button", { name: /Tùy chọn sách|Book options/ }).click();
  await page.getByRole("menuitem", { name }).click();
}

async function addFixtureBook(request: APIRequestContext, tag: string): Promise<{ id: string; title: string }> {
  const fixture = await request.get("/test-fixture.pdf");
  expect(fixture.ok()).toBeTruthy();
  const pdf = Buffer.concat([await fixture.body(), Buffer.from("\n%ui-declutter-" + tag + "\n")]);
  const preparedResponse = await request.post("/api/books/prepare", {
    multipart: { file: { name: "ui-declutter-" + tag + ".pdf", mimeType: "application/pdf", buffer: pdf } },
  });
  expect(preparedResponse.ok()).toBeTruthy();
  const prepared = await preparedResponse.json() as { token: string; included_pages: number[] };
  const createdResponse = await request.post("/api/books", {
    data: { token: prepared.token, included_pages: prepared.included_pages, ingest_model: "fake-a" },
  });
  expect(createdResponse.ok()).toBeTruthy();
  const created = await createdResponse.json() as { id: string };
  const book = await (await request.get("/api/books/" + created.id)).json() as { title: string };
  return { id: created.id, title: book.title };
}

async function setLanguage(request: APIRequestContext, language: "vi" | "en"): Promise<void> {
  const current = await (await request.get("/api/settings")).json() as {
    default_ingest_model: string; default_chat_model: string;
  };
  const response = await request.patch("/api/settings", { data: {
    default_ingest_model: current.default_ingest_model,
    default_chat_model: current.default_chat_model,
    app_language: language,
  } });
  expect(response.ok()).toBeTruthy();
}

async function waitUntilReady(request: APIRequestContext, id: string): Promise<void> {
  await expect.poll(async () => (await (await request.get("/api/books/" + id)).json() as { status: string }).status,
    { timeout: 60_000 }).toMatch(/^(ready|completed)$/);
}

test.beforeEach(async ({ request }) => { await setLanguage(request, "vi"); });
test.afterEach(async ({ request }) => { await setLanguage(request, "vi"); });

test("a library card shows the reading position and puts the remove action in the menu", async ({ page, request }) => {
  const book = await addFixtureBook(request, "library");
  expect((await request.patch("/api/books/" + book.id + "/reader", { data: { last_page: 2 } })).ok()).toBeTruthy();
  await page.goto("/");
  const card = page.locator(".book-card").filter({ hasText: book.title });
  await expect(card).toContainText("Đang ở trang 2");
  await expect(card).not.toContainText("Chi phí đã ghi");
  const labels = (await card.getByRole("button").evaluateAll((buttons) =>
    buttons.map((button) => button.getAttribute("aria-label") ?? button.textContent)));
  expect(labels).toHaveLength(2);
  expect(labels[0]).toBe("Mở " + book.title);
  expect(labels[1]).toBe("Tùy chọn cho " + book.title);
});

test("the reader marks an uncertain printed page number in words next to that number", async ({ page, request }) => {
  const book = await addFixtureBook(request, "label");
  await page.goto("/#/book/" + book.id);
  const pageField = page.locator("#reader-page-input");
  await expect(pageField).toHaveAttribute("title", /Trang in 1 \(chưa chắc\) · PDF 1/, { timeout: 30_000 });
  await expect(page.locator(".reader-toolbar")).not.toContainText("Nhãn trang in chưa chắc");
});

test("the add-book dialog shows an estimated cost without token counts or label warnings", async ({ page, request }) => {
  const fixture = await (await request.get("/test-fixture.pdf")).body();
  await page.goto("/");
  await expect(page.locator(".library-loading")).toHaveCount(0);
  await page.locator('input[type="file"]').setInputFiles({
    name: "ui-declutter-add.pdf", mimeType: "application/pdf",
    buffer: Buffer.concat([fixture, Buffer.from("\n%ui-declutter-add\n")]),
  });
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("button", { name: "Bắt đầu đọc" })).toBeEnabled({ timeout: 30_000 });
  await expect(dialog.locator(".add-summary")).toContainText("Ước tính chi phí");
  await expect(dialog).not.toContainText("token");
  await expect(dialog).not.toContainText("Nhãn in chưa chắc");
  await dialog.getByRole("button", { name: "Hủy" }).click();
});

test("a heading focused after navigation draws no focus ring", async ({ page, request }) => {
  const book = await addFixtureBook(request, "focus");
  await page.goto("/");
  await page.locator(".book-card").filter({ hasText: book.title }).getByRole("button", { name: "Mở " + book.title }).click();
  const title = page.getByRole("heading", { level: 1, name: book.title });
  await expect(title).toBeFocused();
  expect(await title.evaluate((element) => getComputedStyle(element).outlineStyle)).toBe("none");
});

test("quick questions say why they are unavailable when the study map language differs", async ({ page, request }) => {
  const book = await addFixtureBook(request, "prompts");
  await waitUntilReady(request, book.id);
  await setLanguage(request, "en");
  await page.goto("/#/book/" + book.id);
  await expect(page.locator(".suggestion-list button").first()).toBeEnabled({ timeout: 30_000 });
  await expect(page.locator(".chat-prompt-note")).toBeVisible();
});

test("study tabs show the study map language only when it differs from the app language", async ({ page, request }) => {
  const book = await addFixtureBook(request, "language");
  await waitUntilReady(request, book.id);
  await page.goto("/#/book/" + book.id);
  await page.getByRole("tab", { name: "Chương", exact: true }).click();
  await expect(page.locator(".chapter-section").first()).toBeVisible({ timeout: 30_000 });
  await expect(page.locator(".study-language")).toBeHidden();
});

test("an open chapter shows its summary before its activities and hides it during practice", async ({ page, request }) => {
  const book = await addFixtureBook(request, "chapter");
  await waitUntilReady(request, book.id);
  await page.goto("/#/book/" + book.id);
  await page.getByRole("tab", { name: "Chương", exact: true }).click();
  const chapter = page.locator(".chapter-section").filter({ hasText: "Chapter One" }).first();
  await expect(chapter).toBeVisible({ timeout: 30_000 });
  if (await chapter.locator(".chapter-heading").getAttribute("aria-expanded") !== "true") {
    await chapter.locator(".chapter-heading").click();
  }
  await expect(chapter.locator(".chapter-actions")).toBeVisible();
  await expect(chapter.getByRole("button", { name: "Mở đầu chương" })).toHaveCount(0);
  const summaryFirst = await chapter.locator(".chapter-body").evaluate((body) => {
    const summary = body.querySelector(".chapter-subheading");
    const actions = body.querySelector(".chapter-actions");
    return Boolean(summary && actions && (summary.compareDocumentPosition(actions) & Node.DOCUMENT_POSITION_FOLLOWING));
  });
  expect(summaryFirst).toBe(true);
  await chapter.getByRole("button", { name: "Kiểm tra mức hiểu" }).click();
  await expect(chapter.locator(".chapter-subheading")).toHaveCount(0);
});

test("settings keep provider, engine and price details in a closed Advanced section", async ({ page, request }) => {
  const book = await addFixtureBook(request, "settings");
  await page.goto("/#/book/" + book.id);
  await openFromBookMenu(page, "Cài đặt");
  const dialog = page.getByRole("dialog", { name: "Cài đặt" });
  await expect(dialog.getByRole("heading", { name: "Ngân sách API" })).toBeVisible();
  const advanced = dialog.locator("details.settings-advanced");
  await expect(advanced).toHaveCount(1);
  expect(await advanced.evaluate((element) => (element as HTMLDetailsElement).open)).toBe(false);
  await expect(advanced.locator(".settings-runtime-list")).toHaveCount(1);
  await expect(advanced.locator(".price-table")).toHaveCount(1);
  await expect(advanced.locator(".provider-list")).toHaveCount(1);
});

test("the reader toolbar names the chapter of the open page", async ({ page, request }) => {
  const book = await addFixtureBook(request, "toolbar");
  await waitUntilReady(request, book.id);
  expect((await request.patch("/api/books/" + book.id + "/reader", { data: { last_page: 2 } })).ok()).toBeTruthy();
  await page.goto("/#/book/" + book.id);
  await expect(page.locator(".reader-toolbar .reader-chapter")).toHaveText("Chapter One", { timeout: 30_000 });
});

test("at phone width the PDF page starts higher and nothing scrolls sideways", async ({ page, request }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  const book = await addFixtureBook(request, "narrow");
  await page.goto("/#/book/" + book.id);
  const pdfPage = page.locator(".reader-document .react-pdf__Page").first();
  await expect(pdfPage).toBeVisible({ timeout: 30_000 });
  const box = await pdfPage.boundingBox();
  expect(box).not.toBeNull();
  expect(box!.y).toBeLessThanOrEqual(270);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});
