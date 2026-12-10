import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import type { APIRequestContext, Locator, Page } from "@playwright/test";

async function openFromBookMenu(page: Page, name: string): Promise<void> {
  await page.getByRole("button", { name: /Tùy chọn sách|Book options/ }).click();
  await page.getByRole("menuitem", { name }).click();
}

// Unique trailing bytes keep each test's PDF distinct: identical bytes reopen the book that is already stored.
async function fixtureBytes(request: APIRequestContext, path: string, tag: string): Promise<Buffer> {
  const fixture = await request.get(path);
  expect(fixture.ok()).toBeTruthy();
  return Buffer.concat([await fixture.body(), Buffer.from("\n%ui-fixes-" + tag + "\n")]);
}

async function addBook(request: APIRequestContext, name: string, pdf: Buffer): Promise<{ id: string; title: string }> {
  const preparedResponse = await request.post("/api/books/prepare", {
    multipart: { file: { name: name + ".pdf", mimeType: "application/pdf", buffer: pdf } },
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

async function openAddDialog(page: Page, name: string, pdf: Buffer): Promise<Locator> {
  await page.goto("/");
  await expect(page.locator(".library-loading")).toHaveCount(0);
  await page.locator('input[type="file"]').setInputFiles({ name, mimeType: "application/pdf", buffer: pdf });
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("button", { name: "Bắt đầu đọc" })).toBeEnabled({ timeout: 30_000 });
  return dialog;
}

test.beforeEach(async ({ request }) => { await setLanguage(request, "vi"); });
test.afterEach(async ({ request }) => { await setLanguage(request, "vi"); });

test("a long book title is readable in full in the library and named in the reader header", async ({ page, request }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  const name = "ui-fixes-long-title-for-a-book-about-manufacturing-systems-and-factory-simulation-volume-2";
  const book = await addBook(request, name, await fixtureBytes(request, "/test-fixture.pdf", "long-title"));
  await page.goto("/");
  const heading = page.locator(".book-card h2").filter({ hasText: book.title });
  await expect(heading).toHaveAttribute("title", book.title);
  expect(await heading.evaluate((element) =>
    element.scrollWidth <= element.clientWidth + 1 && element.scrollHeight <= element.clientHeight + 1)).toBe(true);
  await page.goto("/#/book/" + book.id);
  await expect(page.getByRole("heading", { level: 1 })).toHaveAttribute("title", book.title, { timeout: 30_000 });
});

test("adding a PDF that is already in the library names the book that opens", async ({ page, request }) => {
  const pdf = await fixtureBytes(request, "/test-fixture.pdf", "duplicate");
  const book = await addBook(request, "ui-fixes-original-name", pdf);
  await page.goto("/");
  await expect(page.locator(".library-loading")).toHaveCount(0);
  await page.locator('input[type="file"]').setInputFiles({
    name: "ui-fixes-renamed-copy.pdf", mimeType: "application/pdf", buffer: pdf,
  });
  await expect(page.locator(".toast-root")).toContainText("Sách này đã có trong thư viện với tên “" + book.title + "”", { timeout: 30_000 });
  await expect(page).toHaveURL(new RegExp("#/book/" + book.id + "$"));
});

test("no page content sits outside a landmark on the library and reader screens", async ({ page, request }) => {
  const book = await addBook(request, "ui-fixes-landmarks", await fixtureBytes(request, "/test-fixture.pdf", "landmarks"));
  await page.goto("/");
  await expect(page.locator(".book-card").first()).toBeVisible();
  expect((await new AxeBuilder({ page }).withRules(["region"]).analyze()).violations).toEqual([]);
  await page.goto("/#/book/" + book.id);
  await expect(page.getByRole("heading", { level: 1, name: book.title })).toBeVisible({ timeout: 30_000 });
  expect((await new AxeBuilder({ page }).withRules(["region"]).analyze()).violations).toEqual([]);
});

test("the add-book dialog fits a 1440 × 900 window and has one set of page-range fields", async ({ page, request }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const dialog = await openAddDialog(page, "ui-fixes-dialog.pdf", await fixtureBytes(request, "/test-fixture.pdf", "dialog"));
  await expect(dialog.locator(".thumbnail-item canvas").first()).toBeVisible({ timeout: 30_000 });
  await expect(dialog.locator('input[type="range"]')).toHaveCount(0);
  await expect(dialog.getByLabel("Từ trang")).toHaveCount(1);
  expect(await dialog.locator(".dialog-body").evaluate((body) => body.scrollHeight - body.clientHeight)).toBeLessThanOrEqual(1);
  await dialog.getByRole("button", { name: "Hủy" }).click();
});

test("typing a page number in the page-review field moves the thumbnails there", async ({ page, request }) => {
  test.setTimeout(90_000);
  const dialog = await openAddDialog(page, "ui-fixes-jump.pdf", await fixtureBytes(request, "/test-fixture-300.pdf", "jump"));
  const field = dialog.getByLabel("Xem quanh trang");
  await field.click();
  await field.press("ControlOrMeta+A");
  await field.pressSequentially("30");
  await expect(field).toHaveValue("30");
  await field.press("Enter");
  await expect(field).toHaveValue("25");
  await expect(page.getByRole("dialog")).toHaveCount(1);
  await expect(field).toBeFocused();
  await expect(dialog.locator(".thumbnail-caption").first()).toContainText("PDF 25");
  await dialog.getByRole("button", { name: "Hủy" }).click();
});

test("at phone width all four study tabs are visible without sideways scrolling", async ({ page, request }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  const book = await addBook(request, "ui-fixes-tabs", await fixtureBytes(request, "/test-fixture.pdf", "tabs"));
  await page.goto("/#/book/" + book.id);
  await page.getByRole("button", { name: "Học cùng sách" }).click();
  const list = page.getByRole("tablist", { name: "Nội dung học" });
  await expect(list.getByRole("tab")).toHaveCount(4);
  expect(await list.evaluate((element) => element.scrollWidth <= element.clientWidth)).toBe(true);
  for (const tab of await list.getByRole("tab").all()) {
    const box = await tab.boundingBox();
    expect(box).not.toBeNull();
    expect(box!.x).toBeGreaterThanOrEqual(0);
    expect(box!.x + box!.width).toBeLessThanOrEqual(375.5);
  }
});

test("the chapter-summary question is offered only on a page inside a chapter", async ({ page, request }) => {
  const book = await addBook(request, "ui-fixes-summary-chip", await fixtureBytes(request, "/test-fixture.pdf", "summary-chip"));
  await waitUntilReady(request, book.id);
  await page.goto("/#/book/" + book.id);
  await expect(page.getByRole("button", { name: "Giải thích trang này" })).toBeEnabled({ timeout: 30_000 });
  await expect(page.getByRole("button", { name: "Tóm tắt chương này" })).toHaveCount(0);
  expect((await request.patch("/api/books/" + book.id + "/reader", { data: { last_page: 2 } })).ok()).toBeTruthy();
  await page.reload();
  await expect(page.getByRole("button", { name: "Tóm tắt chương này" })).toBeEnabled({ timeout: 30_000 });
});

test("an empty practice list says how items get there", async ({ page, request }) => {
  const book = await addBook(request, "ui-fixes-practice-empty", await fixtureBytes(request, "/test-fixture.pdf", "practice-empty"));
  await waitUntilReady(request, book.id);
  await page.goto("/#/book/" + book.id);
  await page.getByRole("tab", { name: "Luyện tập" }).click();
  await expect(page.locator(".practice-empty")).toHaveText(
    "Chưa có mục nào. Làm Kiểm tra mức hiểu ở tab Chương; câu chưa vững sẽ hiện ở đây.", { timeout: 30_000 });
  await expect(page.locator(".practice-group")).toHaveCount(0);
});

// Phase 3: reading mode, library progress and the chapter ribbon.

test("reading mode puts the first PDF page within 80 px of the top at desktop size", async ({ page, request }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const book = await addBook(request, "ui-fixes-reading-desktop", await fixtureBytes(request, "/test-fixture.pdf", "reading-desktop"));
  await page.goto("/#/book/" + book.id);
  await page.getByRole("button", { name: "Chế độ đọc" }).click();
  const pdfPage = page.locator(".reader-document .react-pdf__Page").first();
  await expect(pdfPage).toBeVisible({ timeout: 30_000 });
  expect((await pdfPage.boundingBox())!.y).toBeLessThanOrEqual(80);
  await expect(page.locator(".workspace-study")).toBeHidden();
  expect((await page.locator(".reader-stage").boundingBox())!.width).toBeGreaterThanOrEqual(1400);
});

test("reading mode puts the first PDF page within 80 px of the top at 720 by 450", async ({ page, request }) => {
  await page.setViewportSize({ width: 720, height: 450 });
  const book = await addBook(request, "ui-fixes-reading-narrow", await fixtureBytes(request, "/test-fixture.pdf", "reading-narrow"));
  await page.goto("/#/book/" + book.id);
  await page.getByRole("button", { name: "Chế độ đọc" }).click();
  const pdfPage = page.locator(".reader-document .react-pdf__Page").first();
  await expect(pdfPage).toBeVisible({ timeout: 30_000 });
  expect((await pdfPage.boundingBox())!.y).toBeLessThanOrEqual(80);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
});

test("Meta+Backslash toggles reading mode, and Escape leaves it only when nothing else is open", async ({ page, request }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const book = await addBook(request, "ui-fixes-reading-keys", await fixtureBytes(request, "/test-fixture.pdf", "reading-keys"));
  await page.goto("/#/book/" + book.id);
  const toggle = page.getByRole("button", { name: "Chế độ đọc" });
  await expect(toggle).toBeVisible({ timeout: 30_000 });
  await page.locator(".reader-stage").focus();
  await page.keyboard.press("Meta+Backslash");
  await expect(toggle).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Mở danh sách chương" }).click();
  await page.keyboard.press("Escape");
  await expect(toggle).toHaveAttribute("aria-pressed", "true");
  await page.keyboard.press("Escape");
  await expect(toggle).toHaveAttribute("aria-pressed", "false");
  await expect(toggle).toBeFocused();
});

test("leaving reading mode restores the split and survives a reload", async ({ page, request }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const book = await addBook(request, "ui-fixes-reading-split", await fixtureBytes(request, "/test-fixture.pdf", "reading-split"));
  await page.goto("/#/book/" + book.id);
  const separator = page.getByRole("separator", { name: "Thay đổi độ rộng khung" });
  await separator.focus();
  await separator.press("End");
  const before = await separator.getAttribute("aria-valuenow");
  const toggle = page.getByRole("button", { name: "Chế độ đọc" });
  await toggle.click();
  await page.reload();
  await expect(page.getByRole("button", { name: "Chế độ đọc" })).toHaveAttribute("aria-pressed", "true", { timeout: 30_000 });
  await page.getByRole("button", { name: "Chế độ đọc" }).click();
  await expect(page.getByRole("separator", { name: "Thay đổi độ rộng khung" })).toHaveAttribute("aria-valuenow", before!);
});

test("the library card shows the page and the percentage of progress", async ({ page, request }) => {
  const book = await addBook(request, "ui-fixes-progress", await fixtureBytes(request, "/test-fixture-300.pdf", "progress"));
  expect((await request.patch("/api/books/" + book.id + "/reader", { data: { last_page: 150 } })).ok()).toBeTruthy();
  await page.goto("/");
  await expect(page.locator(".book-card").filter({ hasText: book.title })).toContainText("Đang ở trang 150/300 (50%)");
});

test("the chapter ribbon fills to the open page and has one button per chapter", async ({ page, request }) => {
  test.setTimeout(150_000);
  const book = await addBook(request, "ui-fixes-ribbon", await fixtureBytes(request, "/test-fixture-300.pdf", "ribbon"));
  await waitUntilReady(request, book.id);
  expect((await request.patch("/api/books/" + book.id + "/reader", { data: { last_page: 150 } })).ok()).toBeTruthy();
  const study = await (await request.get("/api/books/" + book.id + "/study")).json() as {
    chapters: Array<{ title: string; page_start: number }>;
  };
  expect(study.chapters.length).toBeGreaterThanOrEqual(3);
  await page.goto("/#/book/" + book.id);
  const track = page.locator(".reader-ribbon-track");
  await expect(track).toBeVisible({ timeout: 30_000 });
  const fill = await page.locator(".reader-ribbon-fill").boundingBox();
  const bar = await track.boundingBox();
  expect(Math.abs(fill!.width / bar!.width - 0.5)).toBeLessThanOrEqual(0.01);
  const ticks = page.locator(".reader-ribbon button");
  await expect(ticks).toHaveCount(study.chapters.length);
  for (const tick of await ticks.all()) {
    const box = await tick.boundingBox();
    expect(box!.width).toBeGreaterThanOrEqual(24);
    expect(box!.height).toBeGreaterThanOrEqual(24);
  }
  await page.getByRole("button", { name: "Chế độ đọc" }).click();
  await expect(track).toBeVisible();
  await page.getByRole("button", { name: "Chế độ đọc" }).click();
  await page.getByRole("button", { name: "Đến " + study.chapters[2]!.title }).click();
  await expect(page.locator("#reader-page-input")).toHaveValue(String(study.chapters[2]!.page_start));
});

// Reading mode keeps a way back to the library; phase 4 reading surface.

test("reading mode keeps a way back to the library at desktop and at 720 by 450", async ({ page, request }) => {
  const book = await addBook(request, "ui-fixes-reading-back", await fixtureBytes(request, "/test-fixture.pdf", "reading-back"));
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/#/book/" + book.id);
  await page.getByRole("button", { name: "Chế độ đọc" }).click();
  await page.getByRole("button", { name: "← Thư viện" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Book Study" })).toBeVisible();
  await page.setViewportSize({ width: 720, height: 450 });
  await page.goto("/#/book/" + book.id);
  const toggle = page.getByRole("button", { name: "Chế độ đọc" });
  await expect(toggle).toBeVisible({ timeout: 30_000 });
  if (await toggle.getAttribute("aria-pressed") !== "true") await toggle.click();
  await expect(page.getByRole("button", { name: "← Thư viện" })).toBeVisible();
  const pdfPage = page.locator(".reader-document .react-pdf__Page").first();
  await expect(pdfPage).toBeVisible({ timeout: 30_000 });
  expect((await pdfPage.boundingBox())!.y).toBeLessThanOrEqual(80);
  expect(await page.evaluate(() => document.querySelector(".reader-toolbar")!.scrollWidth <= document.querySelector(".reader-toolbar")!.clientWidth)).toBe(true);
});

const sampleText = "Tóm tắt chương này nói về cách một hệ thống sản xuất được mô phỏng trong nhà máy ";

async function proseMetrics(page: Page, selector: string): Promise<{ fontPx: number; lineHeight: number; charsPerLine: number }> {
  return page.locator(selector).first().evaluate((element, text) => {
    const cs = getComputedStyle(element);
    const probe = document.createElement("span");
    probe.style.cssText = `position:absolute;visibility:hidden;white-space:nowrap;font:${cs.font};letter-spacing:${cs.letterSpacing}`;
    probe.textContent = text;
    document.body.appendChild(probe);
    const perChar = probe.getBoundingClientRect().width / text.length;
    probe.remove();
    const width = element.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
    return { fontPx: parseFloat(cs.fontSize), lineHeight: parseFloat(cs.lineHeight) / parseFloat(cs.fontSize), charsPerLine: width / perChar };
  }, sampleText);
}

test("chat answers and chapter text are 16 px with 60 to 75 characters per line", async ({ page, request }) => {
  test.setTimeout(120_000);
  const book = await addBook(request, "ui-fixes-prose", await fixtureBytes(request, "/test-fixture.pdf", "prose"));
  await waitUntilReady(request, book.id);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/#/book/" + book.id);
  const compose = page.getByPlaceholder("Hỏi về sách…");
  await expect(compose).toBeEnabled({ timeout: 30_000 });
  await compose.fill("Chương này nói về điều gì?");
  await compose.press("Enter");
  await expect(page.locator(".message-assistant .message-body").last()).toBeVisible({ timeout: 30_000 });
  // The user's own message is a narrow bubble on purpose; the line length contract is about answers.
  for (const selector of [".message-assistant .message-body"]) {
    const metrics = await proseMetrics(page, selector);
    expect(metrics.fontPx).toBe(16);
    expect(metrics.lineHeight).toBeGreaterThanOrEqual(1.5);
    expect(metrics.lineHeight).toBeLessThanOrEqual(1.7);
    expect(metrics.charsPerLine).toBeGreaterThanOrEqual(60);
    expect(metrics.charsPerLine).toBeLessThanOrEqual(75);
  }
  const separator = page.getByRole("separator", { name: "Thay đổi độ rộng khung" });
  await separator.focus();
  for (let i = 0; i < 12; i++) await separator.press("ArrowLeft");
  expect(await separator.getAttribute("aria-valuenow")).toBe("35");
  expect((await proseMetrics(page, ".message-assistant .message-body")).charsPerLine).toBeLessThanOrEqual(75);
  await page.getByRole("tab", { name: "Chương", exact: true }).click();
  const chapter = page.locator(".chapter-section").filter({ hasText: "Chapter One" }).first();
  await expect(chapter).toBeVisible({ timeout: 30_000 });
  if (await chapter.locator(".chapter-heading").getAttribute("aria-expanded") !== "true") {
    await chapter.locator(".chapter-heading").click();
  }
  const chapterMetrics = await proseMetrics(page, ".chapter-body p");
  expect(chapterMetrics.fontPx).toBe(16);
  expect(chapterMetrics.charsPerLine).toBeGreaterThanOrEqual(60);
  expect(chapterMetrics.charsPerLine).toBeLessThanOrEqual(75);
});

test("the zoom is kept per book across reloads, and a damaged value falls back to 100 percent", async ({ page, request }) => {
  const first = await addBook(request, "ui-fixes-zoom-a", await fixtureBytes(request, "/test-fixture.pdf", "zoom-a"));
  const second = await addBook(request, "ui-fixes-zoom-b", await fixtureBytes(request, "/test-fixture.pdf", "zoom-b"));
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/#/book/" + first.id);
  const label = page.locator(".reader-zoom-value");
  await expect(label).toHaveText("100%", { timeout: 30_000 });
  for (let i = 0; i < 4; i++) await page.getByRole("button", { name: "Phóng to" }).click();
  await expect(label).toHaveText("140%");
  await page.reload();
  await expect(label).toHaveText("140%", { timeout: 30_000 });
  await page.goto("/#/book/" + second.id);
  await expect(label).toHaveText("100%", { timeout: 30_000 });
  await page.getByRole("button", { name: "Phóng to" }).click();
  await expect(label).toHaveText("110%");
  await page.goto("/#/book/" + first.id);
  await expect(label).toHaveText("140%", { timeout: 30_000 });
  await page.evaluate((id) => localStorage.setItem("book-study:zoom:" + id, "9"), first.id);
  await page.reload();
  await expect(label).toHaveText("100%", { timeout: 30_000 });
});

test("in dark mode the PDF page is dimmed and the text layer is not", async ({ page, request }) => {
  const book = await addBook(request, "ui-fixes-dark-page", await fixtureBytes(request, "/test-fixture.pdf", "dark-page"));
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto("/#/book/" + book.id);
  const canvas = page.locator(".reader-document canvas").first();
  await expect(canvas).toBeVisible({ timeout: 30_000 });
  expect(await canvas.evaluate((element) => getComputedStyle(element).filter)).toBe("brightness(0.85)");
  expect(await page.locator(".react-pdf__Page__textContent").first().evaluate((element) => getComputedStyle(element).filter)).toBe("none");
  await page.emulateMedia({ colorScheme: "light" });
  expect(await canvas.evaluate((element) => getComputedStyle(element).filter)).toBe("none");
});

test("text fields and the page field have an edge of at least 3 to 1 against the surface, in both schemes", async ({ page, request }) => {
  const book = await addBook(request, "ui-fixes-field-edges", await fixtureBytes(request, "/test-fixture.pdf", "field-edges"));
  await waitUntilReady(request, book.id);
  await page.setViewportSize({ width: 1440, height: 900 });
  for (const scheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: scheme });
    await page.goto("/#/book/" + book.id);
    await expect(page.locator("#reader-page-input")).toBeVisible({ timeout: 30_000 });
    await expect(page.locator("textarea").first()).toBeVisible({ timeout: 30_000 });
    const ratios = await page.evaluate(() => {
      const parse = (value: string): [number, number, number] => {
        const match = value.match(/\d+(\.\d+)?/g)!.slice(0, 3).map(Number);
        return [match[0]!, match[1]!, match[2]!];
      };
      const lum = ([r, g, b]: [number, number, number]): number => {
        const [R, G, B] = [r, g, b].map((c) => { const v = c / 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
        return 0.2126 * R! + 0.7152 * G! + 0.0722 * B!;
      };
      const surface = document.createElement("div");
      surface.style.background = getComputedStyle(document.documentElement).getPropertyValue("--app-surface");
      document.body.appendChild(surface);
      const surfaceRgb = parse(getComputedStyle(surface).backgroundColor);
      surface.remove();
      return ["textarea", "#reader-page-input"].map((selector) => {
        const element = document.querySelector(selector) as HTMLElement;
        const edge = lum(parse(getComputedStyle(element).borderTopColor));
        const back = lum(surfaceRgb);
        return { selector, ratio: (Math.max(edge, back) + 0.05) / (Math.min(edge, back) + 0.05) };
      });
    });
    for (const row of ratios) expect(row.ratio, `${scheme} ${row.selector}`).toBeGreaterThanOrEqual(3);
  }
});

test("reduced motion removes the highlight flash, and more contrast strengthens the dividers", async ({ browser, request }) => {
  const book = await addBook(request, "ui-fixes-motion", await fixtureBytes(request, "/test-fixture.pdf", "motion"));
  const motion = await browser.newContext({ viewport: { width: 1440, height: 900 }, reducedMotion: "reduce" });
  const motionPage = await motion.newPage();
  await motionPage.goto("/#/book/" + book.id);
  await expect(motionPage.locator(".reader-toolbar")).toBeVisible({ timeout: 30_000 });
  const flash = await motionPage.evaluate(() => {
    const element = document.createElement("div");
    element.className = "annotation-flash";
    document.body.appendChild(element);
    const style = getComputedStyle(element);
    const result = { animation: style.animationName, outline: style.outlineWidth };
    element.remove();
    return result;
  });
  expect(flash.animation).toBe("none");
  expect(flash.outline).toBe("3px");
  await motion.close();
  const contrast = await browser.newContext({ viewport: { width: 1440, height: 900 }, contrast: "more" });
  const contrastPage = await contrast.newPage();
  await contrastPage.goto("/#/book/" + book.id);
  await expect(contrastPage.locator(".reader-toolbar")).toBeVisible({ timeout: 30_000 });
  const edge = await contrastPage.evaluate(() => {
    const parse = (value: string): number[] => value.match(/\d+(\.\d+)?/g)!.slice(0, 3).map(Number);
    const lum = (rgb: number[]): number => {
      const [R, G, B] = rgb.map((c) => { const v = c / 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
      return 0.2126 * R! + 0.7152 * G! + 0.0722 * B!;
    };
    const toolbar = document.querySelector(".reader-toolbar") as HTMLElement;
    const edgeLum = lum(parse(getComputedStyle(toolbar).borderBottomColor));
    const backLum = lum(parse(getComputedStyle(document.body).backgroundColor));
    return (Math.max(edgeLum, backLum) + 0.05) / (Math.min(edgeLum, backLum) + 0.05);
  });
  expect(edge).toBeGreaterThanOrEqual(3);
  await contrast.close();
});

// Phase 5: keyboard and the layout at 200 percent.

test("Command+O on the library opens the file chooser, and does nothing inside a book", async ({ page, request }) => {
  const book = await addBook(request, "ui-fixes-cmd-o", await fixtureBytes(request, "/test-fixture.pdf", "cmd-o"));
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  await expect(page.locator(".book-card").first()).toBeVisible();
  const chooser = page.waitForEvent("filechooser", { timeout: 5000 });
  await page.keyboard.press("ControlOrMeta+o");
  await chooser;
  await page.goto("/#/book/" + book.id);
  await expect(page.locator(".reader-toolbar")).toBeVisible({ timeout: 30_000 });
  let opened = false;
  page.once("filechooser", () => { opened = true; });
  await page.keyboard.press("ControlOrMeta+o");
  await page.waitForTimeout(800);
  expect(opened).toBe(false);
});

test("Page Down, Page Up, Home and End move between pages once the page cannot scroll further", async ({ page, request }) => {
  test.setTimeout(150_000);
  const book = await addBook(request, "ui-fixes-page-keys", await fixtureBytes(request, "/test-fixture-300.pdf", "page-keys"));
  await waitUntilReady(request, book.id);
  expect((await request.patch("/api/books/" + book.id + "/reader", { data: { last_page: 10 } })).ok()).toBeTruthy();
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/#/book/" + book.id);
  const input = page.locator("#reader-page-input");
  await expect(input).toHaveValue("10", { timeout: 30_000 });
  const stage = page.locator(".reader-stage");
  await stage.focus();
  await stage.evaluate((element) => { element.scrollTop = element.scrollHeight; });
  await page.keyboard.press("PageDown");
  await expect(input).toHaveValue("11");
  expect(await stage.evaluate((element) => element.scrollTop)).toBe(0);
  await page.keyboard.press("PageUp");
  await expect(input).toHaveValue("10");
  await expect.poll(() => stage.evaluate((element) => element.scrollHeight - element.clientHeight - element.scrollTop <= 2)).toBe(true);
  await page.keyboard.press("End");
  await expect(input).toHaveValue("300");
  await page.keyboard.press("Home");
  await expect(input).toHaveValue("1");
  await input.click();
  await page.keyboard.press("End");
  await expect(input).toHaveValue("1");
});

test("at 720 by 450 the library, the reader, reading mode, Settings and the add dialog fit without sideways scrolling", async ({ page, request }) => {
  await page.setViewportSize({ width: 720, height: 450 });
  const book = await addBook(request, "ui-fixes-200", await fixtureBytes(request, "/test-fixture.pdf", "200"));
  await waitUntilReady(request, book.id);
  const fits = () => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);
  await page.goto("/");
  await expect(page.locator(".book-card").first()).toBeVisible();
  expect(await fits()).toBe(true);
  await page.goto("/#/book/" + book.id);
  const toggle = page.getByRole("button", { name: "Chế độ đọc" });
  await expect(toggle).toBeVisible({ timeout: 30_000 });
  expect(await fits()).toBe(true);
  await toggle.click();
  await expect(page.getByRole("button", { name: "← Thư viện" })).toBeVisible();
  expect(await fits()).toBe(true);
  await toggle.click();
  await openFromBookMenu(page, "Cài đặt");
  const settings = page.getByRole("dialog", { name: "Cài đặt" });
  await expect(settings).toBeVisible();
  expect(await fits()).toBe(true);
  await settings.getByRole("button", { name: "Đóng hộp thoại" }).click();
  await page.goto("/");
  await page.locator('input[type="file"]').setInputFiles({ name: "ui-fixes-200-add.pdf", mimeType: "application/pdf",
    buffer: Buffer.concat([await (await request.get("/test-fixture.pdf")).body(), Buffer.from("\n%ui-fixes-200-add\n")]) });
  const dialog = page.getByRole("dialog", { name: "Thêm sách PDF" });
  const start = dialog.getByRole("button", { name: "Bắt đầu đọc" });
  await expect(start).toBeEnabled({ timeout: 30_000 });
  expect(await fits()).toBe(true);
  await start.scrollIntoViewIfNeeded();
  await expect(start).toBeVisible();
});

// Phase 6: states.

test("a PDF that cannot be read says so and offers another file", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  await page.locator('input[type="file"]').setInputFiles({ name: "broken.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.4 not really a pdf") });
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("Không đọc được PDF này", { timeout: 15_000 });
  await expect(dialog).not.toContainText("(400)");
  await expect(dialog).not.toContainText("Đang kiểm tra tệp");
  const chooser = page.waitForEvent("filechooser", { timeout: 5000 });
  await dialog.getByRole("button", { name: "Chọn tệp khác" }).click();
  await chooser;
});

test("in English a PDF that cannot be read says so and offers another file", async ({ page, request }) => {
  await setLanguage(request, "en");
  await page.goto("/");
  await page.locator('input[type="file"]').setInputFiles({ name: "broken.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.4 not really a pdf") });
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("Could not read this PDF.", { timeout: 15_000 });
  await expect(dialog).not.toContainText("(400)");
  await expect(dialog.getByRole("button", { name: "Choose another file" })).toBeVisible();
});

test("a server error during preparation offers a retry, which sends the request again", async ({ page, request }) => {
  let prepares = 0;
  await page.route("**/api/books/prepare", (route) => {
    prepares += 1;
    return route.fulfill({ status: 503, contentType: "application/json", body: JSON.stringify({ detail: "Service unavailable" }) });
  });
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  await page.locator('input[type="file"]').setInputFiles({ name: "ui-fixes-503.pdf", mimeType: "application/pdf",
    buffer: Buffer.concat([await (await request.get("/test-fixture.pdf")).body(), Buffer.from("\n%ui-fixes-503\n")]) });
  const dialog = page.getByRole("dialog");
  const retry = dialog.getByRole("button", { name: "Thử lại" });
  await expect(retry).toBeVisible({ timeout: 15_000 });
  expect(prepares).toBe(1);
  await retry.click();
  await expect.poll(() => prepares).toBe(2);
  await page.unroute("**/api/books/prepare");
});

test("the last page of a chapter offers to review that chapter, and no other page does", async ({ page, request }) => {
  const book = await addBook(request, "ui-fixes-chapter-end", await fixtureBytes(request, "/test-fixture.pdf", "chapter-end"));
  await waitUntilReady(request, book.id);
  const study = await (await request.get("/api/books/" + book.id + "/study")).json() as {
    chapters: Array<{ title: string; page_start: number; page_end: number }>;
  };
  const chapter = study.chapters.find((row) => row.page_end > row.page_start) ?? study.chapters[0]!;
  expect((await request.patch("/api/books/" + book.id + "/reader", { data: { last_page: chapter.page_end } })).ok()).toBeTruthy();
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/#/book/" + book.id);
  const end = page.locator(".chapter-end");
  await expect(end).toContainText("Hết " + chapter.title, { timeout: 30_000 });
  const other = Array.from({ length: 4 }, (_, index) => index + 1).find((candidate) => !study.chapters.some((row) => row.page_end === candidate))!;
  await page.locator("#reader-page-input").fill(String(other));
  await page.locator("#reader-page-input").press("Enter");
  await expect(page.locator("#reader-page-input")).toHaveValue(String(other));
  await expect(end).toHaveCount(0);
  await page.locator("#reader-page-input").fill(String(chapter.page_end));
  await page.locator("#reader-page-input").press("Enter");
  await expect(end).toBeVisible();
  await end.getByRole("button", { name: "Ôn chương này" }).click();
  await expect(page.getByRole("tab", { name: "Chương", exact: true })).toHaveAttribute("aria-selected", "true");
  await expect(page.locator(".chapter-actions button:focus")).toHaveCount(1);
});

test("a 1200-page book prepares in under 20 seconds, jumps in under 500 ms and keeps one page in the DOM", async ({ page, request }) => {
  test.setTimeout(360_000);
  await page.setViewportSize({ width: 1440, height: 900 });
  const fixture = Buffer.from(await (await request.get("/test-fixture-1200.pdf")).body());
  const pdf = Buffer.concat([fixture, Buffer.from("\n%ui-fixes-1200\n")]);
  await page.goto("/");
  await expect(page.locator(".library-loading")).toHaveCount(0);
  const prepareStarted = Date.now();
  await page.locator('input[type="file"]').setInputFiles({ name: "ui-fixes-1200.pdf", mimeType: "application/pdf", buffer: pdf });
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("button", { name: "Bắt đầu đọc" })).toBeEnabled({ timeout: 120_000 });
  const prepareMs = Date.now() - prepareStarted;
  console.log("BOOK_1200 prepare_ms=" + prepareMs);
  await dialog.getByRole("button", { name: "Bắt đầu đọc" }).click();
  const input = page.locator("#reader-page-input");
  await expect(input).toBeVisible({ timeout: 120_000 });
  const bookId = decodeURIComponent(new URL(page.url()).hash.slice("#/book/".length));
  await waitUntilReady(request, bookId);
  await page.goto("/#/book/" + bookId);
  await expect(input).toBeVisible({ timeout: 120_000 });
  const jumpStarted = Date.now();
  await input.fill("1100");
  await input.press("Enter");
  await expect(page.locator('.reader-document .react-pdf__Page[data-page-number="1100"]')).toHaveCount(1, { timeout: 60_000 });
  const jumpMs = Date.now() - jumpStarted;
  expect(await page.locator(".reader-document .react-pdf__Page").count()).toBe(1);
  const study = await (await request.get("/api/books/" + bookId + "/study")).json() as { chapters: unknown[] };
  await expect(page.locator(".reader-ribbon button")).toHaveCount(study.chapters.length, { timeout: 30_000 });
  console.log("BOOK_1200 jump_ms=" + jumpMs + " ticks=" + study.chapters.length);
  // The server's parse alone takes about 16 s (table detection runs once per page); the limit was raised from 15 s
  // to a measured 20 s by user decision on 2026-11-11 rather than turning table detection off.
  expect(prepareMs).toBeLessThan(20_000);
  expect(jumpMs).toBeLessThan(500);
});

// Visual refresh, phase 2: the library is a grid of cover cards.

test("a library card opens the book from its title and by keyboard", async ({ page, request }) => {
  const book = await addBook(request, "ui-refresh-card-open", await fixtureBytes(request, "/test-fixture.pdf", "card-open"));
  await page.goto("/");
  const card = page.locator(".book-card").filter({ hasText: book.title });
  await expect(card).toBeVisible();
  await card.locator(".book-title").click();
  await expect(page).toHaveURL(new RegExp("#/book/" + book.id + "$"));
  await page.goto("/");
  await expect(page.locator(".book-card").first()).toBeVisible();
  const open = card.getByRole("button", { name: "Mở " + book.title });
  await open.focus();
  await open.press("Enter");
  await expect(page).toHaveURL(new RegExp("#/book/" + book.id + "$"));
});

test("a library card shows the first PDF page as its cover", async ({ page, request }) => {
  await addBook(request, "ui-refresh-card-cover", await fixtureBytes(request, "/test-fixture.pdf", "card-cover"));
  await page.goto("/");
  await expect(page.locator(".book-card .book-cover canvas").first()).toBeVisible({ timeout: 30_000 });
});

test("the card menu holds the quiet remove action", async ({ page, request }) => {
  const book = await addBook(request, "ui-refresh-card-menu", await fixtureBytes(request, "/test-fixture.pdf", "card-menu"));
  await page.goto("/");
  const card = page.locator(".book-card").filter({ hasText: book.title });
  await expect(card).toBeVisible();
  await expect(card.getByRole("button", { name: /^Xoá/ })).toHaveCount(0);
  await card.getByRole("button", { name: "Tùy chọn cho " + book.title }).click();
  const item = page.getByRole("menuitem", { name: "Xoá " + book.title + " khỏi thư viện" });
  await expect(item).toBeVisible();
  await item.click();
  await expect(page.getByRole("dialog")).toContainText("Xoá sách khỏi thư viện?");
});

test("the library grid reflows into one, two or more cover columns", async ({ page, request }) => {
  test.setTimeout(180_000);
  for (const tag of ["grid-a", "grid-b", "grid-c"]) {
    await addBook(request, "ui-refresh-" + tag, await fixtureBytes(request, "/test-fixture-300.pdf", tag));
  }
  const columns = new Map<string, "one" | "two" | "many">([
    ["375", "one"], ["768", "two"], ["1440", "many"],
  ]);
  for (const [width, shape] of columns) {
    await page.setViewportSize({ width: Number(width), height: 900 });
    await page.goto("/");
    await expect(page.locator(".book-card").first()).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1),
      "no sideways scroll at " + width + " px").toBe(true);
    const lefts = new Set<number>();
    for (const card of await page.locator(".book-card").all()) {
      const box = await card.boundingBox();
      lefts.add(Math.round(box!.x));
    }
    if (shape === "one") expect(lefts.size, "columns at " + width + " px").toBe(1);
    else if (shape === "two") expect(lefts.size, "columns at " + width + " px").toBe(2);
    else expect(lefts.size, "columns at " + width + " px").toBeGreaterThanOrEqual(3);
  }
});

