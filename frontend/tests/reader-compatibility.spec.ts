import { expect, test } from "@playwright/test";
import type { APIRequestContext } from "@playwright/test";

async function addFixtureBook(request: APIRequestContext): Promise<{ id: string; title: string }> {
  const fixture = await request.get("/test-fixture.pdf");
  expect(fixture.ok()).toBeTruthy();
  const preparedResponse = await request.post("/api/books/prepare", {
    multipart: { file: { name: "reader-compatibility.pdf", mimeType: "application/pdf", buffer: await fixture.body() } },
  });
  expect(preparedResponse.ok()).toBeTruthy();
  const prepared = await preparedResponse.json() as { token: string; included_pages: number[] };
  const createdResponse = await request.post("/api/books", {
    data: { token: prepared.token, included_pages: prepared.included_pages, ingest_model: "fake-a" },
  });
  expect(createdResponse.ok()).toBeTruthy();
  const created = await createdResponse.json() as { id: string };
  const readerResponse = await request.patch("/api/books/" + created.id + "/reader", { data: { last_page: 1 } });
  expect(readerResponse.ok()).toBeTruthy();
  const bookResponse = await request.get("/api/books/" + created.id);
  expect(bookResponse.ok()).toBeTruthy();
  const book = await bookResponse.json() as { title: string };
  return { id: created.id, title: book.title };
}

test.beforeEach(async ({ request }) => {
  const current = await (await request.get("/api/settings")).json() as {
    default_ingest_model: string; default_chat_model: string;
  };
  const response = await request.patch("/api/settings", { data: {
    default_ingest_model: current.default_ingest_model,
    default_chat_model: current.default_chat_model,
    app_language: "vi",
  } });
  expect(response.ok()).toBeTruthy();
});

test("PDF page text renders when stream async iteration is missing", async ({ page, request }) => {
  const book = await addFixtureBook(request);
  await page.addInitScript(() => {
    Reflect.deleteProperty(ReadableStream.prototype, Symbol.asyncIterator);
    (window as Window & { streamIteratorMissingBeforeApp?: boolean }).streamIteratorMissingBeforeApp =
      typeof ReadableStream.prototype[Symbol.asyncIterator] !== "function";
  });

  // Other tests add books with the same fixture title, so open this test's book by its id.
  await page.goto("/#/book/" + book.id);
  await expect(page.getByRole("heading", { name: book.title })).toBeVisible();
  expect(await page.evaluate(() => (window as Window & { streamIteratorMissingBeforeApp?: boolean }).streamIteratorMissingBeforeApp)).toBe(true);
  expect(await page.evaluate(() => typeof ReadableStream.prototype[Symbol.asyncIterator])).toBe("function");
  await expect(page.locator(".reader-document .react-pdf__Page__textContent")).toContainText("Cover");
  await expect(page.locator(".reader-stage [role='alert']")).toHaveCount(0);
});

test("text-layer failure stays in the reader while study tabs remain usable", async ({ page, request }) => {
  const book = await addFixtureBook(request);
  await page.addInitScript(() => {
    Object.defineProperty(ReadableStream.prototype, Symbol.asyncIterator, {
      configurable: true,
      value: async function* () {
        (window as Window & { streamIteratorFailureCalled?: boolean }).streamIteratorFailureCalled = true;
        throw new Error("Synthetic text-layer failure");
      },
    });
  });

  // Other tests add books with the same fixture title, so open this test's book by its id.
  await page.goto("/#/book/" + book.id);
  await expect(page.locator(".reader-stage [role='alert']")).toContainText("Không mở được trang PDF");
  expect(await page.evaluate(() => (window as Window & { streamIteratorFailureCalled?: boolean }).streamIteratorFailureCalled)).toBe(true);
  await expect(page.getByRole("button", { name: "← Thư viện" })).toBeVisible();
  await page.getByRole("tab", { name: "Ghi chú" }).click();
  await expect(page.getByRole("tab", { name: "Ghi chú" })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByText("Không mở được sách.", { exact: true })).toHaveCount(0);
});

test("turning a page keeps the PDF document and does not request the file again", async ({ page, request }) => {
  const book = await addFixtureBook(request);
  let pdfRequests = 0;
  page.on("request", (event) => {
    if (new URL(event.url()).pathname === "/api/books/" + encodeURIComponent(book.id) + "/pdf") pdfRequests += 1;
  });

  // Other tests add books with the same fixture title, so open this test's book by its id.
  await page.goto("/#/book/" + book.id);
  await expect(page.locator(".reader-document .react-pdf__Page__textContent")).toContainText("Cover");
  expect(pdfRequests).toBeGreaterThan(0);
  await page.locator(".reader-document").evaluate((element) => {
    (window as Window & { readerDocumentBeforeTurn?: Element }).readerDocumentBeforeTurn = element;
  });
  const requestsBeforeTurn = pdfRequests;

  await page.getByRole("button", { name: "Trang sau" }).click();
  await expect(page.locator(".reader-document .react-pdf__Page__textContent")).toContainText("Alpha is a practical");
  expect(await page.locator(".reader-document").evaluate((element) =>
    element === (window as Window & { readerDocumentBeforeTurn?: Element }).readerDocumentBeforeTurn)).toBe(true);
  expect(pdfRequests).toBe(requestsBeforeTurn);
});

test("rendered PDF text stays unchanged while the reader is idle", async ({ page, request }) => {
  const book = await addFixtureBook(request);
  // Other tests add books with the same fixture title, so open this test's book by its id.
  await page.goto("/#/book/" + book.id);
  await expect(page.locator(".reader-document .react-pdf__Page__textContent")).toContainText("Cover");
  await expect(page.locator(".reader-document .react-pdf__Page__textContent span").first()).toBeVisible();
  await expect(page.locator(".reader-document .react-pdf__Page__textContent .endOfContent")).toHaveCount(1);

  const idle = await page.evaluate(async () => {
    const reader = document.querySelector(".reader-document");
    const textLayer = reader?.querySelector(".react-pdf__Page__textContent");
    if (!reader || !textLayer) throw new Error("PDF text layer is missing");
    const initialText = textLayer.textContent?.trim() ?? "";
    const initialSpans = textLayer.querySelectorAll("span").length;
    let mutations = 0;
    const observer = new MutationObserver((records) => { mutations += records.length; });
    observer.observe(reader, { childList: true, subtree: true });
    await new Promise<void>((resolve) => window.setTimeout(() => resolve(), 1500));
    observer.disconnect();
    const currentReader = document.querySelector(".reader-document");
    const currentTextLayer = currentReader?.querySelector(".react-pdf__Page__textContent");
    return {
      initialText, initialSpans, mutations,
      sameReader: currentReader === reader,
      sameTextLayer: currentTextLayer === textLayer,
      finalText: currentTextLayer?.textContent?.trim() ?? "",
      finalSpans: currentTextLayer?.querySelectorAll("span").length ?? 0,
    };
  });
  expect(idle.initialText).toContain("Cover");
  expect(idle.initialSpans).toBeGreaterThan(0);
  expect(idle.mutations).toBe(0);
  expect(idle.sameReader).toBe(true);
  expect(idle.sameTextLayer).toBe(true);
  expect(idle.finalText).toContain("Cover");
  expect(idle.finalSpans).toBeGreaterThan(0);
});
