import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

async function openFromBookMenu(page: Page, name: string): Promise<void> {
  await page.getByRole("button", { name: /Tùy chọn sách|Book options/ }).click();
  await page.getByRole("menuitem", { name }).click();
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
  await expect(page.getByRole("toolbar", { name: "Hành động với đoạn đã chọn" })).toBeVisible();
}

test("thêm sách, chat, mở trích dẫn và giữ lịch sử sau khi tải lại", async ({ page, request }) => {
  test.setTimeout(90_000);
  const fixture = await request.get("/test-fixture.pdf");
  expect(fixture.ok()).toBeTruthy();
  const pdf = await fixture.body();

  await page.goto("/");
  await expect(page.getByText("Chưa có sách")).toBeVisible();
  await page.locator('input[type="file"]').setInputFiles({
    name: "study-book.pdf", mimeType: "application/pdf", buffer: pdf,
  });
  await expect(page.getByText("AI sẽ đọc 2 / 4 trang")).toBeVisible();
  await expect(page.getByText("Ước tính", { exact: false })).toBeVisible();
  await page.screenshot({ path: "/tmp/book-study-add.png", fullPage: true });
  await page.getByRole("button", { name: "Bắt đầu đọc" }).click();
  await expect(page.getByRole("heading", { name: "study-book" })).toBeVisible();
  await expect(page.getByText("Cover", { exact: true })).toBeVisible();

  await page.getByLabel("Trang PDF").fill("2");
  await page.getByLabel("Trang PDF").press("Enter");
  await expect(page.getByText("Alpha is a practical method for studying books.", { exact: false }).first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Giải thích trang này" })).toBeEnabled({ timeout: 30000 });
  await page.getByRole("button", { name: "Giải thích trang này" }).click();
  await expect(page.getByText("Alpha is explained on", { exact: false })).toBeVisible({ timeout: 30000 });
  await expect(page.locator(".unverified-citation", { hasText: "PDF 4" })).toHaveAttribute("title", "Chưa xác minh");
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
  await page.getByRole("button", { name: "Đánh dấu Vàng" }).click();
  await expect(page.locator(".annotation-region")).toHaveCount(1);
  const annotationsResponse = await request.get("/api/books/" + bookId + "/annotations");
  expect(annotationsResponse.ok()).toBeTruthy();
  const highlighted = ((await annotationsResponse.json()) as { annotations: Array<{
    id: number; kind: string; color: string; rects: Array<{ x: number; y: number; width: number; height: number }>;
  }> }).annotations.find((item) => item.kind === "highlight");
  expect(highlighted).toBeTruthy();
  expect(highlighted?.rects[0].width).toBeGreaterThan(0);
  const originalWidth = await page.locator(".reader-document .react-pdf__Page").evaluate((element) => element.getBoundingClientRect().width);
  await page.getByRole("button", { name: "Phóng to" }).click();
  await expect.poll(async () => page.locator(".reader-document .react-pdf__Page").evaluate((element) => element.getBoundingClientRect().width)).toBeGreaterThan(originalWidth);
  const alignment = await page.locator(".annotation-region").first().evaluate((element) => {
    const mark = element.getBoundingClientRect();
    const pdf = document.querySelector(".reader-document .react-pdf__Page")!.getBoundingClientRect();
    return { x: (mark.left - pdf.left) / pdf.width, y: (mark.top - pdf.top) / pdf.height };
  });
  expect(Math.abs(alignment.x - highlighted!.rects[0].x)).toBeLessThan(0.01);
  expect(Math.abs(alignment.y - highlighted!.rects[0].y)).toBeLessThan(0.01);

  await selectPdfText(page, "method");
  await page.getByRole("button", { name: "Ghi chú", exact: true }).click();
  await page.getByLabel("Ghi chú cho đoạn đã chọn").fill("Ý cần nhớ khi ôn tập.");
  await page.getByRole("button", { name: "Màu ghi chú Xanh dương" }).click();
  await page.getByRole("button", { name: "Lưu ghi chú" }).click();
  await expect(page.locator(".annotation-note-marker")).toHaveCount(1);
  await page.getByRole("button", { name: "Lưu vào Ghi chú" }).click();
  await expect(page.getByRole("button", { name: "Đã lưu vào Ghi chú" })).toBeDisabled();
  await page.getByRole("tab", { name: "Ghi chú" }).click();
  await expect(page.locator(".notes-row")).toHaveCount(3);
  await page.getByLabel("Lọc").selectOption("chat_answer");
  await expect(page.locator(".notes-row")).toHaveCount(1);
  await page.getByLabel("Lọc").selectOption("all");
  await page.getByLabel("Tìm trong ghi chú").fill("Ý cần nhớ");
  await expect(page.locator(".notes-row")).toHaveCount(1);
  await page.getByLabel("Tìm trong ghi chú").fill("");
  await page.locator(".notes-row").filter({ hasText: "Câu trả lời đã lưu" }).getByRole("button", { name: "Mở trang" }).click();
  await expect(page.locator(".reader-page-flash")).toBeVisible();
  await page.locator(".notes-row").filter({ hasText: "Alpha is a practical" }).getByRole("button", { name: "Mở trang" }).click();
  await expect(page.locator(".annotation-flash")).toBeVisible();
  await page.screenshot({ path: "/tmp/book-study-annotations.png", fullPage: true });
  await page.getByRole("button", { name: "Thu nhỏ" }).click();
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
  await page.getByRole("button", { name: /Mở đánh dấu: Alpha is a practical/ }).first().click();
  await page.getByRole("button", { name: "Đổi sang màu Xanh lá" }).click();
  await expect.poll(async () => {
    const response = await request.get("/api/books/" + bookId + "/annotations");
    const rows = (await response.json()) as { annotations: Array<{ id: number; color: string }> };
    return rows.annotations.find((item) => item.id === highlighted!.id)?.color;
  }).toBe("green");
  await page.getByRole("button", { name: "Xóa đánh dấu" }).click();
  await expect(page.getByRole("button", { name: /Mở đánh dấu: Alpha is a practical/ })).toHaveCount(0);
  await page.getByRole("separator", { name: "Thay đổi độ rộng khung" }).press("ArrowRight");
  await expect(page.locator(".workspace-split")).toHaveAttribute("style", /58%/);
  await page.reload();
  await expect(page.getByRole("tab", { name: "Ghi chú" })).toHaveAttribute("aria-selected", "true");
  await expect(page.locator(".workspace-split")).toHaveAttribute("style", /58%/);
  await page.getByRole("tab", { name: "Ghi chú" }).click();
  await expect(page.locator(".notes-row")).toHaveCount(2);
  await expect(page.getByText("Ý cần nhớ khi ôn tập.")).toBeVisible();
  await page.locator(".notes-row").filter({ hasText: "Ý cần nhớ khi ôn tập." }).getByRole("button", { name: "Sửa" }).click();
  await page.getByLabel("Nội dung ghi chú").fill("Ý đã chỉnh sửa.");
  await page.getByRole("button", { name: "Lưu thay đổi" }).click();
  await expect(page.getByText("Ý đã chỉnh sửa.")).toBeVisible();
  await page.getByRole("tab", { name: "Trò chuyện" }).click();
  await expect(page.getByRole("button", { name: "Tóm tắt chương này" })).toBeEnabled({ timeout: 30000 });
  await expect(page.getByRole("button", { name: "Vấn đề cốt lõi là gì?" })).toBeEnabled({ timeout: 30000 });
  const callsBeforeMap = (await (await request.get("/test-fake-calls")).json() as { chat_count: number }).chat_count;
  await page.getByRole("button", { name: "Tóm tắt chương này" }).click();
  await expect(page.getByText("Từ bản đồ học").first()).toBeVisible();
  await page.getByRole("button", { name: "Vấn đề cốt lõi là gì?" }).click();
  await expect(page.getByText("Từ bản đồ học")).toHaveCount(2);
  const callsAfterMap = (await (await request.get("/test-fake-calls")).json() as { chat_count: number }).chat_count;
  expect(callsAfterMap).toBe(callsBeforeMap);

  await page.getByLabel("Trang PDF").fill("3");
  await page.getByLabel("Trang PDF").press("Enter");
  await expect(page.getByLabel("Trang PDF")).toHaveValue("3");
  await page.locator(".chat-history .message-assistant").first().getByRole("button", { name: "PDF 2" }).click();
  await expect(page.getByLabel("Trang PDF")).toHaveValue("2");

  await page.reload();
  await expect(page.getByText("Giải thích trang này.")).toBeVisible();
  await expect(page.getByRole("button", { name: "PDF 2" }).first()).toBeVisible();
  await expect(page.getByLabel("Trang PDF")).toHaveValue("2");
  await page.getByRole("button", { name: "Tùy chọn sách" }).click();
  await page.getByRole("menuitemradio", { name: /fake-b/ }).click();
  await page.getByRole("button", { name: "Tùy chọn sách" }).click();
  await expect(page.getByRole("menuitemradio", { name: /fake-b/ })).toHaveAttribute("aria-checked", "true");
  await page.keyboard.press("Escape");
  await page.reload();
  await page.getByRole("button", { name: "Tùy chọn sách" }).click();
  await expect(page.getByRole("menuitemradio", { name: /fake-b/ })).toHaveAttribute("aria-checked", "true");
  await page.keyboard.press("Escape");
  await page.screenshot({ path: "/tmp/book-study-desktop.png", fullPage: true });

  await page.getByRole("tab", { name: "Chương" }).click();
  await expect(page.getByRole("heading", { name: "Tổng quan cuốn sách" })).toBeVisible();
  await page.screenshot({ path: "/tmp/book-study-overview.png", fullPage: true });
  await expect(page.getByRole("heading", { name: "Chương", exact: true })).toBeVisible();
  await page.screenshot({ path: "/tmp/book-study-chapters.png", fullPage: true });
  await page.locator(".terms-block > summary").click();
  await expect(page.getByRole("heading", { name: "Thuật ngữ", exact: true })).toBeVisible();
  await page.screenshot({ path: "/tmp/book-study-terms.png", fullPage: true });
  await openFromBookMenu(page, "Cài đặt");
  await expect(page.getByRole("dialog", { name: "Cài đặt" })).toBeVisible();
  await page.locator("details.settings-advanced > summary").click();
  await expect(page.getByRole("heading", { name: "Ngân sách API" })).toBeVisible();
  await page.screenshot({ path: "/tmp/book-study-settings.png", fullPage: true });
  await page.getByRole("button", { name: "Đóng hộp thoại" }).click();
  await openFromBookMenu(page, "Chỉnh trang AI đọc");
  await expect(page.getByRole("dialog", { name: "Chỉnh trang AI đọc" })).toBeVisible();
  await expect(page.getByText("AI sẽ đọc 2 / 4 trang.")).toBeVisible();
  await page.screenshot({ path: "/tmp/book-study-edit-pages.png", fullPage: true });
  await page.getByRole("button", { name: "Trang 3, AI sẽ đọc" }).click();
  await page.getByRole("button", { name: "Xem ước tính và xác nhận" }).click();
  await expect(page.getByRole("dialog", { name: "Xác nhận tập trang mới" })).toBeVisible();
  await page.getByRole("button", { name: "Quay lại" }).click();
  await page.getByRole("button", { name: "Đóng hộp thoại" }).click();
  await page.getByRole("tab", { name: "Trò chuyện" }).click();

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByRole("button", { name: "Tùy chọn sách" })).toBeVisible();
  await expect.poll(async () => (await page.locator(".reader-document .react-pdf__Page").boundingBox())?.width ?? 1000).toBeLessThan(390);
  await page.screenshot({ path: "/tmp/book-study-mobile-reader.png", fullPage: true });
  await page.getByRole("button", { name: "Học cùng sách" }).click();
  await expect(page.getByText("Giải thích trang này.")).toBeVisible();
  await page.screenshot({ path: "/tmp/book-study-mobile-study.png", fullPage: true });
  await page.getByRole("tab", { name: "Ghi chú" }).click();
  await expect(page.locator(".notes-row")).toHaveCount(2);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBeTruthy();
  await page.screenshot({ path: "/tmp/book-study-mobile-notes.png", fullPage: true });
  await page.emulateMedia({ colorScheme: "dark" });
  await page.screenshot({ path: "/tmp/book-study-mobile-notes-dark.png", fullPage: true });
  await page.getByRole("tab", { name: "Trò chuyện" }).click();

  await page.screenshot({ path: "/tmp/book-study-mobile-dark.png", fullPage: true });

  await page.getByLabel("Câu hỏi về sách").fill("Explain Alpha on this page. Synthetic interruption question.");
  await page.getByRole("button", { name: "Gửi" }).click();
  await expect(page.getByRole("button", { name: "Thử lại câu hỏi" })).toBeVisible();
  await page.locator(".mobile-switch").getByRole("button", { name: "PDF" }).click();
  await page.getByLabel("Trang PDF").fill("3");
  await page.getByLabel("Trang PDF").press("Enter");
  await page.locator(".mobile-switch").getByRole("button", { name: "Học cùng sách" }).click();
  await expect.poll(async () => {
    const response = await request.get("/api/books/" + bookId + "/messages");
    const rows = (await response.json()) as Array<{ role: string; source_page?: number }>;
    const questions = rows.filter((row) => row.role === "user");
    return questions.length >= 2 ? questions.at(-1)?.source_page : null;
  }).toBe(2);
  await expect(page.getByLabel("Trang PDF")).toHaveValue("3");

  await openFromBookMenu(page, "Chỉnh trang AI đọc");
  await expect(page.getByText("AI sẽ đọc 2 / 4 trang.")).toBeVisible();
  await page.getByRole("button", { name: "Trang 2, AI sẽ đọc" }).click();
  await page.getByRole("button", { name: "Xem ước tính và xác nhận" }).click();
  await expect(page.getByRole("dialog", { name: "Xác nhận tập trang mới" })).toBeVisible();
  await page.getByRole("button", { name: "Lưu tập trang" }).click();
  await expect(page.locator(".unverified-citation", { hasText: "PDF 2" }).first()).toBeVisible();
  await expect(page.getByRole("button", { name: "PDF 2" })).toHaveCount(0);
  await page.getByRole("button", { name: "Thử lại câu hỏi" }).click();
  await expect(page.getByText("Trang nguồn PDF 2 không còn trong tập trang AI đọc.", { exact: false })).toBeVisible();

  const secondFixture = await request.get("/test-fixture-b.pdf");
  expect(secondFixture.ok()).toBeTruthy();
  await page.getByRole("button", { name: "← Thư viện" }).click();
  await page.locator('input[type="file"]').setInputFiles({
    name: "second-book.pdf", mimeType: "application/pdf", buffer: await secondFixture.body(),
  });
  await page.getByRole("button", { name: "Bắt đầu đọc" }).click();
  await expect(page.getByRole("heading", { name: "second-book" })).toBeVisible();
  await page.getByRole("tab", { name: "Ghi chú" }).click();
  await expect(page.getByText("Chưa có ghi chú. Chọn một đoạn trong PDF", { exact: false })).toBeVisible();
  const secondBookId = decodeURIComponent(new URL(page.url()).hash.slice("#/book/".length));
  expect(secondBookId).not.toBe(bookId);
  const secondAnnotations = await request.get("/api/books/" + secondBookId + "/annotations");
  expect((await secondAnnotations.json()).annotations).toHaveLength(0);
  const firstAnnotations = await request.get("/api/books/" + bookId + "/annotations");
  expect((await firstAnnotations.json()).annotations).toHaveLength(2);

  await page.locator(".mobile-switch").getByRole("button", { name: "PDF" }).click();
  await page.getByLabel("Trang PDF").fill("3");
  await page.getByLabel("Trang PDF").press("Enter");
  await page.locator(".mobile-switch").getByRole("button", { name: "Học cùng sách" }).click();
  await page.getByRole("tab", { name: "Trò chuyện" }).click();
  await expect(page.getByRole("button", { name: "Giải thích trang này" })).toBeEnabled({ timeout: 30000 });
  await page.getByLabel("Suy nghĩ sâu").check();
  await page.getByLabel("Câu hỏi về sách").fill("Explain Gamma on this page. Slow stop question.");
  await page.getByRole("button", { name: "Gửi" }).click();
  await expect(page.locator(".chat-status")).toContainText("Đang suy nghĩ");
  await expect.poll(async () => {
    const data = await (await request.get("/test-fake-calls")).json() as { tasks: string[] };
    return data.tasks.includes("chat_deep");
  }).toBe(true);
  await page.getByRole("button", { name: "Dừng" }).click();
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
  await page.getByLabel("Trang PDF").fill("2");
  await page.getByLabel("Trang PDF").press("Enter");
  await page.locator(".mobile-switch").getByRole("button", { name: "Học cùng sách" }).click();
  const retryResponse = page.waitForResponse((response) => response.url().includes("/messages/" + stoppedAssistant.id + "/retry") && response.request().method() === "POST");
  await page.getByRole("button", { name: "Thử lại câu hỏi" }).click();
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
  await page.getByRole("button", { name: "← Thư viện" }).click();
  await page.getByRole("button", { name: "Tùy chọn cho " + secondTitle }).click();
  await page.getByRole("menuitem", { name: "Xoá " + secondTitle + " khỏi thư viện" }).click();
  await page.getByRole("button", { name: "Xoá sách" }).click();
  await expect(page.getByRole("heading", { name: secondTitle })).toHaveCount(0);
  expect((await request.get("/api/books/" + secondBookId)).status()).toBe(404);
});