test("a library card carries a reading progress bar", async ({ page, request }) => {
  const book = await addBook(request, "ui-refresh-card-progress", await fixtureBytes(request, "/test-fixture-300.pdf", "card-progress"));
  await waitUntilReady(request, book.id);
  expect((await request.patch("/api/books/" + book.id + "/reader", { data: { last_page: 150 } })).ok()).toBeTruthy();
  await page.goto("/");
  const card = page.locator(".book-card").filter({ hasText: book.title });
  await expect(card.locator('[role="progressbar"]')).toHaveAttribute("aria-valuenow", "50", { timeout: 30_000 });
  await expect(card).toContainText("150/300");
});

// Visual refresh, phase 3: one bar for the workspace.

test("the workspace has one bar, and the first PDF page starts within 110 px of the top", async ({ page, request }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const book = await addBook(request, "vr3-bar", await fixtureBytes(request, "/test-fixture.pdf", "vr3-bar"));
  await page.goto("/#/book/" + book.id);
  const pdfPage = page.locator(".reader-document .react-pdf__Page").first();
  await expect(pdfPage).toBeVisible({ timeout: 30_000 });
  expect((await pdfPage.boundingBox())!.y).toBeLessThanOrEqual(110);
  await expect(page.locator("header.workspace-header.reader-toolbar")).toHaveCount(1);
  await expect(page.locator(".reader-toolbar")).toHaveCount(1);
});

