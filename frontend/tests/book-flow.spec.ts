import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

async function openFromBookMenu(page: Page, name: string): Promise<void> {
  await page.getByRole("button", { name: "Book options" }).click();
  await page.getByRole("menuitem", { name }).click();
}

async function selectPdfText(page: Page, needle: string): Promise<void> {
  await expect(page.locator(".reader-document .react-pdf__Page__textContent span").filter({ hasText: needle }).first()).toBeVisible();
  await page.evaluate((value) => {
    const spans = Array.from(document.querySelectorAll<HTMLElement>(".reader-document .react-pdf__Page__textContent span"));
    const span = spans.find((item) => item.textContent?.includes(value));
    const node = span?.firstChild;
    if (!node?.textContent) throw new Error("Could not find rendered PDF text: " + value);
    const start = node.textContent.indexOf(value);
    const range = document.createRange();
    range.setStart(node, start);
    range.setEnd(node, start + value.length);
    window.getSelection()?.removeAllRanges();
    window.getSelection()?.addRange(range);
    document.querySelector(".reader-stage")?.dispatchEvent(new MouseEvent("mouseup", { bubbles: true }));
  }, needle);
  await expect(page.getByRole("toolbar", { name: "Selected text actions" })).toBeVisible();
}

test("add book, chat, open citations, annotations, and persist history after reload", async ({ page, request }) => {
  test.setTimeout(90_000);
  const fixture = await request.get("/test-fixture.pdf");
  expect(fixture.ok()).toBeTruthy();
  const pdf = await fixture.body();

  await page.goto("/");
  await expect(page.getByText("No books yet")).toBeVisible();
  await page.locator('input[type="file"]').setInputFiles({
    name: "study-book.pdf", mimeType: "application/pdf", buffer: pdf,
  });
  await expect(page.getByText("AI will read 2 / 4 pages")).toBeVisible();
  await expect(page.getByText("Estimate", { exact: false })).toBeVisible();
  await page.screenshot({ path: "/tmp/book-study-add.png", fullPage: true });
  await page.getByRole("button", { name: "Start reading" }).click();
  await expect(page.getByRole("heading", { name: "study-book" })).toBeVisible();
  await expect(page.getByText("Cover", { exact: true })).toBeVisible();

  await page.getByLabel("PDF page").fill("2");
  await page.getByLabel("PDF page").press("Enter");
  await expect(page.getByText("Alpha is a practical method for studying books.", { exact: false }).first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Explain this page" })).toBeEnabled({ timeout: 30000 });
  await page.getByRole("button", { name: "Explain this page" }).click();
  await expect(page.getByText("Alpha is explained on", { exact: false })).toBeVisible({ timeout: 30000 });
  await expect(page.locator(".unverified-citation", { hasText: "PDF 4" })).toHaveAttribute("title", "Unverified");
  const firstAnswer = page.locator(".chat-history .message-assistant .message-markdown").first();
  await expect(firstAnswer.getByRole("heading", { level: 3, name: "Alpha" })).toBeVisible();
  await expect(firstAnswer.locator("strong", { hasText: "Alpha" })).toBeVisible();
  await expect(firstAnswer.locator("li")).toHaveCount(2);
  await expect(firstAnswer.locator("pre code")).toContainText("print('Alpha')");
  await expect(firstAnswer.locator("pre code")).toContainText("[p.3]");
  await expect(firstAnswer.getByRole("button", { name: "PDF 2" })).toBeVisible();
  await expect(firstAnswer.getByRole("button", { name: "PDF 3" })).toBeVisible();
  await expect(firstAnswer.locator("pre button")).toHaveCount(0);
  expect(await firstAnswer.innerText()).not.toMatch(/\*\*|###/);
  await expect(firstAnswer.locator("script")).toHaveCount(0);
  expect(await page.evaluate(() => (window as Window & { bookStudyInjected?: boolean }).bookStudyInjected)).toBeUndefined();

  const bookId = decodeURIComponent(new URL(page.url()).hash.slice("#/book/".length));
  await selectPdfText(page, "Alpha is a practical");
  await page.getByRole("button", { name: "Highlight Yellow" }).click();
  await expect(page.locator(".annotation-region")).toHaveCount(1);
  const annotationsResponse = await request.get("/api/books/" + bookId + "/annotations");
  expect(annotationsResponse.ok()).toBeTruthy();
  const highlighted = ((await annotationsResponse.json()) as { annotations: Array<{
    id: number; kind: string; color: string; rects: Array<{ x: number; y: number; width: number; height: number }>;
  }> }).annotations.find((item) => item.kind === "highlight");
  expect(highlighted).toBeTruthy();
  expect(highlighted?.rects[0].width).toBeGreaterThan(0);
  const originalWidth = await page.locator(".reader-document .react-pdf__Page").evaluate((element) => element.getBoundingClientRect().width);
  await page.getByRole("button", { name: "Zoom in" }).click();
  await expect.poll(async () => page.locator(".reader-document .react-pdf__Page").evaluate((element) => element.getBoundingClientRect().width)).toBeGreaterThan(originalWidth);
  const alignment = await page.locator(".annotation-region").first().evaluate((element) => {
    const mark = element.getBoundingClientRect();
    const pdf = document.querySelector(".reader-document .react-pdf__Page")!.getBoundingClientRect();
    return { x: (mark.left - pdf.left) / pdf.width, y: (mark.top - pdf.top) / pdf.height };
  });
  expect(Math.abs(alignment.x - highlighted!.rects[0].x)).toBeLessThan(0.01);
  expect(Math.abs(alignment.y - highlighted!.rects[0].y)).toBeLessThan(0.01);

  await selectPdfText(page, "method");
  await page.getByRole("button", { name: "Notes", exact: true }).click();
  await page.getByLabel("Note on selected text").fill("Point to remember when reviewing.");
  await page.getByRole("button", { name: "Note color Blue" }).click();
  await page.getByRole("button", { name: "Save note" }).click();
  await expect(page.locator(".annotation-note-marker")).toHaveCount(1);
  await page.getByRole("button", { name: "Save to Notes" }).click();
  await expect(page.getByRole("button", { name: "Saved to Notes" })).toBeDisabled();
  await page.getByRole("tab", { name: "Notes" }).click();
  await expect(page.locator(".notes-row")).toHaveCount(3);
  await page.getByLabel("Filter").selectOption("chat_answer");
  await expect(page.locator(".notes-row")).toHaveCount(1);
  await page.getByLabel("Filter").selectOption("all");
  await page.getByLabel("Search notes").fill("Point to remember");
  await expect(page.locator(".notes-row")).toHaveCount(1);
  await page.getByLabel("Search notes").fill("");
  await page.locator(".notes-row").filter({ hasText: "Saved answers" }).getByRole("button", { name: "Open page" }).click();
  await expect(page.locator(".reader-page-flash")).toBeVisible();
  await page.locator(".notes-row").filter({ hasText: "Alpha is a practical" }).getByRole("button", { name: "Open page" }).click();
  await expect(page.locator(".annotation-flash")).toBeVisible();
  await page.screenshot({ path: "/tmp/book-study-annotations.png", fullPage: true });
  await page.getByRole("button", { name: "Zoom out" }).click();
  await expect(page.getByText("100%")).toBeVisible();
  const alignmentAt100 = await page.locator('.annotation-region[data-annotation-id="' + highlighted!.id + '"]').first().evaluate((element) => {
    const mark = element.getBoundingClientRect();
    const pdf = document.querySelector(".reader-document .react-pdf__Page")!.getBoundingClientRect();
    return { x: (mark.left - pdf.left) / pdf.width, y: (mark.top - pdf.top) / pdf.height };
  });
  expect(Math.abs(alignmentAt100.x - highlighted!.rects[0].x)).toBeLessThan(0.01);
  expect(Math.abs(alignmentAt100.y - highlighted!.rects[0].y)).toBeLessThan(0.01);
  await expect(page.locator(".reader-document .react-pdf__Page__textContent span").filter({ hasText: "Alpha is a practical" }).first()).toBeVisible();
  await page.screenshot({ path: "/tmp/book-study-notes-100.png", fullPage: true });
  await page.getByRole("button", { name: /Open highlight: Alpha is a practical/ }).first().click();
  await page.getByRole("button", { name: "Change color to Green" }).click();
  await expect.poll(async () => {
    const response = await request.get("/api/books/" + bookId + "/annotations");
    const rows = (await response.json()) as { annotations: Array<{ id: number; color: string }> };
    return rows.annotations.find((item) => item.id === highlighted!.id)?.color;
  }).toBe("green");
  await page.getByRole("button", { name: "Remove highlight" }).click();
  await expect(page.getByRole("button", { name: /Open highlight: Alpha is a practical/ })).toHaveCount(0);
  await page.getByRole("separator", { name: "Resize panes" }).press("ArrowRight");
  await expect(page.locator(".workspace-split")).toHaveAttribute("style", /58%/);
  await page.reload();
  await expect(page.getByRole("tab", { name: "Notes" })).toHaveAttribute("aria-selected", "true");
  await expect(page.locator(".workspace-split")).toHaveAttribute("style", /58%/);
  await page.getByRole("tab", { name: "Notes" }).click();
  await expect(page.locator(".notes-row")).toHaveCount(2);
  await expect(page.getByText("Point to remember when reviewing.")).toBeVisible();
  await page.locator(".notes-row").filter({ hasText: "Point to remember when reviewing." }).getByRole("button", { name: "Edit" }).click();
  await page.getByLabel("Note content").fill("Edited study note.");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("Edited study note.")).toBeVisible();
  await page.getByRole("tab", { name: "Chat" }).click();
  await expect(page.getByRole("button", { name: "Summarize this chapter" })).toBeEnabled({ timeout: 30000 });
  await expect(page.getByRole("button", { name: "What is the central problem?" })).toBeEnabled({ timeout: 30000 });
  const callsBeforeMap = (await (await request.get("/test-fake-calls")).json() as { chat_count: number }).chat_count;
  await page.getByRole("button", { name: "Summarize this chapter" }).click();
  await expect(page.getByText("From study map").first()).toBeVisible();
  await page.getByRole("button", { name: "What is the central problem?" }).click();
  await expect(page.getByText("From study map")).toHaveCount(2);
  const callsAfterMap = (await (await request.get("/test-fake-calls")).json() as { chat_count: number }).chat_count;
  expect(callsAfterMap).toBe(callsBeforeMap);

  await page.getByLabel("PDF page").fill("3");
  await page.getByLabel("PDF page").press("Enter");
  await expect(page.getByLabel("PDF page")).toHaveValue("3");
  await page.locator(".chat-history .message-assistant").first().getByRole("button", { name: "PDF 2" }).click();
  await expect(page.getByLabel("PDF page")).toHaveValue("2");

  await page.reload();
  await expect(page.getByText("Explain this page.")).toBeVisible();
  await expect(page.getByRole("button", { name: "PDF 2" }).first()).toBeVisible();
  await expect(page.getByLabel("PDF page")).toHaveValue("2");
  await page.getByRole("button", { name: "Book options" }).click();
  await page.getByRole("menuitemradio", { name: /fake-b/ }).click();
  await page.getByRole("button", { name: "Book options" }).click();
  await expect(page.getByRole("menuitemradio", { name: /fake-b/ })).toHaveAttribute("aria-checked", "true");
  await page.keyboard.press("Escape");
  await page.reload();
  await page.getByRole("button", { name: "Book options" }).click();
  await expect(page.getByRole("menuitemradio", { name: /fake-b/ })).toHaveAttribute("aria-checked", "true");
  await page.keyboard.press("Escape");
  await page.screenshot({ path: "/tmp/book-study-desktop.png", fullPage: true });

  await page.getByRole("tab", { name: "Chapter" }).click();
  await expect(page.getByRole("heading", { name: "Book overview" })).toBeVisible();
  await page.screenshot({ path: "/tmp/book-study-overview.png", fullPage: true });
  await expect(page.getByRole("heading", { name: "Chapter", exact: true })).toBeVisible();
  await page.screenshot({ path: "/tmp/book-study-chapters.png", fullPage: true });
  await page.locator(".terms-block > summary").click();
  await expect(page.getByRole("heading", { name: "Terms", exact: true })).toBeVisible();
  await page.screenshot({ path: "/tmp/book-study-terms.png", fullPage: true });
  await openFromBookMenu(page, "Settings");
  await expect(page.getByRole("dialog", { name: "Settings" })).toBeVisible();
  await page.locator("details.settings-advanced > summary").click();
  await expect(page.getByRole("heading", { name: "API budget" })).toBeVisible();
  await page.screenshot({ path: "/tmp/book-study-settings.png", fullPage: true });
  await page.getByRole("button", { name: "Close dialog" }).click();
  await openFromBookMenu(page, "Edit pages AI reads");
  await expect(page.getByRole("dialog", { name: "Edit pages AI reads" })).toBeVisible();
  await expect(page.getByText("AI will read 2 / 4 pages.")).toBeVisible();
  await page.screenshot({ path: "/tmp/book-study-edit-pages.png", fullPage: true });
  await page.getByRole("button", { name: "Page 3, AI will read" }).click();
  await page.getByRole("button", { name: "Review estimate and confirm" }).click();
  await expect(page.getByRole("dialog", { name: "Confirm new page selection" })).toBeVisible();
  await page.getByRole("button", { name: "Back" }).click();
  await page.getByRole("button", { name: "Close dialog" }).click();
  await page.getByRole("tab", { name: "Chat" }).click();

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByRole("button", { name: "Book options" })).toBeVisible();
  await expect.poll(async () => (await page.locator(".reader-document .react-pdf__Page").boundingBox())?.width ?? 1000).toBeLessThan(390);
  await page.screenshot({ path: "/tmp/book-study-mobile-reader.png", fullPage: true });
  await page.getByRole("button", { name: "Study with this book" }).click();
  await expect(page.getByText("Explain this page.")).toBeVisible();
  await page.screenshot({ path: "/tmp/book-study-mobile-study.png", fullPage: true });
  await page.getByRole("tab", { name: "Notes" }).click();
  await expect(page.locator(".notes-row")).toHaveCount(2);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBeTruthy();
  await page.screenshot({ path: "/tmp/book-study-mobile-notes.png", fullPage: true });
  await page.emulateMedia({ colorScheme: "dark" });
  await page.screenshot({ path: "/tmp/book-study-mobile-notes-dark.png", fullPage: true });
  await page.getByRole("tab", { name: "Chat" }).click();

  await page.screenshot({ path: "/tmp/book-study-mobile-dark.png", fullPage: true });

  await page.getByLabel("Book question").fill("Explain Alpha on this page. Synthetic interruption question.");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByRole("button", { name: "Retry question" })).toBeVisible();
  await page.locator(".mobile-switch").getByRole("button", { name: "PDF" }).click();
  await page.getByLabel("PDF page").fill("3");
  await page.getByLabel("PDF page").press("Enter");
  await page.locator(".mobile-switch").getByRole("button", { name: "Study with this book" }).click();
  await expect.poll(async () => {
    const response = await request.get("/api/books/" + bookId + "/messages");
    const rows = (await response.json()) as Array<{ role: string; source_page?: number }>;
    const questions = rows.filter((row) => row.role === "user");
    return questions.length >= 2 ? questions.at(-1)?.source_page : null;
  }).toBe(2);
  await expect(page.getByLabel("PDF page")).toHaveValue("3");

  await openFromBookMenu(page, "Edit pages AI reads");
  await expect(page.getByText("AI will read 2 / 4 pages.")).toBeVisible();
  await page.getByRole("button", { name: "Page 2, AI will read" }).click();
  await page.getByRole("button", { name: "Review estimate and confirm" }).click();
  await expect(page.getByRole("dialog", { name: "Confirm new page selection" })).toBeVisible();
  await page.getByRole("button", { name: "Save page selection" }).click();
  await expect(page.locator(".unverified-citation", { hasText: "PDF 2" }).first()).toBeVisible();
  await expect(page.getByRole("button", { name: "PDF 2" })).toHaveCount(0);
  await page.getByRole("button", { name: "Retry question" }).click();
  await expect(page.getByText("Source PDF page 2 is no longer among the pages AI may read.", { exact: false })).toBeVisible();

  const secondFixture = await request.get("/test-fixture-b.pdf");
  expect(secondFixture.ok()).toBeTruthy();
  await page.getByRole("button", { name: "← Library" }).click();
  await page.locator('input[type="file"]').setInputFiles({
    name: "second-book.pdf", mimeType: "application/pdf", buffer: await secondFixture.body(),
  });
  await page.getByRole("button", { name: "Start reading" }).click();
  await expect(page.getByRole("heading", { name: "second-book" })).toBeVisible();
  await page.getByRole("tab", { name: "Notes" }).click();
  await expect(page.getByText("No notes yet. Select text in the PDF", { exact: false })).toBeVisible();
  const secondBookId = decodeURIComponent(new URL(page.url()).hash.slice("#/book/".length));
  expect(secondBookId).not.toBe(bookId);
  const secondAnnotations = await request.get("/api/books/" + secondBookId + "/annotations");
  expect((await secondAnnotations.json()).annotations).toHaveLength(0);
  const firstAnnotations = await request.get("/api/books/" + bookId + "/annotations");
  expect((await firstAnnotations.json()).annotations).toHaveLength(2);

  await page.locator(".mobile-switch").getByRole("button", { name: "PDF" }).click();
  await page.getByLabel("PDF page").fill("3");
  await page.getByLabel("PDF page").press("Enter");
  await page.locator(".mobile-switch").getByRole("button", { name: "Study with this book" }).click();
  await page.getByRole("tab", { name: "Chat" }).click();
  await expect(page.getByRole("button", { name: "Explain this page" })).toBeEnabled({ timeout: 30000 });
  await page.getByLabel("Think deeper").check();
  await page.getByLabel("Book question").fill("Explain Gamma on this page. Slow stop question.");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.locator(".chat-status")).toContainText("Thinking");
  await expect.poll(async () => {
    const data = await (await request.get("/test-fake-calls")).json() as { tasks: string[] };
    return data.tasks.includes("chat_deep");
  }).toBe(true);
  await page.getByRole("button", { name: "Stop" }).click();
  await expect.poll(async () => {
    const response = await request.get("/api/books/" + secondBookId + "/messages");
    const rows = (await response.json()) as Array<{ id: number; role: string; status: string; source_page?: number }>;
    const assistant = rows.filter((row) => row.role === "assistant").at(-1);
    return assistant?.status === "interrupted" ? assistant.id : null;
  }).not.toBeNull();
  const beforeRetry = await (await request.get("/api/books/" + secondBookId + "/messages")).json() as Array<{ id: number; role: string; status: string; source_page?: number }>;
  const stoppedAssistant = beforeRetry.filter((row) => row.role === "assistant").at(-1)!;
  expect(stoppedAssistant.status).toBe("interrupted");
  expect(beforeRetry.filter((row) => row.role === "user").at(-1)?.source_page).toBe(3);
  await page.locator(".mobile-switch").getByRole("button", { name: "PDF" }).click();
  await page.getByLabel("PDF page").fill("2");
  await page.getByLabel("PDF page").press("Enter");
  await page.locator(".mobile-switch").getByRole("button", { name: "Study with this book" }).click();
  const retryResponse = page.waitForResponse((response) => response.url().includes("/messages/" + stoppedAssistant.id + "/retry") && response.request().method() === "POST");
  await page.getByRole("button", { name: "Retry question" }).click();
  expect((await retryResponse).status()).toBe(200);
  await expect.poll(async () => {
    const response = await request.get("/api/books/" + secondBookId + "/messages");
    const rows = (await response.json()) as Array<{ id: number; role: string; status: string; source_page?: number }>;
    return rows.find((row) => row.id === stoppedAssistant.id)?.status;
  }, { timeout: 15000 }).toBe("complete");
  const afterRetry = await (await request.get("/api/books/" + secondBookId + "/messages")).json() as Array<{ role: string; source_page?: number }>;
  expect(afterRetry.filter((row) => row.role === "user")).toHaveLength(beforeRetry.filter((row) => row.role === "user").length);
  expect(afterRetry.filter((row) => row.role === "user").at(-1)?.source_page).toBe(3);

  // Removing a book takes it out of the library and its data out of the API.
  const library = await (await request.get("/api/books")).json() as Array<{ id: string; title: string }>;
  const secondTitle = library.find((item) => item.id === secondBookId)!.title;
  await page.getByRole("button", { name: "← Library" }).click();
  await page.getByRole("button", { name: "Options for " + secondTitle }).click();
  await page.getByRole("menuitem", { name: "Remove " + secondTitle + " from library" }).click();
  await page.getByRole("button", { name: "Remove book" }).click();
  await expect(page.getByRole("heading", { name: secondTitle })).toHaveCount(0);
  expect((await request.get("/api/books/" + secondBookId)).status()).toBe(404);
});

