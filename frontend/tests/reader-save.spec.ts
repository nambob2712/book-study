import { expect, test } from "@playwright/test";
import type { APIRequestContext } from "@playwright/test";

function gate(): { promise: Promise<void>; release: () => void } {
  let release!: () => void;
  const promise = new Promise<void>((resolve) => { release = resolve; });
  return { promise, release };
}

async function addFixtureBook(request: APIRequestContext, tag: string): Promise<string> {
  const fixture = await request.get("/test-fixture.pdf");
  expect(fixture.ok()).toBeTruthy();
  const pdf = Buffer.concat([await fixture.body(), Buffer.from("\n%reader-save-" + tag + "\n")]);
  const preparedResponse = await request.post("/api/books/prepare", {
    multipart: { file: { name: "reader-save.pdf", mimeType: "application/pdf", buffer: pdf } },
  });
  expect(preparedResponse.ok()).toBeTruthy();
  const prepared = await preparedResponse.json() as { token: string; included_pages: number[] };
  const createdResponse = await request.post("/api/books", {
    data: { token: prepared.token, included_pages: prepared.included_pages, ingest_model: "fake-a" },
  });
  expect(createdResponse.ok()).toBeTruthy();
  return (await createdResponse.json() as { id: string }).id;
}

test("the last page survives an immediate reload in ten consecutive jumps", async ({ page, request }) => {
  test.setTimeout(90_000);
  const bookId = await addFixtureBook(request, "reload");
  const readerPath = "/api/books/" + bookId + "/reader";
  let pageThree: { applied: ReturnType<typeof gate>; response: ReturnType<typeof gate> } | null = null;
  await page.route("**" + readerPath, async (route) => {
    const update = JSON.parse(route.request().postData() ?? "{}") as { last_page?: number };
    if (update.last_page !== 3) return route.continue();
    const held = pageThree;
    if (!held) throw new Error("Page 3 request had no test barrier");
    // Hold the response after the server applies page 3. The old queued client
    // cannot send page 2 before the old document unloads; this fails on d031d5d.
    const response = await route.fetch();
    held.applied.release();
    await held.response.promise;
    try { await route.fulfill({ response }); } catch { /* The old document has unloaded. */ }
  });
  await page.goto("/#/book/" + bookId);
  await expect(page.getByLabel("Trang PDF")).toHaveValue("1");

  for (let round = 0; round < 10; round++) {
    pageThree = { applied: gate(), response: gate() };
    const held = pageThree;
    const field = page.getByLabel("Trang PDF");
    await field.fill("3");
    await field.press("Enter");
    await held.applied.promise;
    await expect(field).toHaveValue("3");
    await page.getByRole("button", { name: "Trang trước" }).click();
    await expect(field).toHaveValue("2");
    const navigated = page.waitForEvent("framenavigated");
    const reloaded = page.reload({ waitUntil: "domcontentloaded" });
    try { await navigated; } finally { held.response.release(); }
    await reloaded;
    pageThree = null;
    // The new document may GET before the keepalive PATCH finishes. Verify
    // persistence first, then load again to check the reader's saved position.
    await expect.poll(async () => {
      const response = await request.get("/api/books/" + bookId);
      return (await response.json() as { last_page: number }).last_page;
    }).toBe(2);
    await page.reload({ waitUntil: "domcontentloaded" });
    await expect(page.getByLabel("Trang PDF")).toHaveValue("2");
  }
});

test("Enter followed by blur saves the selected page only once", async ({ page, request }) => {
  const bookId = await addFixtureBook(request, "duplicate");
  const firstApplied = gate();
  const firstResponse = gate();
  let first = true;
  await page.addInitScript(() => {
    const originalFetch = window.fetch.bind(window);
    let firstReaderSave = true;
    window.fetch = async (...args) => {
      const input = args[0];
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const method = args[1]?.method ?? (input instanceof Request ? input.method : "GET");
      const readerSave = method.toUpperCase() === "PATCH" && /\/api\/books\/[^/]+\/reader$/.test(url);
      if (readerSave) {
        const root = document.documentElement;
        root.dataset.readerSavePatchCount = String(Number(root.dataset.readerSavePatchCount ?? "0") + 1);
      }
      const response = await originalFetch(...args);
      if (firstReaderSave && readerSave) {
        firstReaderSave = false;
        const originalJson = response.json.bind(response);
        response.json = async () => {
          const body = await originalJson();
          // The old queue's continuation runs in microtasks before this timer.
          window.setTimeout(() => { document.documentElement.dataset.readerFirstSaveProcessed = "true"; }, 0);
          return body;
        };
      }
      return response;
    };
  });
  await page.route("**/api/books/" + bookId + "/reader", async (route) => {
    const update = JSON.parse(route.request().postData() ?? "{}") as { last_page?: number };
    if (update.last_page !== 3 || !first) return route.continue();
    first = false;
    const response = await route.fetch();
    firstApplied.release();
    await firstResponse.promise;
    await route.fulfill({ response });
  });
  await page.goto("/#/book/" + bookId);
  const field = page.getByLabel("Trang PDF");
  await expect(field).toHaveValue("1");
  await field.fill("3");
  await field.press("Enter");
  await firstApplied.promise;
  await expect(field).toHaveValue("3");
  await field.blur();
  const completed = page.waitForResponse((response) =>
    response.request().method() === "PATCH" && new URL(response.url()).pathname === "/api/books/" + bookId + "/reader");
  firstResponse.release();
  await (await completed).finished();
  await expect.poll(async () => {
    const response = await request.get("/api/books/" + bookId);
    return (await response.json() as { last_page: number }).last_page;
  }).toBe(3);
  await page.waitForFunction(() => document.documentElement.dataset.readerFirstSaveProcessed === "true");
  expect(await page.evaluate(() => Number(document.documentElement.dataset.readerSavePatchCount))).toBe(1);
});