test("Settings and Edit pages live in the book menu, and focus returns to it", async ({ page, request }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const book = await addBook(request, "vr3-menu", await fixtureBytes(request, "/test-fixture.pdf", "vr3-menu"));
  await page.goto("/#/book/" + book.id);
  const trigger = page.getByRole("button", { name: "Tùy chọn sách" });
  await expect(trigger).toBeVisible({ timeout: 30_000 });
  await expect(page.getByRole("menuitem", { name: "Cài đặt" })).toHaveCount(0);
  await trigger.click();
  await expect(page.getByRole("menuitem", { name: "Chỉnh trang AI đọc" })).toBeVisible();
  await page.getByRole("menuitem", { name: "Cài đặt" }).click();
  await expect(page.getByRole("dialog", { name: "Cài đặt" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog", { name: "Cài đặt" })).toHaveCount(0);
  await expect(trigger).toBeFocused();
});

test("the bar fits and keeps every control inside the window at six widths, including reading mode on a phone", async ({ page, request }) => {
  const book = await addBook(request, "vr3-fit", await fixtureBytes(request, "/test-fixture.pdf", "vr3-fit"));
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/#/book/" + book.id);
  await expect(page.locator(".reader-toolbar")).toBeVisible({ timeout: 30_000 });
  const measure = async (width: number, label: string): Promise<void> => {
    const result = await page.evaluate(() => {
      const bar = document.querySelector(".reader-toolbar") as HTMLElement;
      const buttons = [...bar.querySelectorAll("button:not(.reader-ribbon-tick)")]
        .map((button) => button.getBoundingClientRect()).filter((box) => box.width > 0);
      return {
        fits: bar.scrollWidth <= bar.clientWidth,
        inside: buttons.every((box) => box.left >= -0.5 && box.right <= window.innerWidth + 0.5),
        sized: buttons.every((box) => box.width >= 24 && box.height >= 24),
      };
    });
    expect(result, label + " at " + width).toEqual({ fits: true, inside: true, sized: true });
  };
  for (const width of [1440, 1100, 900, 760, 375]) {
    await page.setViewportSize({ width, height: 900 });
    await page.waitForTimeout(150);
    await measure(width, "normal");
  }
  const toggle = page.getByRole("button", { name: "Chế độ đọc" });
  if (await toggle.getAttribute("aria-pressed") !== "true") await toggle.click();
  await measure(375, "reading mode");
});

// Visual refresh, phase 4a: four study tabs; Overview and Terms live inside Chapters.

test("the study pane has four tabs in order: Chat, Chapters, Notes, Practice", async ({ page, request }) => {
  const book = await addBook(request, "vr4a-tabs", await fixtureBytes(request, "/test-fixture.pdf", "vr4a-tabs"));
  await page.goto("/#/book/" + book.id);
  const list = page.getByRole("tablist", { name: "Nội dung học" });
  await expect(list.getByRole("tab")).toHaveText(["Trò chuyện", "Chương", "Ghi chú", "Luyện tập"]);
});

test("the Chapters tab opens with the book overview and keeps terms folded until asked", async ({ page, request }) => {
  const book = await addBook(request, "vr4a-blocks", await fixtureBytes(request, "/test-fixture.pdf", "vr4a-blocks"));
  await waitUntilReady(request, book.id);
  await page.goto("/#/book/" + book.id);
  await page.getByRole("tab", { name: "Chương" }).click();
  const overview = page.locator(".overview-block");
  await expect(overview).toHaveAttribute("open", "");
  await expect(overview.getByRole("heading", { name: "Tổng quan cuốn sách" })).toBeVisible();
  await expect(overview.getByText(/Book topic/).first()).toBeVisible({ timeout: 30_000 });
  const terms = page.locator(".terms-block");
  await expect(terms).not.toHaveAttribute("open", "");
  await expect(terms.getByLabel("Tìm thuật ngữ")).toBeHidden();
  await terms.locator("summary").click();
  await expect(terms).toHaveAttribute("open", "");
  await expect(terms.getByLabel("Tìm thuật ngữ")).toBeVisible();
});

test("a saved Overview or Terms tab reopens on Chapters", async ({ page, request }) => {
  const book = await addBook(request, "vr4a-saved", await fixtureBytes(request, "/test-fixture.pdf", "vr4a-saved"));
  for (const saved of ["overview", "terms"]) {
    await page.goto("/");
    await page.evaluate(([id, value]) => localStorage.setItem("book-study:tab:" + id, value), [book.id, saved]);
    await page.goto("/#/book/" + book.id);
    await page.reload();
    await expect(page.getByRole("tab", { name: "Chương" })).toHaveAttribute("aria-selected", "true");
  }
});

test("at 375 px the four study tabs fit on one row", async ({ page, request }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  const book = await addBook(request, "vr4a-phone", await fixtureBytes(request, "/test-fixture.pdf", "vr4a-phone"));
  await page.goto("/#/book/" + book.id);
  await page.getByRole("button", { name: "Học cùng sách" }).click();
  const list = page.getByRole("tablist", { name: "Nội dung học" });
  await expect(list.getByRole("tab")).toHaveCount(4);
  expect(await list.evaluate((element) => element.scrollWidth <= element.clientWidth)).toBe(true);
  const tops = await list.getByRole("tab").evaluateAll((tabs) => tabs.map((tab) => Math.round(tab.getBoundingClientRect().top)));
  expect(new Set(tops).size).toBe(1);
});

// Visual refresh, phase 4b: chat bubbles, citation chips and chapter cards.

async function askOnce(page: Page, request: APIRequestContext, tag: string): Promise<void> {
  test.setTimeout(120_000);
  const book = await addBook(request, "vr4b-" + tag, await fixtureBytes(request, "/test-fixture.pdf", "vr4b-" + tag));
  await waitUntilReady(request, book.id);
  await page.setViewportSize({ width: 1440, height: 900 });
  expect((await request.patch("/api/books/" + book.id + "/reader", { data: { last_page: 2 } })).ok()).toBeTruthy();
  await page.goto("/#/book/" + book.id);
  const compose = page.getByPlaceholder("Hỏi về sách…");
  await expect(compose).toBeEnabled({ timeout: 30_000 });
  await compose.fill("Chương này nói về điều gì?");
  await compose.press("Enter");
  await expect(page.locator(".message-assistant .message-body").last()).toContainText("Alpha", { timeout: 30_000 });
  // The save action appears only once the reloaded message is complete, so the list has settled before anything is measured.
  await expect(page.getByRole("button", { name: "Lưu vào Ghi chú" }).first()).toBeVisible({ timeout: 30_000 });
}

function resolveColor(page: Page, name: string): Promise<string> {
  return page.evaluate((token) => {
    const probe = document.createElement("span");
    probe.style.color = `var(${token})`;
    document.body.append(probe);
    const color = getComputedStyle(probe).color;
    probe.remove();
    return color;
  }, name);
}

test("a question sits in a right-aligned soft bubble and answers have no dividers", async ({ page, request }) => {
  await askOnce(page, request, "bubble");
  const history = (await page.locator(".chat-history").boundingBox())!;
  const bubble = page.locator(".message-user").first();
  const box = (await bubble.boundingBox())!;
  expect(box.x + box.width).toBeGreaterThan(history.x + history.width - 40);
  expect(box.width).toBeLessThanOrEqual(history.width * 0.8 + 1);
  const style = await bubble.evaluate((element) => {
    const css = getComputedStyle(element);
    return { background: css.backgroundColor, borderLeft: css.borderLeftWidth, radius: css.borderTopLeftRadius };
  });
  expect(style.background).toBe(await resolveColor(page, "--app-accent-soft").then((c) => c));
  expect(style.borderLeft).toBe("0px");
  expect(style.radius).toBe("10px");
  const answer = await page.locator(".message-assistant").first().evaluate((element) => {
    const css = getComputedStyle(element);
    return [css.borderTopWidth, css.borderBottomWidth];
  });
  expect(answer).toEqual(["0px", "0px"]);
});

test("an unverified citation is a grey chip with a small red warning, never raw bracket text", async ({ page, request }) => {
  await askOnce(page, request, "unverified");
  const answer = page.locator(".message-assistant").first();
  await expect(answer).not.toContainText("[PDF");
  const chip = answer.locator(".unverified-citation").first();
  await expect(chip).toBeVisible();
  await expect(chip).toHaveAttribute("title", /Chưa xác minh/);
  await expect(chip.locator("svg")).toHaveCount(1);
  await expect(chip).toContainText("PDF 4");
  // Only the small warning triangle is red; the chip itself is a quiet grey outline (user decision, 2026-11-12).
  const chipStyle = await chip.evaluate((element) => {
    const css = getComputedStyle(element);
    const probe = document.createElement("span");
    document.body.append(probe);
    probe.style.color = "var(--app-danger)";
    const danger = getComputedStyle(probe).color;
    probe.style.color = "var(--app-muted)";
    const muted = getComputedStyle(probe).color;
    probe.remove();
    return { border: css.borderTopStyle, text: css.color, icon: getComputedStyle(element.querySelector("svg")!).color, danger, muted };
  });
  expect(chipStyle.border).toBe("solid");
  expect(chipStyle.text).toBe(chipStyle.muted);
  expect(chipStyle.icon).toBe(chipStyle.danger);
  await expect(answer.getByRole("button", { name: /PDF 2/ }).first()).toBeVisible();
});

test("quick questions are soft pills and the deep-thinking switch sits beside Send", async ({ page, request }) => {
  await askOnce(page, request, "compose");
  const pill = page.locator(".suggestion-list button").first();
  const pillStyle = await pill.evaluate((element) => {
    const css = getComputedStyle(element);
    return { border: css.borderTopWidth, radius: parseFloat(css.borderTopLeftRadius), background: css.backgroundColor };
  });
  expect(pillStyle.border).toBe("0px");
  expect(pillStyle.radius).toBeGreaterThanOrEqual(16);
  expect(pillStyle.background).toBe(await resolveColor(page, "--app-surface-alt"));
  await expect(page.getByRole("button", { name: "Giải thích trang này" })).toBeVisible();
  const toggle = page.getByLabel("Suy nghĩ sâu");
  expect(await toggle.getAttribute("type")).toBe("checkbox");
  await toggle.check();
  await expect(toggle).toBeChecked();
  await toggle.uncheck();
  const switchBox = (await page.locator(".think-toggle").boundingBox())!;
  const sendBox = (await page.getByRole("button", { name: "Gửi" }).boundingBox())!;
  expect(Math.abs((switchBox.y + switchBox.height / 2) - (sendBox.y + sendBox.height / 2))).toBeLessThanOrEqual(6);
});

test("an inline citation chip keeps its element across an unrelated re-render and still opens its page", async ({ page, request }) => {
  await askOnce(page, request, "chip-identity");
  const answer = page.locator(".message-assistant").first();
  const chip = answer.locator(".citation-chip", { hasText: "PDF 2" }).first();
  await expect(chip).toBeVisible();
  const handle = await chip.elementHandle();
  // Toggling the switch re-renders the chat view; a remounted chip drops a click that spans the re-render.
  const toggle = page.getByLabel("Suy nghĩ sâu");
  await toggle.check();
  await expect(toggle).toBeChecked();
  await toggle.uncheck();
  await expect(toggle).not.toBeChecked();
  expect(await handle!.evaluate((element) => element.isConnected)).toBe(true);
  // The book opens on page 2, so move away first to see the click take effect.
  await page.locator("#reader-page-input").fill("1");
  await page.locator("#reader-page-input").press("Enter");
  await expect(page.locator("#reader-page-input")).toHaveValue("1");
  await chip.click();
  await expect(page.locator("#reader-page-input")).toHaveValue("2");
});

test("the keyboard hint shows only while the question field has focus", async ({ page, request }) => {
  await askOnce(page, request, "hint");
  const hint = page.locator(".compose-hint");
  await page.locator("body").click({ position: { x: 5, y: 5 } });
  await expect(hint).toBeHidden();
  await page.locator("#chat-input").focus();
  await expect(hint).toBeVisible();
  await expect(hint).toContainText("Shift+Enter");
});

test("the tab bar marks the open tab once, with an underline, and answers do not show the model name", async ({ page, request }) => {
  await askOnce(page, request, "tabs-meta");
  const active = page.getByRole("tab", { selected: true });
  expect(await active.evaluate((element) => getComputedStyle(element).backgroundColor)).toBe("rgba(0, 0, 0, 0)");
  expect(await active.evaluate((element) => getComputedStyle(element).borderBottomWidth)).toBe("2px");
  await expect(page.locator(".message-assistant .message-meta").first()).not.toContainText("fake-a");
});

test("chapter subheadings are sentence case and the reading position is the only yellow", async ({ page, request }) => {
  await askOnce(page, request, "subheading");
  await page.getByRole("tab", { name: "Chương", exact: true }).click();
  const heading = page.locator(".overview-section h3").first();
  await expect(heading).toBeVisible({ timeout: 30_000 });
  expect(await heading.evaluate((element) => getComputedStyle(element).textTransform)).toBe("none");
  await expect(page.locator(".chapter-location-hint")).toBeVisible();
  expect(await page.locator(".chapter-location-hint").evaluate((element) => getComputedStyle(element).backgroundColor)).toBe("rgba(0, 0, 0, 0)");
});

test("the current chapter has a left bar and one 'reading now' label instead of a yellow card", async ({ page, request }) => {
  const book = await addBook(request, "vr4b-chapter", await fixtureBytes(request, "/test-fixture.pdf", "vr4b-chapter"));
  await waitUntilReady(request, book.id);
  expect((await request.patch("/api/books/" + book.id + "/reader", { data: { last_page: 2 } })).ok()).toBeTruthy();
  await page.goto("/#/book/" + book.id);
  await page.getByRole("tab", { name: "Chương", exact: true }).click();
  const current = page.locator(".chapter-current");
  await expect(current).toBeVisible({ timeout: 30_000 });
  expect(await current.evaluate((element) => getComputedStyle(element).backgroundColor)).toBe(await resolveColor(page, "--app-surface").then(async (surface) => {
    return await page.evaluate((value) => {
      const probe = document.createElement("div");
      probe.style.backgroundColor = value;
      document.body.append(probe);
      const color = getComputedStyle(probe).backgroundColor;
      probe.remove();
      return color;
    }, surface);
  }));
  const label = page.locator(".chapter-now");
  await expect(label).toHaveCount(1);
  await expect(label).toHaveText("Đang đọc");
  await expect(current.locator(".chapter-now")).toHaveCount(1);
  // The label is quiet text; a 6 px dot in the reading-position yellow carries the marker (user decision, 2026-11-12).
  const look = await label.evaluate((element) => {
    const dot = getComputedStyle(element, "::before");
    const probe = document.createElement("div");
    probe.style.backgroundColor = "var(--app-highlight-strong)";
    document.body.append(probe);
    const marker = getComputedStyle(probe).backgroundColor;
    probe.remove();
    return { background: getComputedStyle(element).backgroundColor, dot: dot.backgroundColor, width: dot.width, marker };
  });
  expect(look.background).toBe("rgba(0, 0, 0, 0)");
  expect(look.dot).toBe(look.marker);
  expect(look.width).toBe("6px");
});

test("a chapter card shows plain page numbers and hides 'complete'", async ({ page, request }) => {
  const book = await addBook(request, "vr4b-card", await fixtureBytes(request, "/test-fixture.pdf", "vr4b-card"));
  await waitUntilReady(request, book.id);
  await page.goto("/#/book/" + book.id);
  await page.getByRole("tab", { name: "Chương", exact: true }).click();
  const card = page.locator(".chapter-section").filter({ hasText: "Chapter One" }).first();
  await expect(card).toBeVisible({ timeout: 30_000 });
  await expect(card.locator(".chapter-heading small")).toHaveText("Trang 2");
  await expect(card).not.toContainText("Mục lục PDF");
  await expect(card.locator(".chapter-status")).toHaveCount(0);
  await expect(card).not.toContainText("Hoàn tất");
});

test("a chapter's actions have one primary button and two quiet ones", async ({ page, request }) => {
  const book = await addBook(request, "vr4b-actions", await fixtureBytes(request, "/test-fixture.pdf", "vr4b-actions"));
  await waitUntilReady(request, book.id);
  await page.goto("/#/book/" + book.id);
  await page.getByRole("tab", { name: "Chương", exact: true }).click();
  const card = page.locator(".chapter-section").filter({ hasText: "Chapter One" }).first();
  await expect(card).toBeVisible({ timeout: 30_000 });
  if (await card.locator(".chapter-heading").getAttribute("aria-expanded") !== "true") await card.locator(".chapter-heading").click();
  const actions = card.locator(".chapter-actions");
  await expect(actions.getByRole("button", { name: "Kiểm tra mức hiểu" })).toBeVisible({ timeout: 30_000 });
  await expect(actions.getByRole("button", { name: "Nhớ lại tự do" })).toBeVisible();
  await expect(actions.getByRole("button", { name: "Mổ xẻ một ví dụ" })).toBeVisible();
  await expect(actions.locator(".button-primary")).toHaveCount(1);
  await expect(actions.locator(".button-primary")).toHaveText("Kiểm tra mức hiểu");
  await expect(actions.locator(".button-subtle")).toHaveCount(2);
});

test("text in the user bubble and in an unverified chip keeps 4.5 to 1 contrast in both schemes", async ({ page, request }) => {
  await askOnce(page, request, "contrast");
  await expect(page.locator(".unverified-citation").first()).toBeVisible();
  for (const scheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: scheme });
    const rows = await page.evaluate(() => {
      const parse = (value: string): [number, number, number] => {
        const match = value.match(/\d+(\.\d+)?/g)!.slice(0, 3).map(Number);
        return [match[0]!, match[1]!, match[2]!];
      };
      const lum = ([r, g, b]: [number, number, number]): number => {
        const [R, G, B] = [r, g, b].map((c) => { const v = c / 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
        return 0.2126 * R! + 0.7152 * G! + 0.0722 * B!;
      };
      const effectiveBackground = (element: Element): [number, number, number] => {
        for (let node: Element | null = element; node; node = node.parentElement) {
          const color = getComputedStyle(node).backgroundColor;
          if (!/rgba\(.*,\s*0\)$/.test(color) && color !== "transparent") return parse(color);
        }
        return [255, 255, 255];
      };
      const ratio = (selector: string) => {
        const element = document.querySelector(selector)!;
        const fore = lum(parse(getComputedStyle(element).color));
        const back = lum(effectiveBackground(element));
        return (Math.max(fore, back) + 0.05) / (Math.min(fore, back) + 0.05);
      };
      return [[".message-user .message-body", ratio(".message-user .message-body")], [".unverified-citation", ratio(".unverified-citation")]] as const;
    });
    for (const [selector, value] of rows) expect(value, `${scheme} ${selector}`).toBeGreaterThanOrEqual(4.5);
  }
});

// Visual refresh, phase 5: Settings, money and unified states.

async function openSettings(page: Page, request: APIRequestContext, tag: string): Promise<Locator> {
  const book = await addBook(request, "vr5-" + tag, await fixtureBytes(request, "/test-fixture.pdf", "vr5-" + tag));
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/#/book/" + book.id);
  await openFromBookMenu(page, "Cài đặt");
  const dialog = page.getByRole("dialog", { name: "Cài đặt" });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByLabel("Phân tích sách").first()).toBeVisible({ timeout: 30_000 });
  return dialog;
}

test("changing the interface language saves at once, with no save button", async ({ page, request }) => {
  const dialog = await openSettings(page, request, "language");
  await dialog.getByLabel("Ngôn ngữ giao diện và câu trả lời mới").selectOption("en");
  await expect(page.getByRole("dialog", { name: "Settings" })).toBeVisible();
  await expect(page.getByRole("button", { name: /Lưu|Save/ })).toHaveCount(0);
  const saved = await (await request.get("/api/settings")).json() as { app_language: string };
  expect(saved.app_language).toBe("en");
});

test("changing a default model saves at once and shows the toast; there is no 'Lưu mặc định' button", async ({ page, request }) => {
  const before = await (await request.get("/api/settings")).json() as { default_ingest_model: string; default_chat_model: string };
  try {
    const dialog = await openSettings(page, request, "models");
    await expect(dialog.getByRole("button", { name: "Lưu mặc định" })).toHaveCount(0);
    const chat = dialog.getByLabel("Trò chuyện");
    const target = before.default_chat_model === "fake-b" ? "fake-a" : "fake-b";
    await chat.selectOption(target);
    await expect(page.locator(".toast-root")).toContainText("Đã lưu cài đặt.");
    await expect.poll(async () => ((await (await request.get("/api/settings")).json()) as { default_chat_model: string }).default_chat_model).toBe(target);
  } finally {
    await request.patch("/api/settings", { data: { default_ingest_model: before.default_ingest_model, default_chat_model: before.default_chat_model } });
  }
});

test("the missing-key warning is a highlighted status with a warning icon, not an input-like box", async ({ page, request }) => {
  await page.route("**/api/settings", async (route) => {
    if (route.request().method() !== "GET") return route.continue();
    const response = await route.fetch();
    const data = await response.json() as { providers: Array<Record<string, unknown>> };
    await route.fulfill({ response, json: { ...data, providers: data.providers.map((provider, index) => ({ ...provider, key_set: index !== 0 && provider.key_set })) } });
  });
  const dialog = await openSettings(page, request, "warning");
  const warning = dialog.locator(".notice-warning[role=status]").first();
  await expect(warning).toContainText("Chưa có key cho");
  const style = await warning.evaluate((element) => {
    const css = getComputedStyle(element);
    const probe = document.createElement("div");
    probe.style.backgroundColor = "var(--app-highlight)";
    document.body.append(probe);
    const highlight = getComputedStyle(probe).backgroundColor;
    probe.remove();
    return { background: css.backgroundColor, highlight, borderTop: css.borderTopWidth, icon: getComputedStyle(element, "::before").content };
  });
  expect(style.background).toBe(style.highlight);
  expect(style.borderTop).toBe("0px");
  expect(style.icon).not.toBe("none");
});

test("reprocess and budget live in Advanced, above the engine details, and stay hidden until it opens", async ({ page, request }) => {
  const dialog = await openSettings(page, request, "advanced");
  const reprocess = dialog.getByRole("heading", { name: "Xử lý lại sách đang mở" });
  const budget = dialog.getByRole("heading", { name: "Ngân sách API" });
  await expect(reprocess).toBeHidden();
  await expect(budget).toBeHidden();
  await dialog.locator("details.settings-advanced > summary").click();
  await expect(reprocess).toBeVisible();
  await expect(budget).toBeVisible();
  const order = await dialog.locator("details.settings-advanced h3").evaluateAll((headings) => headings.map((heading) => heading.textContent));
  expect(order.indexOf("Xử lý lại sách đang mở")).toBeLessThan(order.indexOf("Nhà cung cấp"));
  expect(order.indexOf("Ngân sách API")).toBeLessThan(order.indexOf("Nhà cung cấp"));
});

test("money in Settings and in the confirmations has two decimals and no token counts", async ({ page, request }) => {
  await page.route("**/api/settings", async (route) => {
    if (route.request().method() !== "GET") return route.continue();
    const response = await route.fetch();
    const data = await response.json() as Record<string, unknown>;
    await route.fulfill({ response, json: { ...data, total_cost_usd: 1.999, max_spend_usd: 2 } });
  });
  const dialog = await openSettings(page, request, "money");
  await dialog.locator("details.settings-advanced > summary").click();
  await expect(dialog.getByText(/Đã tính vào giới hạn/)).toBeVisible();
  expect(await dialog.innerText()).not.toMatch(/\$\d+[,.]\d{4}/);
  await expect(dialog.getByText(/Đã tính vào giới hạn/)).toContainText("$2,00 / $2,00; còn tối đa dưới $0,01");
  await dialog.getByRole("button", { name: "Xem ước tính và xác nhận" }).click();
  const confirmation = page.getByRole("dialog", { name: "Xác nhận xử lý lại" });
  await expect(confirmation).toBeVisible();
  expect(await confirmation.innerText()).not.toMatch(/\$\d+[,.]\d{4}/);
  expect(await confirmation.innerText()).not.toMatch(/token/i);
});

test("the edit-pages confirmation shows a two-decimal cost and no token count", async ({ page, request }) => {
  const book = await addBook(request, "vr5-edit", await fixtureBytes(request, "/test-fixture.pdf", "vr5-edit"));
  await page.goto("/#/book/" + book.id);
  await openFromBookMenu(page, "Chỉnh trang AI đọc");
  await page.getByRole("button", { name: "Trang 3, AI sẽ đọc" }).click();
  await page.getByRole("button", { name: "Xem ước tính và xác nhận" }).click();
  const confirmation = page.getByRole("dialog", { name: "Xác nhận tập trang mới" });
  await expect(confirmation).toContainText("Ước tính cho tập trang này");
  expect(await confirmation.innerText()).not.toMatch(/\$\d+[,.]\d{4}/);
  expect(await confirmation.innerText()).not.toMatch(/token/i);
});

test("the toast is ink on a light chip and keeps 4.5 to 1 contrast in both schemes", async ({ page, request }) => {
  const before = await (await request.get("/api/settings")).json() as { default_ingest_model: string; default_chat_model: string };
  try {
    const dialog = await openSettings(page, request, "toast");
    for (const scheme of ["light", "dark"] as const) {
      await page.emulateMedia({ colorScheme: scheme });
      const target = (await dialog.getByLabel("Trò chuyện").inputValue()) === "fake-b" ? "fake-a" : "fake-b";
      await dialog.getByLabel("Trò chuyện").selectOption(target);
      const toast = page.locator(".toast-root");
      await expect(toast).toContainText("Đã lưu cài đặt.");
      const ratio = await toast.evaluate((element) => {
        const parse = (value: string): [number, number, number] => {
          const match = value.match(/\d+(\.\d+)?/g)!.slice(0, 3).map(Number);
          return [match[0]!, match[1]!, match[2]!];
        };
        const lum = ([r, g, b]: [number, number, number]): number => {
          const [R, G, B] = [r, g, b].map((c) => { const v = c / 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
          return 0.2126 * R! + 0.7152 * G! + 0.0722 * B!;
        };
        const css = getComputedStyle(element);
        const probe = document.createElement("div");
        probe.style.backgroundColor = "var(--app-ink)";
        document.body.append(probe);
        const ink = getComputedStyle(probe).backgroundColor;
        probe.remove();
        const fore = lum(parse(css.color));
        const back = lum(parse(css.backgroundColor));
        return { value: (Math.max(fore, back) + 0.05) / (Math.min(fore, back) + 0.05), background: css.backgroundColor, ink };
      });
      expect(ratio.background).toBe(ratio.ink);
      expect(ratio.value, scheme).toBeGreaterThanOrEqual(4.5);
    }
  } finally {
    await request.patch("/api/settings", { data: { default_ingest_model: before.default_ingest_model, default_chat_model: before.default_chat_model } });
  }
});

test("loading lines carry a soft placeholder bar that stops moving under reduced motion", async ({ page }) => {
  await page.route("**/api/books", async (route) => {
    if (route.request().method() !== "GET") return route.continue();
    await new Promise((resolve) => setTimeout(resolve, 2500));
    await route.continue();
  });
  await page.goto("/");
  const loading = page.locator(".library-loading");
  await expect(loading).toBeVisible();
  await expect(loading).toContainText("Đang tải thư viện");
  await page.emulateMedia({ reducedMotion: "no-preference" });
  const moving = await loading.evaluate((element) => getComputedStyle(element, "::before").animationName);
  expect(moving).not.toBe("none");
  await page.emulateMedia({ reducedMotion: "reduce" });
  const still = await loading.evaluate((element) => getComputedStyle(element, "::before").animationName);
  expect(still).toBe("none");
});

test("errors and warnings use a left bar on a tinted ground, not a four-sided border", async ({ page }) => {
  await page.route("**/api/books", (route) => route.fulfill({ status: 500, json: { detail: "boom" } }));
  await page.goto("/");
  const error = page.locator(".notice-error").first();
  await expect(error).toBeVisible();
  const style = await error.evaluate((element) => {
    const css = getComputedStyle(element);
    return { left: css.borderLeftWidth, top: css.borderTopWidth, icon: getComputedStyle(element, "::before").content };
  });
  expect(style.left).toBe("3px");
  expect(style.top).toBe("0px");
  expect(style.icon).not.toBe("none");
});

test("the dialog overlay is a 45 percent ink wash and the dialog uses the card radius", async ({ page, request }) => {
  const dialog = await openSettings(page, request, "overlay");
  const overlay = await page.locator(".dialog-overlay").first().evaluate((element) => getComputedStyle(element).backgroundColor);
  expect(overlay).toMatch(/\/ 0\.45\)|, 0\.45\)/);
  expect(await dialog.evaluate((element) => getComputedStyle(element).borderTopLeftRadius)).toBe("10px");
});

test("in dark mode a library cover is dimmed like the reader page", async ({ page, request }) => {
  await addBook(request, "vr5-cover", await fixtureBytes(request, "/test-fixture.pdf", "vr5-cover"));
  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto("/");
  const canvas = page.locator(".book-cover canvas").first();
  await expect(canvas).toBeVisible({ timeout: 30_000 });
  expect(await canvas.evaluate((element) => getComputedStyle(element).filter)).toBe("brightness(0.85)");
});

// Visual refresh, phase 5: library and menu polish from the unslop pass.

test("the library logo is still: no colored shadow and no entrance animation", async ({ page, request }) => {
  await addBook(request, "vr5-logo", await fixtureBytes(request, "/test-fixture.pdf", "vr5-logo"));
  await page.goto("/");
  const style = await page.locator(".library-brand img").evaluate((element) => {
    const css = getComputedStyle(element);
    return { animation: css.animationName, filter: css.filter };
  });
  expect(style).toEqual({ animation: "none", filter: "none" });
});

test("the add button carries a plus icon, and the card menu button lines up with the title", async ({ page, request }) => {
  const book = await addBook(request, "vr5-card", await fixtureBytes(request, "/test-fixture.pdf", "vr5-card"));
  await page.goto("/");
  const add = page.getByRole("button", { name: "Thêm sách", exact: true });
  await expect(add).toBeVisible();
  await expect(add.locator("svg")).toHaveCount(1);
  await expect(add).not.toContainText("+");
  const card = page.locator(".book-card").filter({ hasText: book.title }).first();
  const title = (await card.locator(".book-open").boundingBox())!;
  const menu = (await card.locator(".book-menu-trigger").boundingBox())!;
  expect(Math.abs(menu.y - title.y)).toBeLessThanOrEqual(4);
  const padding = await card.evaluate((element) => {
    const css = getComputedStyle(element);
    return [css.paddingTop, css.paddingLeft, css.columnGap].map((value) => parseFloat(value) % 4);
  });
  expect(padding).toEqual([0, 0, 0]);
});

test("menu rows sit on the 4 px grid and the chosen model shows a check icon, not a character", async ({ page, request }) => {
  const book = await addBook(request, "vr5-menu", await fixtureBytes(request, "/test-fixture.pdf", "vr5-menu"));
  await page.goto("/#/book/" + book.id);
  await page.getByRole("button", { name: "Tùy chọn sách" }).click();
  const row = page.getByRole("menuitem", { name: "Cài đặt" });
  const padding = await row.evaluate((element) => {
    const css = getComputedStyle(element);
    return [css.paddingTop, css.paddingRight, css.paddingBottom, css.paddingLeft].map((value) => parseFloat(value) % 4);
  });
  expect(padding).toEqual([0, 0, 0, 0]);
  const checked = page.getByRole("menuitemradio", { checked: true });
  await expect(checked.locator(".book-menu-check svg")).toHaveCount(1);
  await expect(checked.locator(".book-menu-check")).toHaveText("");
});

test("loading the practice list shows the same placeholder bar as other loading lines", async ({ page, request }) => {
  const book = await addBook(request, "vr5-practice-loading", await fixtureBytes(request, "/test-fixture.pdf", "vr5-practice-loading"));
  await page.route("**/api/books/*/practice", async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 2500));
    await route.continue();
  });
  await page.goto("/#/book/" + book.id);
  await page.getByRole("tab", { name: "Luyện tập" }).click();
  const loading = page.getByRole("status").filter({ hasText: "Đang tải danh sách luyện" }).first();
  await expect(loading).toBeVisible();
  expect(await loading.evaluate((element) => getComputedStyle(element, "::before").animationName)).toBe("skeleton-fade");
});

