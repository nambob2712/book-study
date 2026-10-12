# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: zz-keyboard.spec.ts >> study flow remains usable with the keyboard
- Location: tests/zz-keyboard.spec.ts:18:1

# Error details

```
Error: expect(locator).toHaveAttribute(expected) failed

Locator:  getByRole('tab', { name: 'Chương' })
Expected: "true"
Received: "false"
Timeout:  5000ms

Call log:
  - Expect "toHaveAttribute" getByRole('tab', { name: 'Chương' }) with timeout 5000ms
  - waiting for getByRole('tab', { name: 'Chương' })
    14 × locator resolved to <button role="tab" type="button" tabindex="-1" aria-selected="false" data-state="inactive" data-orientation="horizontal" data-radix-collection-item="" id="radix-_r_b_-trigger-chapters" aria-controls="radix-_r_b_-content-chapters">Chương</button>
       - unexpected value "false"

```

```yaml
- tab "Chương"
```

# Test source

```ts
  1  | import { expect, test } from "@playwright/test";
  2  | import type { Locator, Page } from "@playwright/test";
  3  | 
  4  | async function tabUntil(page: Page, target: Locator, direction: "Tab" | "Shift+Tab" = "Tab"): Promise<void> {
  5  |   await expect(target).toBeVisible();
  6  |   for (let index = 0; index < 120; index++) {
  7  |     if (await target.evaluate((element) => document.activeElement === element)) return;
  8  |     await page.keyboard.press(direction);
  9  |   }
  10 |   throw new Error(`Could not reach ${await target.getAttribute("class")} with ${direction}`);
  11 | }
  12 | 
  13 | async function activate(page: Page, target: Locator, direction: "Tab" | "Shift+Tab" = "Tab"): Promise<void> {
  14 |   await tabUntil(page, target, direction);
  15 |   await page.keyboard.press("Enter");
  16 | }
  17 | 
  18 | test("study flow remains usable with the keyboard", async ({ page, request }) => {
  19 |   test.setTimeout(180_000);
  20 |   const settings = await (await request.get("/api/settings")).json() as {
  21 |     default_ingest_model: string; default_chat_model: string;
  22 |   };
  23 |   expect((await request.patch("/api/settings", { data: {
  24 |     default_ingest_model: settings.default_ingest_model,
  25 |     default_chat_model: settings.default_chat_model,
  26 |     app_language: "vi",
  27 |   } })).ok()).toBeTruthy();
  28 | 
  29 |   // Fixture injection precedes the keyboard-only study flow; no native file picker is needed.
  30 |   const fixture = await (await request.get("/test-deconstruct-fixture.pdf")).body();
  31 |   const name = `deconstruct-flow-keyboard-study-${Date.now()}`;
  32 |   await page.goto("/");
  33 |   await page.locator('input[type="file"]').setInputFiles({
  34 |     name: `${name}.pdf`, mimeType: "application/pdf",
  35 |     buffer: Buffer.concat([fixture, Buffer.from(`\n%${name}\n`)]),
  36 |   });
  37 |   await page.getByRole("button", { name: "Bắt đầu đọc" }).click();
  38 |   await page.getByRole("tab", { name: "Chương" }).click();
  39 |   const chapter = page.locator(".chapter-section").filter({ hasText: "Chapter One" }).first();
  40 |   await expect(chapter).toBeVisible({ timeout: 30_000 });
  41 |   await expect(chapter.locator(".chapter-status")).toHaveText("Hoàn tất", { timeout: 30_000 });
  42 |   if (await chapter.locator(".chapter-heading").getAttribute("aria-expanded") !== "true") {
  43 |     await activate(page, chapter.locator(".chapter-heading"));
  44 |   }
  45 |   await expect(chapter.getByRole("button", { name: "Nhớ lại tự do" })).toBeVisible({ timeout: 30_000 });
  46 |   await page.goto("/");
  47 |   await expect(page.locator(".library-loading")).toHaveCount(0);
  48 | 
  49 |   const book = page.locator(".book-row").filter({ hasText: name });
  50 |   await activate(page, book.getByRole("button", { name: /Tiếp tục|Đọc ngay/ }));
  51 |   await expect(page.getByRole("heading", { name })).toBeVisible();
  52 |   await tabUntil(page, page.getByRole("tab", { selected: true }));
  53 |   await page.keyboard.press("Home");
  54 |   await expect(page.getByRole("tab", { name: "Trò chuyện" })).toHaveAttribute("aria-selected", "true");
  55 |   await page.keyboard.press("ArrowRight");
  56 |   await page.keyboard.press("ArrowRight");
> 57 |   await expect(page.getByRole("tab", { name: "Chương" })).toHaveAttribute("aria-selected", "true");
     |                                                           ^ Error: expect(locator).toHaveAttribute(expected) failed
  58 |   if (await chapter.locator(".chapter-heading").getAttribute("aria-expanded") !== "true") {
  59 |     await activate(page, chapter.locator(".chapter-heading"));
  60 |   }
  61 |   await activate(page, chapter.getByRole("button", { name: "Kiểm tra mức hiểu" }));
  62 |   await activate(page, chapter.getByRole("button", { name: "Xem ước tính tạo câu hỏi" }));
  63 |   await activate(page, chapter.getByRole("button", { name: "Xác nhận tạo câu hỏi" }));
  64 |   const first = chapter.locator(".quiz-question").first();
  65 |   await expect(first).toBeVisible();
  66 |   await tabUntil(page, first.getByLabel("Câu trả lời của bạn"));
  67 |   await page.keyboard.type("Alpha helps readers study books.");
  68 |   await activate(page, first.getByRole("button", { name: "Chấm câu trả lời" }));
  69 |   await expect(first.locator(".quiz-result")).toBeVisible();
  70 |   await expect(chapter.locator('.quiz-view > [role="status"]').filter({ hasText: "Đã chấm câu trả lời." })).toHaveCount(1);
  71 | 
  72 |   await activate(page, chapter.getByRole("button", { name: "Nhớ lại tự do" }), "Shift+Tab");
  73 |   await expect(chapter.getByLabel("Bạn nhớ được những gì?")).toBeVisible();
  74 |   await tabUntil(page, chapter.getByLabel("Bạn nhớ được những gì?"));
  75 |   await page.keyboard.type("I remember Alpha.");
  76 |   await activate(page, chapter.getByRole("button", { name: "Đối chiếu với điểm chính" }));
  77 |   await expect(chapter.getByRole("heading", { name: "Đối chiếu điểm chính" })).toBeVisible();
  78 | 
  79 |   await activate(page, chapter.getByRole("button", { name: "Mổ xẻ một ví dụ" }), "Shift+Tab");
  80 |   const deconstruct = chapter.locator(".deconstruct-view");
  81 |   await activate(page, deconstruct.locator(".deconstruct-row").first());
  82 |   await activate(page, deconstruct.getByRole("button", { name: "Xem ước tính mổ xẻ" }));
  83 |   await activate(page, deconstruct.getByRole("button", { name: "Xác nhận tạo phiên" }));
  84 |   await expect(deconstruct.getByText("Bước 1/4")).toBeVisible();
  85 |   for (let step = 1; step <= 4; step++) {
  86 |     await tabUntil(page, deconstruct.locator(".deconstruct-session .quiz-answer-form textarea"));
  87 |     await page.keyboard.type("Alpha is a method from the source.");
  88 |     await activate(page, deconstruct.getByRole("button", { name: "Chấm câu trả lời" }));
  89 |     await expect(deconstruct.locator(".deconstruct-step-nav")).toContainText(`Bước ${step}/4`);
  90 |     await expect(deconstruct.locator(".deconstruct-session .quiz-reference")).toBeVisible();
  91 |     if (step < 4) {
  92 |       await activate(page, deconstruct.getByRole("button", { name: "Bước tiếp" }), "Shift+Tab");
  93 |       await expect(deconstruct.locator(".deconstruct-step-nav")).toContainText(`Bước ${step + 1}/4`);
  94 |     }
  95 |   }
  96 |   await expect(deconstruct.getByRole("heading", { name: "Khái niệm nền tảng cần xem lại" })).toBeVisible();
  97 | });
  98 | 
```