test("reprocessing a PDF with the same model shows estimate confirmation", async ({ page, request }) => {
  test.setTimeout(90_000);
  const pdf = Buffer.concat([await (await request.get("/test-fixture.pdf")).body(), Buffer.from("\n%reprocess-flow\n")]);
  await page.goto("/");
  await page.locator('input[type="file"]').setInputFiles({
    name: "reprocess-book.pdf", mimeType: "application/pdf", buffer: pdf,
  });
  await page.getByRole("button", { name: "Start reading" }).click();
  await expect(page).toHaveURL(/#\/book\//);
  await openFromBookMenu(page, "Settings");
  const settings = page.getByRole("dialog", { name: "Settings" });
  await settings.locator("details.settings-advanced > summary").click();
  await expect(settings.getByText("Reprocessing rereads the PDF", { exact: false })).toBeVisible();
  const review = settings.getByRole("button", { name: "Review estimate and confirm" });
  await expect(review).toBeEnabled();
  await review.click();
  const confirmation = page.getByRole("dialog", { name: "Confirm reprocessing" });
  await expect(confirmation).toContainText("This is not a cost already incurred.");
  await page.screenshot({ path: "/tmp/book-study-reprocess-settings.png", fullPage: true });
});

test("synthetic 300-page PDF opens reader quickly and deduplicates re-uploads", async ({ page, request }) => {
  test.setTimeout(90_000);
  const fixture = await request.get("/test-fixture-300.pdf");
  expect(fixture.ok()).toBeTruthy();
  const pdf = await fixture.body();
  await page.goto("/");
  const prepareResponse = page.waitForResponse((response) =>
    response.url().endsWith("/api/books/prepare") && response.request().method() === "POST");
  const prepareStarted = Date.now();
  await page.locator('input[type="file"]').setInputFiles({
    name: "synthetic-300.pdf", mimeType: "application/pdf", buffer: pdf,
  });
  const prepared = await (await prepareResponse).json() as {
    page_count: number;
    pages: Array<{ page: number; reason?: string; suggested_exclude?: boolean }>;
    estimate?: { tokens?: number };
  };
  const prepareMs = Date.now() - prepareStarted;
  expect(prepared.page_count).toBe(300);
  expect(prepared.pages.some((item) => item.suggested_exclude && item.reason)).toBeTruthy();
  await expect(page.getByRole("dialog", { name: /Add PDF book/ })).toBeVisible();
  await expect(page.getByText("Estimate", { exact: false }).first()).toBeVisible();
  const startAt = Date.now();
  await page.getByRole("button", { name: "Start reading" }).click();
  await expect(page.getByRole("heading", { name: "synthetic-300" })).toBeVisible({ timeout: 15000 });
  const workspaceMs = Date.now() - startAt;
  expect(workspaceMs).toBeLessThan(15000);
  await expect(page.getByLabel("PDF page")).toBeVisible();
  const bookId = decodeURIComponent(new URL(page.url()).hash.slice("#/book/".length));
  await page.getByRole("button", { name: "← Library" }).click();
  await page.locator('input[type="file"]').setInputFiles({
    name: "synthetic-300.pdf", mimeType: "application/pdf", buffer: pdf,
  });
  await expect(page.getByRole("heading", { name: "synthetic-300" })).toBeVisible({ timeout: 15000 });
  expect(decodeURIComponent(new URL(page.url()).hash.slice("#/book/".length))).toBe(bookId);
  // Radix also mirrors a toast into a short-lived aria-live announcer; assert on the visible toast.
  await expect(page.locator(".toast-root").getByText("This book is already in your library", { exact: false })).toBeVisible();
  console.log("SYNTHETIC_300 prepare_ms=" + prepareMs + " workspace_ms=" + workspaceMs);
});

test("near-limit budget renders consistent rounded figures", async ({ page, request }) => {
  await page.route("**/api/settings", async (route) => {
    const response = await route.fetch();
    const settings = await response.json() as Record<string, unknown>;
    await route.fulfill({ response, json: { ...settings, total_cost_usd: 1.999, max_spend_usd: 2 } });
  });
  await page.goto("/");
  const books = await (await request.get("/api/books")).json() as Array<{ id: string }>;
  if (books.length > 0) {
    await page.goto("/#/book/" + encodeURIComponent(books[0].id));
  } else {
    const pdf = await (await request.get("/test-fixture-b.pdf")).body();
    await page.locator('input[type="file"]').setInputFiles({
      name: "budget-test.pdf", mimeType: "application/pdf", buffer: pdf,
    });
    await page.getByRole("button", { name: "Start reading" }).click();
  }
  await openFromBookMenu(page, "Settings");
  await page.locator("details.settings-advanced > summary").click();
  // Used and limit round to cents; the remainder reads "under one cent" so the three figures stay consistent.
  await expect(page.getByText(/Counted toward the limit/)).toContainText(
    "Counted toward the limit $2.00 / $2.00; maximum remaining under $0.01",
  );
  await page.screenshot({ path: "/tmp/book-study-budget-near-cap.png", fullPage: true });
});

test("Settings displays effort for the selected provider", async ({ page, request }) => {
  await page.route("**/api/models", async (route) => {
    const response = await route.fetch();
    const data = await response.json() as { models: Array<Record<string, unknown>> };
    await route.fulfill({ response, json: { ...data, models: data.models.map((model) => ({
      ...model, provider: model.id === "claude-haiku-5-5" ? "anthropic" : "openai",
    })) } });
  });
  let lastRead: Record<string, unknown> = {};
  await page.route("**/api/settings", async (route) => {
    // Saves are answered here too, so the mocked effort values stay in place and the real defaults are untouched.
    const reading = route.request().method() === "GET";
    if (reading) lastRead = await (await route.fetch()).json() as Record<string, unknown>;
    const data = lastRead;
    const saved = reading ? {} : route.request().postDataJSON() as Record<string, unknown>;
    await route.fulfill({ status: 200, json: {
      ...data, default_ingest_model: "claude-haiku-5-5",
      default_chat_model: "claude-haiku-5-5",
      anthropic_effort: { ingest: "low", chat: "medium", deep: "high", router: "high" },
      reasoning_effort: { ingest: "high", chat: "low", deep: "high", router: "none" },
      ...saved,
    } });
  });
  await page.goto("/");
  const books = await (await request.get("/api/books")).json() as Array<{ id: string }>;
  if (books.length > 0) {
    await page.goto("/#/book/" + encodeURIComponent(books[0].id));
  } else {
    const pdf = await (await request.get("/test-fixture-b.pdf")).body();
    await page.locator('input[type="file"]').setInputFiles({
      name: "effort-test.pdf", mimeType: "application/pdf", buffer: pdf,
    });
    await page.getByRole("button", { name: "Start reading" }).click();
  }
  await expect(page).toHaveURL(/#\/book\//);
  const bookId = decodeURIComponent(new URL(page.url()).hash.slice("#/book/".length));
  const activeBook = await (await request.get("/api/books/" + bookId)).json() as { ingest_model: string };
  const ingestEffort = activeBook.ingest_model === "claude-haiku-5-5" ? "Low · Anthropic" : "High · OpenAI";
  expect((await request.patch("/api/books/" + bookId + "/reader", { data: { chat_model: "fake-a" } })).ok()).toBeTruthy();
  await page.reload();
  await openFromBookMenu(page, "Settings");
  let dialog = page.getByRole("dialog", { name: "Settings" });
  let runtime = dialog.locator(".settings-runtime-list");
  await expect(runtime.locator("div").nth(0)).toContainText(ingestEffort);
  await expect(runtime.locator("div").nth(1)).toContainText("Low · OpenAI");
  await expect(runtime.locator("div").nth(3)).toContainText("None · OpenAI / High · Anthropic");
  await expect(runtime).toContainText("Chat service tier");
  await dialog.getByRole("button", { name: "Close dialog" }).click();
  expect((await request.patch("/api/books/" + bookId + "/reader", { data: { chat_model: "claude-haiku-5-5" } })).ok()).toBeTruthy();
  await page.reload();
  await openFromBookMenu(page, "Settings");
  dialog = page.getByRole("dialog", { name: "Settings" });
  runtime = dialog.locator(".settings-runtime-list");
  await expect(runtime.locator("div").nth(0)).toContainText(ingestEffort);
  await expect(runtime.locator("div").nth(1)).toContainText("Medium · Anthropic");
  await expect(runtime.locator("div").nth(3)).toContainText("High · Anthropic");
  await expect(runtime).not.toContainText("Chat service tier");
  await dialog.getByLabel("Book analysis").selectOption("fake-a");
  await dialog.getByLabel("Chat").selectOption("fake-a");
  await expect(runtime.locator("div").nth(1)).toContainText("Medium · Anthropic");
});

test("English UI renders cleanly with citation highlight, markdown stripping, and page fallback", async ({ page, request }) => {
  test.setTimeout(90_000);
  const fixture = await (await request.get("/test-fixture.pdf")).body();
  const pdf = Buffer.concat([fixture, Buffer.from("\n%locale-en-citations\n")]);
  await page.goto("/");
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  const libraryText = await page.locator(".library-page").innerText();
  expect(libraryText).not.toMatch(/[\u00C0-\u00D6\u00D8-\u00F6\u00F8-\u1EF9]/u);
  await page.locator('input[type="file"]').setInputFiles({
    name: "study-book.pdf", mimeType: "application/pdf", buffer: pdf,
  });
  const addDialog = page.getByRole("dialog", { name: "Add PDF book" });
  const startButton = addDialog.getByRole("button", { name: "Start reading" });
  await expect(addDialog.locator(".thumbnail-reason").filter({ hasText: "Index" }).first()).toBeVisible();
  expect(await addDialog.innerText()).not.toMatch(/[\u00C0-\u00D6\u00D8-\u00F6\u00F8-\u1EF9]/u);
  await expect.poll(async () =>
    (await page.getByRole("heading", { name: "study-book" }).isVisible())
      || ((await startButton.count()) > 0 && await startButton.isEnabled()),
  ).toBeTruthy();
  if (await startButton.isVisible()) await startButton.click();
  await expect(page.getByRole("heading", { name: "study-book" })).toBeVisible();
  const bookId = decodeURIComponent(new URL(page.url()).hash.slice("#/book/".length));

  await page.route("**/api/books/*/messages", async (route) => {
    if (!route.request().url().endsWith("/api/books/" + bookId + "/messages")) return route.continue();
    await route.fulfill({ json: [{
      id: "citation-check", role: "assistant", status: "complete", model_id: "claude-haiku-5-5",
      content: "Alpha is a practical method for studying books.", scope: "Whole book (chapter selection failed)", citations: [2, 3],
      citation_details: [
        { page: 2, page_start: 2, page_end: 2, cited_text: "Alpha is a practical method for studying books.", branch: "retrieved", document_kind: "retrieved", verified: true },
        { page: 2, page_start: 2, page_end: 2, cited_text: "**Alpha** is a `practical` method for studying books.", branch: "retrieved", document_kind: "retrieved", verified: true },
        { page: 2, page_start: 2, page_end: 2, cited_text: "**\nAlpha is a practical method for studying books.", branch: "retrieved", document_kind: "retrieved", verified: true },
        { page: 2, page_start: 2, page_end: 2, cited_text: "Alpha is a practical methodfor studying books.", branch: "retrieved", document_kind: "retrieved", verified: true },
        { page: 3, page_start: 3, page_end: 3, cited_text: "This absent sentence cannot be highlighted.", branch: "retrieved", document_kind: "retrieved", verified: true },
      ],
    }] });
  });
  await page.reload();
  await page.getByRole("tab", { name: "Chat" }).click();
  await expect(page.locator(".message-meta").filter({ hasText: "Whole book (chapter selection failed)" })).toBeVisible();
  await page.getByLabel("PDF page").fill("2");
  await page.getByLabel("PDF page").press("Enter");
  await expect(page.locator(".reader-document .react-pdf__Page__textContent span").filter({ hasText: "Alpha" }).first()).toBeVisible();
  const chips = page.locator(".message-assistant .citation-chip");
  await expect(chips).toHaveCount(5);
  await expect(chips.first()).toHaveAttribute("title", "Alpha is a practical method for studying books.");
  await chips.first().click();
  await expect(page.locator("[data-citation-highlight=true]").first()).toBeVisible();
  const before = await page.evaluate(() => Number(localStorage.getItem("book-study:citation-highlight-fallback-count") || 0));
  await chips.nth(1).click();
  await expect(page.locator("[data-citation-highlight=true]").first()).toBeVisible();
  expect(await page.evaluate(() => Number(localStorage.getItem("book-study:citation-highlight-fallback-count") || 0))).toBe(before);
  await chips.nth(2).click();
  await expect(page.locator("[data-citation-highlight=true]").first()).toBeVisible();
  expect(await page.evaluate(() => Number(localStorage.getItem("book-study:citation-highlight-fallback-count") || 0))).toBe(before);
  await chips.nth(3).click();
  await expect(page.locator("[data-citation-highlight=true]").first()).toBeVisible();
  expect(await page.evaluate(() => Number(localStorage.getItem("book-study:citation-highlight-fallback-count") || 0))).toBe(before);
  await chips.nth(4).click();
  await expect(page.getByLabel("PDF page")).toHaveValue("3");
  await expect.poll(() => page.evaluate(() => Number(localStorage.getItem("book-study:citation-highlight-fallback-count") || 0))).toBe(before + 1);

  const visibleChrome = page.locator(".workspace-header, .reader-toolbar, .tab-list, .chat-compose, .study-language");
  const englishText = (await visibleChrome.allInnerTexts()).join(" ");
  expect(englishText).not.toMatch(/[\u00C0-\u00D6\u00D8-\u00F6\u00F8-\u1EF9]/u);
  const chromeLabels = await visibleChrome.locator("[aria-label], [title], [placeholder]").evaluateAll((nodes) =>
    nodes.flatMap((node) => ["aria-label", "title", "placeholder"].map((name) => node.getAttribute(name) || "")).join(" "));
  expect(chromeLabels).not.toMatch(/[\u00C0-\u00D6\u00D8-\u00F6\u00F8-\u1EF9]/u);

  await openFromBookMenu(page, "Settings");
  const settings = page.getByRole("dialog", { name: "Settings" });
  await expect(settings).toBeVisible();
  expect(await settings.innerText()).not.toMatch(/[\u00C0-\u00D6\u00D8-\u00F6\u00F8-\u1EF9]/u);
  const labels = await settings.locator("[aria-label], [title], [placeholder]").evaluateAll((nodes) =>
    nodes.flatMap((node) => ["aria-label", "title", "placeholder"].map((name) => node.getAttribute(name) || "")).join(" "));
  expect(labels).not.toMatch(/[\u00C0-\u00D6\u00D8-\u00F6\u00F8-\u1EF9]/u);
  const persistedBefore = await (await request.get("/api/settings")).json() as {
    default_ingest_model: string; default_chat_model: string;
  };
  const changedModel = persistedBefore.default_ingest_model === "fake-a" ? "fake-b" : "fake-a";
  await settings.getByLabel("Book analysis").selectOption(changedModel);
  await expect.poll(async () => ((await (await request.get("/api/settings")).json()) as { default_ingest_model: string }).default_ingest_model).toBe(changedModel);
  expect((await request.patch("/api/settings", { data: {
    default_ingest_model: persistedBefore.default_ingest_model, default_chat_model: persistedBefore.default_chat_model } })).ok()).toBeTruthy();
  await settings.getByRole("button", { name: "Close dialog" }).click();
});

test("comprehension check generates only after confirmation, persists attempts, and supports regeneration", async ({ page, request }) => {
  test.setTimeout(90_000);
  const fixture = await (await request.get("/test-fixture.pdf")).body();
  const pdf = Buffer.concat([fixture, Buffer.from("\n%quiz-flow\n")]);
  await page.goto("/");
  await page.locator('input[type="file"]').setInputFiles({
    name: "quiz-flow.pdf", mimeType: "application/pdf", buffer: pdf,
  });
  await page.getByRole("button", { name: "Start reading" }).click();
  await expect(page.getByRole("heading", { name: "quiz-flow" })).toBeVisible();
  const bookId = decodeURIComponent(new URL(page.url()).hash.slice("#/book/".length));
  await page.getByRole("tab", { name: "Chapter" }).click();
  const chapter = page.locator(".chapter-section").filter({ hasText: "Chapter One" }).first();
  await expect(chapter).toBeVisible();
  if (await chapter.locator(".chapter-heading").getAttribute("aria-expanded") !== "true") {
    await chapter.locator(".chapter-heading").click();
  }
  await chapter.getByRole("button", { name: "Check understanding" }).click();
  await expect(chapter.getByText("No questions have been saved for this chapter.", { exact: false })).toBeVisible();
  const chapterIndex = Number((await (await request.get("/api/books/" + bookId + "/study")).json() as {
    chapters: Array<{ idx: number; title: string }>;
  }).chapters.find((item) => item.title.includes("Chapter One"))?.idx);
  expect(Number.isInteger(chapterIndex)).toBeTruthy();
  const quizPath = "/api/books/" + bookId + "/chapters/" + chapterIndex + "/quiz";
  expect((await (await request.get(quizPath)).json() as { generation: unknown }).generation).toBeNull();
  const callsBefore = (await (await request.get("/test-fake-calls")).json() as { tasks: string[] }).tasks;
  expect(callsBefore.filter((task) => task.startsWith("quiz_generate:"))).toHaveLength(0);

  await chapter.getByRole("button", { name: "Review question generation estimate" }).click();
  const estimate = chapter.getByRole("group", { name: "Confirm comprehension-check cost" });
  await expect(estimate).toContainText("claude-sonnet-5-5");
  await expect(estimate).toContainText("Typical cost (estimate):");
  await expect(estimate).toContainText("Conservative cost bound:");
  const estimateResponse = await (await request.get(quizPath + "/estimate")).json() as {
    estimated_cost_usd: number; reservation_bound_usd: number;
  };
  expect(estimateResponse.reservation_bound_usd).toBeGreaterThanOrEqual(estimateResponse.estimated_cost_usd);
  expect((await (await request.get(quizPath)).json() as { generation: unknown }).generation).toBeNull();
  await chapter.getByRole("button", { name: "Confirm generation" }).click();
  await expect(chapter.locator(".quiz-question")).toHaveCount(3);

  await expect(chapter.locator(".quiz-reference")).toHaveCount(0);
  const generated = (await (await request.get(quizPath)).json() as {
    generation: { id: number; questions: Array<{ id: number }>; dropped_count: number };
  }).generation;
  expect(generated.dropped_count).toBe(0);
  const callsAfter = (await (await request.get("/test-fake-calls")).json() as { tasks: string[] }).tasks;
  expect(callsAfter.filter((task) => task.startsWith("quiz_generate:"))).toHaveLength(3);

  const first = chapter.locator(".quiz-question").first();
  await first.getByLabel("Your answer").fill("I remember part of the main idea.");
  await first.getByRole("button", { name: "Grade answer" }).click();
  await expect(first.getByText("Partly.", { exact: false })).toBeVisible();
  await expect(first.locator(".quiz-source blockquote")).toBeVisible();
  await expect(first.getByLabel("Follow-up question:", { exact: false })).toBeVisible();
  await first.getByRole("button", { name: "Save response to Notes" }).click();
  await expect(first.getByRole("button", { name: "Saved to Notes" })).toBeDisabled();
  await first.getByLabel("Follow-up question:", { exact: false }).fill("Because the passage describes the method.");
  await first.getByRole("button", { name: "Answer the follow-up once" }).click();
  await expect(first.getByText("Follow-up answer")).toBeVisible();
  await expect(first.getByRole("button", { name: "Answer the follow-up once" })).toHaveCount(0);
  const second = chapter.locator(".quiz-question").nth(1);
  await second.getByLabel("Your answer").fill("I only understood part of it.");
  await second.getByRole("button", { name: "Grade answer" }).click();
  await expect(second.getByText("Partly.", { exact: false })).toBeVisible();
  await first.locator(".quiz-source .citation-chip").click();
  await expect(page.getByLabel("PDF page")).toHaveValue("2");
  await page.getByRole("tab", { name: "Notes" }).click();
  await page.getByLabel("Filter").selectOption("quiz_answer");
  await expect(page.locator(".notes-row")).toHaveCount(1);
  await expect(page.locator(".notes-row")).toContainText("I remember part of the main idea.");

  await page.reload();
  await page.getByRole("tab", { name: "Chapter" }).click();
  const reopened = page.locator(".chapter-section").filter({ hasText: "Chapter One" }).first();
  if (await reopened.locator(".chapter-heading").getAttribute("aria-expanded") !== "true") {
    await reopened.locator(".chapter-heading").click();
  }
  await reopened.getByRole("button", { name: "Check understanding" }).click();
  await expect(reopened.locator(".quiz-question")).toHaveCount(3);
  await expect(reopened.getByRole("button", { name: "Saved to Notes" })).toBeDisabled();
  const reopenedId = (await (await request.get(quizPath)).json() as { generation: { id: number } }).generation.id;
  expect(reopenedId).toBe(generated.id);
  const callsReopened = (await (await request.get("/test-fake-calls")).json() as { tasks: string[] }).tasks;
  expect(callsReopened.filter((task) => task.startsWith("quiz_generate:"))).toHaveLength(3);

  await reopened.getByRole("button", { name: "Regenerate questions" }).click();
  const regenEstimate = reopened.getByRole("group", { name: "Confirm comprehension-check cost" });
  await expect(regenEstimate).toContainText("claude-sonnet-5-5");
  await expect(regenEstimate).toContainText("Typical cost (estimate):");
  await expect(regenEstimate).toContainText("Conservative cost bound:");
  const beforeRegeneration = (await (await request.get("/test-fake-calls")).json() as { tasks: string[] }).tasks;
  expect(beforeRegeneration.filter((task) => task.startsWith("quiz_generate:"))).toHaveLength(3);
  await reopened.getByRole("button", { name: "Confirm generation" }).click();
  await expect(reopened.locator(".quiz-answer-form")).toHaveCount(3);
  const quizView = reopened.locator(".quiz-view");
  expect(await quizView.innerText()).not.toMatch(/[\u00C0-\u00D6\u00D8-\u00F6\u00F8-\u1EF9]/u);
  const quizLabels = await quizView.locator("[aria-label], [title], [placeholder]").evaluateAll((nodes) =>
    nodes.flatMap((node) => ["aria-label", "title", "placeholder"].map((name) => node.getAttribute(name) || "")).join(" "));
  expect(quizLabels).not.toMatch(/[\u00C0-\u00D6\u00D8-\u00F6\u00F8-\u1EF9]/u);
});