// Reader zoom and pan: 100 percent fits the whole page, pinch zooms the page, two fingers pan freely.

async function openReaderAt(page: Page, request: APIRequestContext, tag: string, size: { width: number; height: number }): Promise<void> {
  const book = await addBook(request, "zoom-pan-" + tag, await fixtureBytes(request, "/test-fixture.pdf", "zoom-pan-" + tag));
  await page.setViewportSize(size);
  await page.goto("/#/book/" + book.id);
  await expect(page.locator(".reader-document .react-pdf__Page canvas")).toBeVisible({ timeout: 30_000 });
  await expect(page.locator(".reader-zoom-value")).toHaveText("100%");
}

function pageAndStage(page: Page) {
  return page.evaluate(() => {
    const stage = document.querySelector<HTMLElement>(".reader-stage")!;
    const sheet = document.querySelector<HTMLElement>(".reader-document .react-pdf__Page")!;
    const css = getComputedStyle(stage);
    const s = stage.getBoundingClientRect();
    const p = sheet.getBoundingClientRect();
    return {
      stage: { left: s.left, top: s.top, right: s.left + stage.clientWidth, bottom: s.top + stage.clientHeight,
        innerWidth: stage.clientWidth - parseFloat(css.paddingLeft) - parseFloat(css.paddingRight),
        innerHeight: stage.clientHeight - parseFloat(css.paddingTop) - parseFloat(css.paddingBottom) },
      sheet: { left: p.left, top: p.top, right: p.right, bottom: p.bottom, width: p.width, height: p.height },
      scroll: { left: stage.scrollLeft, top: stage.scrollTop, maxLeft: stage.scrollWidth - stage.clientWidth, maxTop: stage.scrollHeight - stage.clientHeight },
    };
  });
}

