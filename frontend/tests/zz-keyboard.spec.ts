import { expect, test } from "@playwright/test";
import type { Locator, Page } from "@playwright/test";

async function tabUntil(page: Page, target: Locator, direction: "Tab" | "Shift+Tab" = "Tab"): Promise<void> {
  await expect(target).toBeVisible();
  for (let index = 0; index < 120; index++) {
    if (await target.evaluate((element) => document.activeElement === element)) return;
    await page.keyboard.press(direction);
  }
  throw new Error(`Could not reach ${await target.getAttribute("class")} with ${direction}`);
}

async function activate(page: Page, target: Locator, direction: "Tab" | "Shift+Tab" = "Tab"): Promise<void> {
  await tabUntil(page, target, direction);
  await page.keyboard.press("Enter");
}

test("study flow remains usable with the keyboard", async ({ page, request }) => {
  test.setTimeout(180_000);
  const settings = await (await request.get("/api/settings")).json() as {
    default_ingest_model: string; default_chat_model: string;
  };
  expect((await request.patch("/api/settings", { data: {
    default_ingest_model: settings.default_ingest_model,
    default_chat_model: settings.default_chat_model,
    app_language: "vi",
  } })).ok()).toBeTruthy();

  // Fixture injection precedes the keyboard-only study flow; no native file picker is needed.
  const fixture = await (await request.get("/test-deconstruct-fixture.pdf")).body();
  const name = `deconstruct-flow-keyboard-study-${Date.now()}`;
  await page.goto("/");
  await page.locator('input[type="file"]').setInputFiles({
    name: `${name}.pdf`, mimeType: "application/pdf",
    buffer: Buffer.concat([fixture, Buffer.from(`\n%${name}\n`)]),
  });
  await page.getByRole("button", { name: "Bắt đầu đọc" }).click();
  await page.getByRole("tab", { name: "Chương" }).click();
  const chapter = page.locator(".chapter-section").filter({ hasText: "Chapter One" }).first();
  await expect(chapter).toBeVisible({ timeout: 30_000 });
  await expect(chapter.locator(".chapter-status")).toHaveText("Hoàn tất", { timeout: 30_000 });
  if (await chapter.locator(".chapter-heading").getAttribute("aria-expanded") !== "true") {
    await activate(page, chapter.locator(".chapter-heading"));
  }
  await expect(chapter.getByRole("button", { name: "Nhớ lại tự do" })).toBeVisible({ timeout: 30_000 });
  await page.goto("/");
  await expect(page.locator(".library-loading")).toHaveCount(0);

  const book = page.locator(".book-row").filter({ hasText: name });
  await activate(page, book.getByRole("button", { name: /Tiếp tục|Đọc ngay/ }));
  await expect(page.getByRole("heading", { name })).toBeVisible();
  const readerPage = page.getByRole("spinbutton", { name: "Trang PDF" });
  const initialPage = await readerPage.inputValue();
  const divider = page.getByRole("separator", { name: "Thay đổi độ rộng khung" });
  const initialSplit = await divider.getAttribute("aria-valuenow");
  if (initialSplit === null) throw new Error("The pane divider has no value");
  const tabs = ["Trò chuyện", "Tổng quan", "Chương", "Thuật ngữ", "Ghi chú", "Cần luyện lại"];
  const expectOnlyTabChanged = async (name: string): Promise<void> => {
    const tab = page.getByRole("tab", { name, exact: true });
    await expect(tab).toBeFocused();
    await expect(tab).toHaveAttribute("aria-selected", "true");
    await expect(readerPage).toHaveValue(initialPage);
    await expect(divider).toHaveAttribute("aria-valuenow", initialSplit);
  };
  await tabUntil(page, page.getByRole("tab", { selected: true }));
  await page.keyboard.press("Home");
  await expectOnlyTabChanged(tabs[0]);
  for (const name of tabs.slice(1)) {
    await page.keyboard.press("ArrowRight");
    await expectOnlyTabChanged(name);
  }
  for (const name of tabs.slice(0, -1).reverse()) {
    await page.keyboard.press("ArrowLeft");
    await expectOnlyTabChanged(name);
  }
  for (const name of tabs.slice(1, 3)) {
    await page.keyboard.press("ArrowRight");
    await expectOnlyTabChanged(name);
  }
  if (await chapter.locator(".chapter-heading").getAttribute("aria-expanded") !== "true") {
    await activate(page, chapter.locator(".chapter-heading"));
  }
  await activate(page, chapter.getByRole("button", { name: "Kiểm tra mức hiểu" }));
  await activate(page, chapter.getByRole("button", { name: "Xem ước tính tạo câu hỏi" }));
  await activate(page, chapter.getByRole("button", { name: "Xác nhận tạo câu hỏi" }));
  const first = chapter.locator(".quiz-question").first();
  await expect(first).toBeVisible();
  await tabUntil(page, first.getByLabel("Câu trả lời của bạn"));
  await page.keyboard.type("Alpha helps readers study books.");
  await activate(page, first.getByRole("button", { name: "Chấm câu trả lời" }));
  await expect(first.locator(".quiz-result")).toBeVisible();
  await expect(chapter.locator('.quiz-view > [role="status"]').filter({ hasText: "Đã chấm câu trả lời." })).toHaveCount(1);

  await activate(page, chapter.getByRole("button", { name: "Nhớ lại tự do" }), "Shift+Tab");
  await expect(chapter.getByLabel("Bạn nhớ được những gì?")).toBeVisible();
  await tabUntil(page, chapter.getByLabel("Bạn nhớ được những gì?"));
  await page.keyboard.type("I remember Alpha.");
  await activate(page, chapter.getByRole("button", { name: "Đối chiếu với điểm chính" }));
  await expect(chapter.getByRole("heading", { name: "Đối chiếu điểm chính" })).toBeVisible();

  await activate(page, chapter.getByRole("button", { name: "Mổ xẻ một ví dụ" }), "Shift+Tab");
  const deconstruct = chapter.locator(".deconstruct-view");
  await activate(page, deconstruct.locator(".deconstruct-row").first());
  await activate(page, deconstruct.getByRole("button", { name: "Xem ước tính mổ xẻ" }));
  await activate(page, deconstruct.getByRole("button", { name: "Xác nhận tạo phiên" }));
  await expect(deconstruct.getByText("Bước 1/4")).toBeVisible();
  for (let step = 1; step <= 4; step++) {
    await tabUntil(page, deconstruct.locator(".deconstruct-session .quiz-answer-form textarea"));
    await page.keyboard.type("Alpha is a method from the source.");
    await activate(page, deconstruct.getByRole("button", { name: "Chấm câu trả lời" }));
    await expect(deconstruct.locator(".deconstruct-step-nav")).toContainText(`Bước ${step}/4`);
    await expect(deconstruct.locator(".deconstruct-session .quiz-reference")).toBeVisible();
    if (step < 4) {
      await activate(page, deconstruct.getByRole("button", { name: "Bước tiếp" }), "Shift+Tab");
      await expect(deconstruct.locator(".deconstruct-step-nav")).toContainText(`Bước ${step + 1}/4`);
    }
  }
  await expect(deconstruct.getByRole("heading", { name: "Khái niệm nền tảng cần xem lại" })).toBeVisible();
});