test("có thể xác nhận xử lý lại PDF với cùng model", async ({ page, request }) => {
  test.setTimeout(90_000);
  const pdf = Buffer.concat([await (await request.get("/test-fixture.pdf")).body(), Buffer.from("\n%reprocess-flow\n")]);
  await page.goto("/");
  await page.locator('input[type="file"]').setInputFiles({
    name: "reprocess-book.pdf", mimeType: "application/pdf", buffer: pdf,
  });
  await page.getByRole("button", { name: "Bắt đầu đọc" }).click();
  await expect(page).toHaveURL(/#\/book\//);
  await openFromBookMenu(page, "Cài đặt");
  const settings = page.getByRole("dialog", { name: "Cài đặt" });
  await settings.locator("details.settings-advanced > summary").click();
  await expect(settings.getByText("Xử lý lại sẽ đọc lại PDF", { exact: false })).toBeVisible();
  const review = settings.getByRole("button", { name: "Xem ước tính và xác nhận" });
  await expect(review).toBeEnabled();
  await review.click();
  const confirmation = page.getByRole("dialog", { name: "Xác nhận xử lý lại" });
  await expect(confirmation).toContainText("Đây không phải chi phí đã phát sinh.");
  await page.screenshot({ path: "/tmp/book-study-reprocess-settings.png", fullPage: true });
});

test("PDF 300 trang synthetic mở vùng đọc ngay và nhận ra sách đã thêm", async ({ page, request }) => {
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
  await expect(page.getByRole("dialog", { name: /Thêm sách/ })).toBeVisible();
  await expect(page.getByText("Ước tính", { exact: false }).first()).toBeVisible();
  const startAt = Date.now();
  await page.getByRole("button", { name: "Bắt đầu đọc" }).click();
  await expect(page.getByRole("heading", { name: "synthetic-300" })).toBeVisible({ timeout: 15000 });
  const workspaceMs = Date.now() - startAt;
  expect(workspaceMs).toBeLessThan(15000);
  await expect(page.getByLabel("Trang PDF")).toBeVisible();
  const bookId = decodeURIComponent(new URL(page.url()).hash.slice("#/book/".length));
  await page.getByRole("button", { name: "← Thư viện" }).click();
  await page.locator('input[type="file"]').setInputFiles({
    name: "synthetic-300.pdf", mimeType: "application/pdf", buffer: pdf,
  });
  await expect(page.getByRole("heading", { name: "synthetic-300" })).toBeVisible({ timeout: 15000 });
  expect(decodeURIComponent(new URL(page.url()).hash.slice("#/book/".length))).toBe(bookId);
  // Radix also mirrors a toast into a short-lived aria-live announcer; assert on the visible toast.
  await expect(page.locator(".toast-root").getByText("Sách này đã có trong thư viện", { exact: false })).toBeVisible();
  console.log("SYNTHETIC_300 prepare_ms=" + prepareMs + " workspace_ms=" + workspaceMs);
});

test("ngân sách gần giới hạn vẫn hiện các số nhất quán", async ({ page, request }) => {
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
    await page.getByRole("button", { name: "Bắt đầu đọc" }).click();
  }
  await openFromBookMenu(page, "Cài đặt");
  await page.locator("details.settings-advanced > summary").click();
  // Used and limit round to cents; the remainder reads "under one cent" so the three figures stay consistent.
  await expect(page.getByText(/Đã tính vào giới hạn/)).toContainText(
    "Đã tính vào giới hạn $2,00 / $2,00; còn tối đa dưới $0,01",
  );
  await page.screenshot({ path: "/tmp/book-study-budget-near-cap.png", fullPage: true });
});