for (const size of [{ width: 1440, height: 900 }, { width: 1440, height: 640 }, { width: 900, height: 900 }]) {
  test(`at 100 percent the whole page fits the reading area at ${size.width} by ${size.height}`, async ({ page, request }) => {
    await openReaderAt(page, request, "fit-" + size.width + "x" + size.height, size);
    await expect.poll(async () => {
      const m = await pageAndStage(page);
      return m.sheet.top >= m.stage.top - 1 && m.sheet.bottom <= m.stage.bottom + 1
        && m.sheet.left >= m.stage.left - 1 && m.sheet.right <= m.stage.right + 1;
    }, { timeout: 10_000 }).toBe(true);
    const m = await pageAndStage(page);
    // The page fills the reading area in one direction, so 100 percent is "fit the page", not a small thumbnail.
    const fillsWidth = Math.abs(m.sheet.width - m.stage.innerWidth) <= 4;
    const fillsHeight = Math.abs(m.sheet.height - m.stage.innerHeight) <= 4;
    expect(fillsWidth || fillsHeight).toBe(true);
    expect(m.scroll.maxTop).toBeLessThanOrEqual(1);
    expect(m.scroll.maxLeft).toBeLessThanOrEqual(1);
  });
}

test("a trackpad pinch in Chromium zooms the page, keeps the point under the pointer, and leaves the window scale alone", async ({ page, request }) => {
  await openReaderAt(page, request, "pinch-chromium", { width: 1440, height: 900 });
  const before = await pageAndStage(page);
  const x = before.sheet.left + before.sheet.width * 0.3;
  const y = before.sheet.top + before.sheet.height * 0.4;
  await page.mouse.move(x, y);
  await page.keyboard.down("Control");
  for (let i = 0; i < 5; i++) await page.mouse.wheel(0, -40);
  await page.keyboard.up("Control");
  await expect.poll(async () => parseInt(await page.locator(".reader-zoom-value").innerText(), 10), { timeout: 5_000 }).toBeGreaterThan(110);
  expect(await page.evaluate(() => window.visualViewport?.scale ?? 1)).toBe(1);
  await expect.poll(async () => (await pageAndStage(page)).sheet.width, { timeout: 5_000 }).toBeGreaterThan(before.sheet.width * 1.1);
  const after = await pageAndStage(page);
  expect(Math.abs(after.sheet.left + after.sheet.width * 0.3 - x)).toBeLessThanOrEqual(6);
  expect(Math.abs(after.sheet.top + after.sheet.height * 0.4 - y)).toBeLessThanOrEqual(6);
});

test("a WebKit pinch gesture zooms the page and cannot zoom past the limits", async ({ page, request }) => {
  await openReaderAt(page, request, "pinch-webkit", { width: 1440, height: 900 });
  const gesture = (scales: number[]) => page.evaluate((list) => {
    const stage = document.querySelector<HTMLElement>(".reader-stage")!;
    const rect = stage.getBoundingClientRect();
    const fire = (type: string, scale: number): boolean => {
      const event = new Event(type, { bubbles: true, cancelable: true });
      Object.defineProperties(event, {
        scale: { value: scale }, clientX: { value: rect.left + rect.width / 2 }, clientY: { value: rect.top + rect.height / 2 },
      });
      return stage.dispatchEvent(event);
    };
    const notPrevented = [fire("gesturestart", 1), ...list.map((scale) => fire("gesturechange", scale)), fire("gestureend", list.at(-1)!)];
    return notPrevented.every((value) => value === false);
  }, scales);
  expect(await gesture([1.2, 1.5])).toBe(true);
  await expect(page.locator(".reader-zoom-value")).toHaveText("150%");
  await gesture([4, 9]);
  await expect(page.locator(".reader-zoom-value")).toHaveText("300%");
  await gesture([0.01]);
  await expect(page.locator(".reader-zoom-value")).toHaveText("50%");
});