test("Settings hiển thị effort của nhà cung cấp đang chọn", async ({ page, request }) => {
  await page.route("**/api/models", async (route) => {
    const response = await route.fetch();
    const data = await response.json() as { models: Array<Record<string, unknown>> };
    await route.fulfill({ response, json: { ...data, models: data.models.map((model) => ({
      ...model, provider: model.id === "claude-haiku-5-5" ? "anthropic" : "openai",
    })) } });
  });
  let lastRead: Record<string, unknown> = {};
  await page.route("**/api/settings", async (route) => {
    // Saves are answered here too, so the mocked effort values and language stay in place and the real defaults are untouched.
    const reading = route.request().method() === "GET";
    if (reading) lastRead = await (await route.fetch()).json() as Record<string, unknown>;
    const data = lastRead;
    const saved = reading ? {} : route.request().postDataJSON() as Record<string, unknown>;
    await route.fulfill({ status: 200, json: {
      ...data, app_language: "en", default_ingest_model: "claude-haiku-5-5",
      default_chat_model: "claude-haiku-5-5",
      anthropic_effort: { ingest: "low", chat: "medium", deep: "high", router: "high" },
      reasoning_effort: { ingest: "high", chat: "low", deep: "high", router: "none" },
      ...saved, ...(saved.app_language ? {} : { app_language: "en" }),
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

test("English and Vietnamese UI stay separate, with citation highlight and page fallback", async ({ page, request }) => {
  test.setTimeout(90_000);
  const current = await (await request.get("/api/settings")).json() as {
    default_ingest_model: string; default_chat_model: string;
  };
  expect((await request.patch("/api/settings", { data: { ...current, app_language: "en" } })).ok()).toBeTruthy();
  const fixture = await (await request.get("/test-fixture.pdf")).body();
  const pdf = Buffer.concat([fixture, Buffer.from("\n%locale-en-vi\n")]);
  await page.goto("/");
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  const libraryText = await page.locator(".library-page").innerText();
  expect(libraryText).not.toMatch(/[À-ÖØ-öø-ỹ]|\b(?:Thêm|Chưa|Đọc|Thư viện)\b/u);
  await page.locator('input[type="file"]').setInputFiles({
    name: "study-book.pdf", mimeType: "application/pdf", buffer: pdf,
  });
  const addDialog = page.getByRole("dialog", { name: "Add PDF book" });
  const startButton = addDialog.getByRole("button", { name: "Start reading" });
  await expect(addDialog.locator(".thumbnail-reason").filter({ hasText: "Index" }).first()).toBeVisible();
  expect(await addDialog.innerText()).not.toMatch(/[À-ÖØ-öø-ỹ]|\b(?:Trang|Từ trang|Đến trang|Rà trang|Chi phí)\b/u);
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
      content: "Alpha is a practical method for studying books.", scope: "本全体 (章選択に失敗)", citations: [2, 3],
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
  expect(englishText).not.toMatch(/[À-ÖØ-öø-ỹ]|\b(?:Trang|Sau|Trước|Ghi chú|Tổng quan|Chương)\b/u);
  const chromeLabels = await visibleChrome.locator("[aria-label], [title], [placeholder]").evaluateAll((nodes) =>
    nodes.flatMap((node) => ["aria-label", "title", "placeholder"].map((name) => node.getAttribute(name) || "")).join(" "));
  expect(chromeLabels).not.toMatch(/[À-ÖØ-öø-ỹ]|\b(?:Trang|Sau|Trước)\b/u);

  await openFromBookMenu(page, "Settings");
  const settings = page.getByRole("dialog", { name: "Settings" });
  await expect(settings).toBeVisible();
  expect(await settings.innerText()).not.toMatch(/[À-ÖØ-öø-ỹ]/u);
  const labels = await settings.locator("[aria-label], [title], [placeholder]").evaluateAll((nodes) =>
    nodes.flatMap((node) => ["aria-label", "title", "placeholder"].map((name) => node.getAttribute(name) || "")).join(" "));
  expect(labels).not.toMatch(/[À-ÖØ-öø-ỹ]/u);
  const persistedBefore = await (await request.get("/api/settings")).json() as {
    default_ingest_model: string; default_chat_model: string;
  };
  const changedModel = persistedBefore.default_ingest_model === "fake-a" ? "fake-b" : "fake-a";
  // A default model is saved the moment it is picked, so the change survives the language switch as a saved value.
  await settings.getByLabel("Book analysis").selectOption(changedModel);
  await expect.poll(async () => ((await (await request.get("/api/settings")).json()) as { default_ingest_model: string }).default_ingest_model).toBe(changedModel);
  await settings.getByLabel("Language for the interface and new answers").selectOption("vi");
  await expect(page.locator("html")).toHaveAttribute("lang", "vi");
  const vietnameseSettings = page.getByRole("dialog", { name: "Cài đặt" });
  await expect(vietnameseSettings).toBeVisible();
  await expect(vietnameseSettings.getByLabel("Phân tích sách")).toHaveValue(changedModel);
  const persistedAfter = await (await request.get("/api/settings")).json() as {
    default_ingest_model: string; default_chat_model: string;
  };
  expect(persistedAfter.default_ingest_model).toBe(changedModel);
  expect(persistedAfter.default_chat_model).toBe(persistedBefore.default_chat_model);
  expect((await request.patch("/api/settings", { data: {
    default_ingest_model: persistedBefore.default_ingest_model, default_chat_model: persistedBefore.default_chat_model, app_language: "vi" } })).ok()).toBeTruthy();
  expect(await vietnameseSettings.innerText()).not.toMatch(/\b(?:Settings|Providers|Default models|Book analysis|API budget|Request processing|Reference prices)\b/u);
  await vietnameseSettings.getByRole("button", { name: "Đóng hộp thoại" }).click();
  await expect(page.getByRole("tab", { name: "Trò chuyện" })).toBeVisible();
  await expect(page.locator(".message-meta").filter({ hasText: "Toàn bộ sách (không chọn được chương)" })).toBeVisible();
  const vietnameseText = (await visibleChrome.allInnerTexts()).join(" ");
  expect(vietnameseText).not.toMatch(/\b(?:Library|Settings|Overview|Terms|Notes|Quick questions|Think deeper|Original PDF|Ask about this book)\b/u);
  const vietnameseLabels = await visibleChrome.locator("[aria-label], [title], [placeholder]").evaluateAll((nodes) =>
    nodes.flatMap((node) => ["aria-label", "title", "placeholder"].map((name) => node.getAttribute(name) || "")).join(" "));
  expect(vietnameseLabels).not.toMatch(/\b(?:Previous page|Next page|PDF page|Choose chat model|Book question|Highlighted citation)\b/u);

  await page.getByRole("button", { name: "← Thư viện" }).click();
  await expect(page.locator("html")).toHaveAttribute("lang", "vi");
  expect(await page.locator(".library-page").innerText()).not.toMatch(/\b(?:Add book|Read now|Continue|Remove|Recorded cost)\b/u);
  const secondFixture = await (await request.get("/test-fixture-b.pdf")).body();
  const secondPdf = Buffer.concat([secondFixture, Buffer.from("\n%locale-vi-dialog\n")]);
  await page.locator('input[type="file"]').setInputFiles({
    name: "second-book.pdf", mimeType: "application/pdf", buffer: secondPdf,
  });
  const vietnameseAdd = page.getByRole("dialog", { name: "Thêm sách PDF" });
  await expect(vietnameseAdd.locator(".thumbnail-reason").filter({ hasText: "Chỉ mục" }).first()).toBeVisible();
  expect(await vietnameseAdd.innerText()).not.toMatch(/\b(?:Add PDF book|Review pages|Start reading|From page|To page|Estimate for these pages)\b/u);
});

test("legacy stored language is shown as Vietnamese", async ({ page }) => {
  test.setTimeout(90_000);
  await page.route("**/api/models", async (route) => {
    const response = await route.fetch();
    const catalog = await response.json() as { models: Array<Record<string, unknown>> };
    await route.fulfill({ response, json: { ...catalog, models: catalog.models.map((model) =>
      model.id === "fake-b"
        ? { ...model, enabled: false, reason: "Add its key to backend/.env and restart" }
        : model) } });
  });
  await page.route("**/api/settings", async (route) => {
    if (route.request().method() !== "GET") return route.continue();
    const response = await route.fetch();
    const settings = await response.json() as Record<string, unknown>;
    await route.fulfill({ response, json: { ...settings, app_language: "ja" } });
  });
  await page.goto("/");
  await expect(page.locator("html")).toHaveAttribute("lang", "vi");
  await expect(page.locator(".book-card, .library-empty h2").first()).toBeVisible();
  const books = await page.locator(".book-card").count();
  if (books > 0) {
    await page.locator(".book-card").first().getByRole("button", { name: /^Mở / }).click();
  } else {
    await page.locator('input[type="file"]').setInputFiles({
      name: "legacy-language.pdf", mimeType: "application/pdf",
      buffer: await (await page.request.get("/test-fixture.pdf")).body(),
    });
    const start = page.getByRole("button", { name: "Bắt đầu đọc" });
    await expect(start).toBeEnabled({ timeout: 30_000 });
    await start.click();
  }
  await openFromBookMenu(page, "Cài đặt");
  await expect(page.getByLabel("Ngôn ngữ giao diện và câu trả lời mới")).toHaveValue("vi");
  await expect(page.getByRole("dialog", { name: "Cài đặt" })).toContainText("Thêm khóa vào backend/.env rồi khởi động lại");
});

test("kiểm tra mức hiểu chỉ tạo sau xác nhận, lưu bài làm và giữ bộ câu hỏi", async ({ page, request }) => {
  test.setTimeout(90_000);
  const fixture = await (await request.get("/test-fixture.pdf")).body();
  const pdf = Buffer.concat([fixture, Buffer.from("\n%quiz-flow\n")]);
  await page.goto("/");
  await page.locator('input[type="file"]').setInputFiles({
    name: "quiz-flow.pdf", mimeType: "application/pdf", buffer: pdf,
  });
  await page.getByRole("button", { name: "Bắt đầu đọc" }).click();
  await expect(page.getByRole("heading", { name: "quiz-flow" })).toBeVisible();
  const bookId = decodeURIComponent(new URL(page.url()).hash.slice("#/book/".length));
  await page.getByRole("tab", { name: "Chương" }).click();
  const chapter = page.locator(".chapter-section").filter({ hasText: "Chapter One" }).first();
  await expect(chapter).toBeVisible();
  if (await chapter.locator(".chapter-heading").getAttribute("aria-expanded") !== "true") {
    await chapter.locator(".chapter-heading").click();
  }
  await chapter.getByRole("button", { name: "Kiểm tra mức hiểu" }).click();
  await expect(chapter.getByText("Chưa có câu hỏi cho chương này.", { exact: false })).toBeVisible();
  const chapterIndex = Number((await (await request.get("/api/books/" + bookId + "/study")).json() as {
    chapters: Array<{ idx: number; title: string }>;
  }).chapters.find((item) => item.title.includes("Chapter One"))?.idx);
  expect(Number.isInteger(chapterIndex)).toBeTruthy();
  const quizPath = "/api/books/" + bookId + "/chapters/" + chapterIndex + "/quiz";
  expect((await (await request.get(quizPath)).json() as { generation: unknown }).generation).toBeNull();
  const callsBefore = (await (await request.get("/test-fake-calls")).json() as { tasks: string[] }).tasks;
  expect(callsBefore.filter((task) => task.startsWith("quiz_generate:"))).toHaveLength(0);

  await chapter.getByRole("button", { name: "Xem ước tính tạo câu hỏi" }).click();
  const viEstimate = chapter.getByRole("group", { name: "Xác nhận chi phí bài kiểm tra" });
  await expect(viEstimate).toContainText("claude-sonnet-5-5");
  await expect(viEstimate).toContainText("Chi phí thường gặp (ước tính):");
  await expect(viEstimate).toContainText("Trần chi phí dự phòng:");
  const estimateResponse = await (await request.get(quizPath + "/estimate")).json() as {
    estimated_cost_usd: number; reservation_bound_usd: number;
  };
  expect(estimateResponse.reservation_bound_usd).toBeGreaterThanOrEqual(estimateResponse.estimated_cost_usd);
  expect((await (await request.get(quizPath)).json() as { generation: unknown }).generation).toBeNull();
  await chapter.getByRole("button", { name: "Xác nhận tạo câu hỏi" }).click();
  await expect(chapter.locator(".quiz-question")).toHaveCount(3);
  
  await expect(chapter.locator(".quiz-reference")).toHaveCount(0);
  const generated = (await (await request.get(quizPath)).json() as {
    generation: { id: number; questions: Array<{ id: number }>; dropped_count: number };
  }).generation;
  expect(generated.dropped_count).toBe(0);
  const callsAfter = (await (await request.get("/test-fake-calls")).json() as { tasks: string[] }).tasks;
  expect(callsAfter.filter((task) => task.startsWith("quiz_generate:"))).toHaveLength(3);

  const first = chapter.locator(".quiz-question").first();
  await first.getByLabel("Câu trả lời của bạn").fill("Tôi nhớ được một phần của ý chính.");
  await first.getByRole("button", { name: "Chấm câu trả lời" }).click();
  await expect(first.getByText("Một phần.", { exact: false })).toBeVisible();
  await expect(first.locator(".quiz-source blockquote")).toBeVisible();
  await expect(first.getByLabel("Câu hỏi thêm:", { exact: false })).toBeVisible();
  await first.getByRole("button", { name: "Lưu bài làm vào Ghi chú" }).click();
  await expect(first.getByRole("button", { name: "Đã lưu vào Ghi chú" })).toBeDisabled();
  await first.getByLabel("Câu hỏi thêm:", { exact: false }).fill("Vì đoạn đó mô tả phương pháp.");
  await first.getByRole("button", { name: "Trả lời thêm một lần" }).click();
  await expect(first.getByText("Trả lời câu hỏi thêm")).toBeVisible();
  await expect(first.getByRole("button", { name: "Trả lời thêm một lần" })).toHaveCount(0);
  const second = chapter.locator(".quiz-question").nth(1);
  await second.getByLabel("Câu trả lời của bạn").fill("Tôi chỉ hiểu một phần.");
  await second.getByRole("button", { name: "Chấm câu trả lời" }).click();
  await expect(second.getByText("Một phần.", { exact: false })).toBeVisible();
  await first.locator(".quiz-source .citation-chip").click();
  await expect(page.getByLabel("Trang PDF")).toHaveValue("2");
  await page.getByRole("tab", { name: "Ghi chú" }).click();
  await page.getByLabel("Lọc").selectOption("quiz_answer");
  await expect(page.locator(".notes-row")).toHaveCount(1);
  await expect(page.locator(".notes-row")).toContainText("Tôi nhớ được một phần");

  await page.reload();
  await page.getByRole("tab", { name: "Chương" }).click();
  const reopened = page.locator(".chapter-section").filter({ hasText: "Chapter One" }).first();
  if (await reopened.locator(".chapter-heading").getAttribute("aria-expanded") !== "true") {
    await reopened.locator(".chapter-heading").click();
  }
  await reopened.getByRole("button", { name: "Kiểm tra mức hiểu" }).click();
  await expect(reopened.locator(".quiz-question")).toHaveCount(3);
  await expect(reopened.getByRole("button", { name: "Đã lưu vào Ghi chú" })).toBeDisabled();
  const reopenedId = (await (await request.get(quizPath)).json() as { generation: { id: number } }).generation.id;
  expect(reopenedId).toBe(generated.id);
  const callsReopened = (await (await request.get("/test-fake-calls")).json() as { tasks: string[] }).tasks;
  expect(callsReopened.filter((task) => task.startsWith("quiz_generate:"))).toHaveLength(3);

  const currentSettings = await (await request.get("/api/settings")).json() as {
    default_ingest_model: string; default_chat_model: string;
  };
  expect((await request.patch("/api/settings", { data: { ...currentSettings, app_language: "en" } })).ok()).toBeTruthy();
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await page.getByRole("tab", { name: "Chapter" }).click();
  const englishChapter = page.locator(".chapter-section").filter({ hasText: "Chapter One" }).first();
  if (await englishChapter.locator(".chapter-heading").getAttribute("aria-expanded") !== "true") {
    await englishChapter.locator(".chapter-heading").click();
  }
  await englishChapter.getByRole("button", { name: "Check understanding" }).click();
  await expect(englishChapter.getByText("This set uses the previous language.", { exact: false })).toBeVisible();
  await expect(englishChapter.locator(".quiz-question")).toHaveCount(3);
  await expect(englishChapter.locator(".quiz-answer-form")).toHaveCount(0);
  const previousAnswer = englishChapter.locator(".quiz-question").nth(1);
  await expect(previousAnswer.locator(".quiz-source blockquote")).toBeVisible();
  await previousAnswer.getByRole("button", { name: "Save response to Notes" }).click();
  await expect(previousAnswer.getByRole("button", { name: "Saved to Notes" })).toBeDisabled();
  await englishChapter.getByRole("button", { name: "Regenerate questions" }).click();
  const enEstimate = englishChapter.getByRole("group", { name: "Confirm comprehension-check cost" });
  await expect(enEstimate).toContainText("claude-sonnet-5-5");
  await expect(enEstimate).toContainText("Typical cost (estimate):");
  await expect(enEstimate).toContainText("Conservative cost bound:");
  const beforeRegeneration = (await (await request.get("/test-fake-calls")).json() as { tasks: string[] }).tasks;
  expect(beforeRegeneration.filter((task) => task.startsWith("quiz_generate:"))).toHaveLength(3);
  await englishChapter.getByRole("button", { name: "Confirm generation" }).click();
  await expect(englishChapter.getByText("This set uses the previous language.", { exact: false })).toHaveCount(0);
  await expect(englishChapter.locator(".quiz-answer-form")).toHaveCount(3);
  const englishQuiz = englishChapter.locator(".quiz-view");
  expect(await englishQuiz.innerText()).not.toMatch(/[À-ÖØ-öø-ỹ]/u);
  const englishLabels = await englishQuiz.locator("[aria-label], [title], [placeholder]").evaluateAll((nodes) =>
    nodes.flatMap((node) => ["aria-label", "title", "placeholder"].map((name) => node.getAttribute(name) || "")).join(" "));
  expect(englishLabels).not.toMatch(/[À-ÖØ-öø-ỹ]/u);
});