test("when zoomed in, two-finger scrolling reaches every edge of the page", async ({ page, request }) => {
  await openReaderAt(page, request, "pan", { width: 1440, height: 900 });
  for (let i = 0; i < 15; i++) await page.getByRole("button", { name: "Phóng to" }).click();
  await expect(page.locator(".reader-zoom-value")).toHaveText("250%");
  await expect.poll(async () => (await pageAndStage(page)).scroll.maxLeft, { timeout: 10_000 }).toBeGreaterThan(100);
  const stage = page.locator(".reader-stage");
  await stage.evaluate((element) => { element.scrollLeft = 0; element.scrollTop = 0; });
  let m = await pageAndStage(page);
  expect(m.sheet.left).toBeGreaterThanOrEqual(m.stage.left - 1);
  expect(m.sheet.top).toBeGreaterThanOrEqual(m.stage.top - 1);
  const box = (await stage.boundingBox())!;
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.wheel(400, 300);
  await expect.poll(async () => (await pageAndStage(page)).scroll.left).toBeGreaterThan(0);
  expect((await pageAndStage(page)).scroll.top).toBeGreaterThan(0);
  await stage.evaluate((element) => { element.scrollLeft = element.scrollWidth; element.scrollTop = element.scrollHeight; });
  m = await pageAndStage(page);
  expect(m.sheet.right).toBeLessThanOrEqual(m.stage.right + 1);
  expect(m.sheet.bottom).toBeLessThanOrEqual(m.stage.bottom + 1);
});

test("a stored zoom up to 300 percent is restored, and buttons stop at 50 and 300 percent", async ({ page, request }) => {
  const book = await addBook(request, "zoom-range", await fixtureBytes(request, "/test-fixture.pdf", "zoom-range"));
  await page.goto("/#/book/" + book.id);
  await page.evaluate((id) => localStorage.setItem("book-study:zoom:" + id, "3"), book.id);
  await page.reload();
  await expect(page.locator(".reader-zoom-value")).toHaveText("300%", { timeout: 30_000 });
  await expect(page.getByRole("button", { name: "Phóng to" })).toBeDisabled();
  await page.evaluate((id) => localStorage.setItem("book-study:zoom:" + id, "0.5"), book.id);
  await page.reload();
  await expect(page.locator(".reader-zoom-value")).toHaveText("50%", { timeout: 30_000 });
  await expect(page.getByRole("button", { name: "Thu nhỏ" })).toBeDisabled();
});

// Dark mode is neutral black like a chat app; only markers keep their colour.

test("in dark mode the chrome is neutral black and only the markers keep colour", async ({ page, request }) => {
  const book = await addBook(request, "dark-neutral", await fixtureBytes(request, "/test-fixture.pdf", "dark-neutral"));
  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto("/#/book/" + book.id);
  await expect(page.locator(".reader-stage")).toBeVisible({ timeout: 30_000 });
  const colours = await page.evaluate(() => {
    const read = (token: string) => {
      const probe = document.createElement("div");
      probe.style.backgroundColor = `var(${token})`;
      document.body.append(probe);
      const value = getComputedStyle(probe).backgroundColor;
      probe.remove();
      return value.match(/\d+(\.\d+)?/g)!.slice(0, 3).map(Number);
    };
    const chrome = ["--app-canvas", "--app-surface", "--app-surface-alt", "--app-ink", "--app-muted", "--app-border",
      "--app-accent", "--app-accent-soft", "--app-focus"].map((token) => ({ token, rgb: read(token) }));
    const markers = ["--app-highlight-strong", "--app-highlight"].map((token) => ({ token, rgb: read(token) }));
    return { chrome, markers };
  });
  for (const { token, rgb } of colours.chrome) {
    expect(Math.max(...rgb) - Math.min(...rgb), token + " is neutral grey").toBeLessThanOrEqual(3);
  }
  expect(Math.max(...colours.chrome[0].rgb), "the canvas is near black").toBeLessThanOrEqual(24);
  for (const { token, rgb } of colours.markers) {
    expect(Math.max(...rgb) - Math.min(...rgb), token + " keeps its colour").toBeGreaterThan(20);
  }
});

// Quieter markers: a thin reading ribbon whose chapter ticks stay inside it, and an overview read as one block.

test("the reading ribbon is 2 px and its chapter ticks stay inside the ribbon", async ({ page, request }) => {
  const book = await addBook(request, "ribbon-quiet", await fixtureBytes(request, "/test-fixture.pdf", "ribbon-quiet"));
  await waitUntilReady(request, book.id);
  await page.goto("/#/book/" + book.id);
  const tick = page.locator(".reader-ribbon-tick").first();
  await expect(tick).toBeAttached({ timeout: 30_000 });
  const look = await page.evaluate(() => {
    const track = document.querySelector<HTMLElement>(".reader-ribbon-track")!;
    const tickElement = document.querySelector<HTMLElement>(".reader-ribbon-tick")!;
    const mark = getComputedStyle(tickElement, "::before");
    return { track: getComputedStyle(track).height, mark: parseFloat(mark.height) };
  });
  expect(look.track).toBe("2px");
  expect(look.mark).toBeLessThanOrEqual(2);
  expect((await tick.boundingBox())!.height).toBeGreaterThanOrEqual(24);
});

test("the book overview reads as one block, with space between its parts instead of rules", async ({ page, request }) => {
  const book = await addBook(request, "overview-block", await fixtureBytes(request, "/test-fixture.pdf", "overview-block"));
  await waitUntilReady(request, book.id);
  await page.goto("/#/book/" + book.id);
  await page.getByRole("tab", { name: "Chương", exact: true }).click();
  const sections = page.locator(".overview-block .overview-section");
  await expect(sections.first()).toBeVisible({ timeout: 30_000 });
  const borders = await sections.evaluateAll((elements) => elements.map((element) => getComputedStyle(element).borderBottomWidth));
  expect(borders.every((width) => width === "0px")).toBe(true);
});

test("a study tab shows its focus ring for the keyboard but not after a mouse click", async ({ page, request }) => {
  const book = await addBook(request, "tab-ring", await fixtureBytes(request, "/test-fixture.pdf", "tab-ring"));
  await page.goto("/#/book/" + book.id);
  const chapters = page.getByRole("tab", { name: "Chương", exact: true });
  await chapters.click();
  expect(await chapters.evaluate((element) => getComputedStyle(element).outlineStyle)).toBe("none");
  await page.keyboard.press("ArrowRight");
  const notes = page.getByRole("tab", { name: "Ghi chú", exact: true });
  await expect(notes).toBeFocused();
  expect(await notes.evaluate((element) => getComputedStyle(element).outlineStyle)).toBe("solid");
});
