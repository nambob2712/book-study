# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: zz-accessibility.spec.ts >> accessible study views in en and light
- Location: tests/zz-accessibility.spec.ts:51:5

# Error details

```
Error: notes with a saved answer

expect(received).toEqual(expected) // deep equality

- Expected  - 1
+ Received  + 9

- Array []
+ Array [
+   Object {
+     "id": "list",
+     "impact": "serious",
+     "nodes": Array [
+       "ol",
+     ],
+   },
+ ]
```

```
Error: free recall draft

expect(received).toEqual(expected) // deep equality

- Expected  - 1
+ Received  + 9

- Array []
+ Array [
+   Object {
+     "id": "list",
+     "impact": "serious",
+     "nodes": Array [
+       "ol",
+     ],
+   },
+ ]
```

```
Error: free recall result

expect(received).toEqual(expected) // deep equality

- Expected  - 1
+ Received  + 9

- Array []
+ Array [
+   Object {
+     "id": "list",
+     "impact": "serious",
+     "nodes": Array [
+       "ol",
+     ],
+   },
+ ]
```

```
Error: deconstruct list

expect(received).toEqual(expected) // deep equality

- Expected  - 1
+ Received  + 9

- Array []
+ Array [
+   Object {
+     "id": "list",
+     "impact": "serious",
+     "nodes": Array [
+       ".toast-viewport",
+     ],
+   },
+ ]
```

```
Error: deconstruct session

expect(received).toEqual(expected) // deep equality

- Expected  - 1
+ Received  + 9

- Array []
+ Array [
+   Object {
+     "id": "list",
+     "impact": "serious",
+     "nodes": Array [
+       "ol",
+     ],
+   },
+ ]
```

```
Error: narrow study panel

expect(received).toEqual(expected) // deep equality

- Expected  - 1
+ Received  + 9

- Array []
+ Array [
+   Object {
+     "id": "list",
+     "impact": "serious",
+     "nodes": Array [
+       "ol",
+     ],
+   },
+ ]
```

# Page snapshot

```yaml
- generic [ref=f2e2]:
  - generic [ref=f2e3]:
    - main [ref=f2e4]:
      - generic [ref=f2e5]:
        - generic [ref=f2e6]:
          - button "← Library" [ref=f2e7] [cursor=pointer]
          - generic [ref=f2e10]:
            - heading "accessibility-questions-en-light" [level=1] [ref=f2e11]
            - paragraph [ref=f2e12]: 4 pages · Analyzing
        - generic [ref=f2e13]:
          - button "Edit pages AI reads" [ref=f2e14] [cursor=pointer]
          - button "Choose chat model" [ref=f2e15] [cursor=pointer]:
            - generic [ref=f2e16]: Chat model
            - strong [ref=f2e17]: fake-a
            - generic [aria-hidden] [ref=f2e18]: ⌄
          - button "Settings" [ref=f2e19] [cursor=pointer]
      - progressbar "Book processing progress" [ref=f2e20]
      - generic [ref=f2e21]:
        - region "Original PDF" [ref=f2e23]:
          - generic [ref=f2e24]:
            - generic [ref=f2e25]:
              - button "Open chapter list" [ref=f2e26] [cursor=pointer]: Contents
              - generic [ref=f2e28]: Original PDF
            - generic [ref=f2e29]:
              - button "Previous page" [disabled] [ref=f2e30]: ‹
              - generic [ref=f2e31]: PDF page
              - spinbutton "PDF page" [ref=f2e32]: "1"
              - generic [ref=f2e33]: / 4
              - button "Next page" [ref=f2e34] [cursor=pointer]: ›
            - generic [ref=f2e35]:
              - button "Zoom out" [ref=f2e36] [cursor=pointer]: −
              - generic [ref=f2e37]: 100%
              - button "Zoom in" [ref=f2e38] [cursor=pointer]: +
          - generic [ref=f2e39]: Printed page 1 · PDF 1 · Printed page label uncertain
          - region "Original PDF 1/4" [ref=f2e40]:
            - status [ref=f2e41]: PDF page 1/4
            - generic [ref=f2e43]:
              - generic [ref=f2e44]: Cover Small study book with printed exercises
              - group "Highlights and notes on page"
        - separator "Resize panes" [ref=f2e47]
        - region "Study with this book" [ref=f2e49]:
          - generic [ref=f2e50]:
            - tablist "Study content" [ref=f2e51]:
              - tab "Chat" [ref=f2e52] [cursor=pointer]
              - tab "Overview" [ref=f2e53] [cursor=pointer]
              - tab "Chapter" [selected] [ref=f2e54] [cursor=pointer]
              - tab "Terms" [ref=f2e55] [cursor=pointer]
              - tab "Notes" [ref=f2e56] [cursor=pointer]
              - tab "Practise again" [ref=f2e57] [cursor=pointer]
            - tabpanel "Chapter" [ref=f2e58]:
              - generic [ref=f2e59]:
                - text: "Study map language: Unknown"
                - button "View reprocessing estimate" [ref=f2e60] [cursor=pointer]
              - generic [ref=f2e61]:
                - heading "Chapter" [level=2] [ref=f2e62]
                - paragraph [ref=f2e63]: The book structure will appear as it is found. Click a page number to check it.
              - generic [ref=f2e64]:
                - heading [level=3] [ref=f2e65]:
                  - button "Chapter One PDF 2–2 · PDF outline Waiting" [expanded] [ref=f2e66] [cursor=pointer]:
                    - generic [ref=f2e67]:
                      - strong [ref=f2e68]: Chapter One
                      - generic [ref=f2e69]: PDF 2–2 · PDF outline
                    - generic [ref=f2e70]: Waiting
                - generic [ref=f2e71]:
                  - button "Open chapter start" [ref=f2e72] [cursor=pointer]
                  - button "Check understanding" [ref=f2e73] [cursor=pointer]
                  - region "The book's questions" [ref=f2e74]:
                    - button "The book's questions (1)" [expanded] [ref=f2e75] [cursor=pointer]
                    - status [ref=f2e76]: Answer graded. Partly.
                    - generic [ref=f2e77]:
                      - paragraph [ref=f2e78]: Questions and answers appear as printed in the book. The answer appears after grading.
                      - list [ref=f2e79]:
                        - listitem [ref=f2e80]:
                          - generic [ref=f2e81]: Question 1
                          - heading "What does Alpha help with?" [active] [level=4] [ref=f2e82]
                          - button "PDF 2" [ref=f2e83] [cursor=pointer]
                          - group "Attempt history" [ref=f2e84]:
                            - button "Attempt 1 · Partly · Oct 12, 2026" [pressed] [ref=f2e86] [cursor=pointer]: ◐
                          - button "Answer again" [ref=f2e88] [cursor=pointer]
                          - generic [ref=f2e89]:
                            - generic [ref=f2e90]:
                              - paragraph [ref=f2e91]: Your response
                              - paragraph [ref=f2e92]: Alpha helps with studying.
                              - paragraph [ref=f2e93]:
                                - strong [ref=f2e94]: Partly.
                                - text: The answer addresses part of the idea.
                              - button "Save response to Notes" [ref=f2e96] [cursor=pointer]
                            - generic [ref=f2e97]:
                              - generic [ref=f2e98]: "Follow-up question: Why does this happen?"
                              - 'textbox "Follow-up question: Why does this happen?" [ref=f2e99]'
                              - button "Answer the follow-up once" [disabled] [ref=f2e100]
                            - generic [ref=f2e101]:
                              - paragraph [ref=f2e102]:
                                - strong [ref=f2e103]: "Answer in the book:"
                                - text: Alpha helps readers study books carefully.
                              - generic [ref=f2e104]:
                                - paragraph [ref=f2e105]: Answer passage in the book
                                - blockquote [ref=f2e106]: Alpha helps readers study books
                                - button "PDF 4" [ref=f2e107] [cursor=pointer]
                  - button "Deconstruct an example" [ref=f2e108] [cursor=pointer]
                  - paragraph [ref=f2e109]: The summary will appear after this chapter is analyzed.
              - heading [level=3] [ref=f2e111]:
                - button "Chapter Two PDF 3–3 · PDF outline Waiting" [ref=f2e112] [cursor=pointer]:
                  - generic [ref=f2e113]:
                    - strong [ref=f2e114]: Chapter Two
                    - generic [ref=f2e115]: PDF 3–3 · PDF outline
                  - generic [ref=f2e116]: Waiting
              - heading [level=3] [ref=f2e118]:
                - button "Answers to the Practice Questions PDF 4–4 · PDF outline Waiting" [ref=f2e119] [cursor=pointer]:
                  - generic [ref=f2e120]:
                    - strong [ref=f2e121]: Answers to the Practice Questions
                    - generic [ref=f2e122]: PDF 4–4 · PDF outline
                  - generic [ref=f2e123]: Waiting
    - button "Choose PDF" [ref=f2e124]
  - region "Notifications (F8)":
    - list
```

# Test source

```ts
  1   | import AxeBuilder from "@axe-core/playwright";
  2   | import { expect, test } from "@playwright/test";
  3   | import type { Page } from "@playwright/test";
  4   | 
  5   | type Language = "vi" | "en";
  6   | type Scheme = "light" | "dark";
  7   | 
  8   | const labels = {
  9   |   vi: {
  10  |     start: "Bắt đầu đọc", settings: "Cài đặt", editPages: "Chỉnh trang AI đọc",
  11  |     estimate: "Xem ước tính và xác nhận", confirmPages: "Xác nhận tập trang mới",
  12  |     confirmReprocess: "Xác nhận xử lý lại", back: "Quay lại", close: "Đóng hộp thoại",
  13  |     tabs: ["Trò chuyện", "Tổng quan", "Chương", "Thuật ngữ", "Ghi chú", "Cần luyện lại"],
  14  |     quiz: "Kiểm tra mức hiểu", quizEstimate: "Xem ước tính tạo câu hỏi", quizConfirm: "Xác nhận tạo câu hỏi",
  15  |     answer: "Câu trả lời của bạn", grade: "Chấm câu trả lời", recall: "Nhớ lại tự do",
  16  |     recallAnswer: "Bạn nhớ được những gì?", compare: "Đối chiếu với điểm chính",
  17  |     deconstruct: "Mổ xẻ một ví dụ", deconstructEstimate: "Xem ước tính mổ xẻ", deconstructConfirm: "Xác nhận tạo phiên",
  18  |     bookQuestions: "Câu hỏi của sách", studyPane: "Học cùng sách", saveAttempt: "Lưu bài làm vào Ghi chú",
  19  |   },
  20  |   en: {
  21  |     start: "Start reading", settings: "Settings", editPages: "Edit pages AI reads",
  22  |     estimate: "Review estimate and confirm", confirmPages: "Confirm new page selection",
  23  |     confirmReprocess: "Confirm reprocessing", back: "Back", close: "Close dialog",
  24  |     tabs: ["Chat", "Overview", "Chapter", "Terms", "Notes", "Practise again"],
  25  |     quiz: "Check understanding", quizEstimate: "Review question generation estimate", quizConfirm: "Confirm generation",
  26  |     answer: "Your answer", grade: "Grade answer", recall: "Free recall",
  27  |     recallAnswer: "What do you remember?", compare: "Compare with key points",
  28  |     deconstruct: "Deconstruct an example", deconstructEstimate: "Review deconstruction estimate", deconstructConfirm: "Confirm session generation",
  29  |     bookQuestions: "The book's questions", studyPane: "Study with this book", saveAttempt: "Save response to Notes",
  30  |   },
  31  | } as const;
  32  | 
  33  | async function check(page: Page, label: string): Promise<void> {
  34  |   const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  35  |   const serious = result.violations.filter((violation) => violation.impact === "serious" || violation.impact === "critical")
  36  |     .map((violation) => ({ id: violation.id, impact: violation.impact,
  37  |       nodes: violation.nodes.map((node) => node.target.join(" ")) }));
> 38  |   expect.soft(serious, label).toEqual([]);
      |                               ^ Error: narrow study panel
  39  | }
  40  | 
  41  | async function addFixture(page: Page, pdf: Buffer, name: string, start: string): Promise<void> {
  42  |   await page.goto("/");
  43  |   await expect(page.locator(".library-loading")).toHaveCount(0);
  44  |   await page.locator('input[type="file"]').setInputFiles({ name, mimeType: "application/pdf", buffer: pdf });
  45  |   await expect(page.getByRole("dialog")).toBeVisible();
  46  |   await expect(page.getByRole("button", { name: start })).toBeEnabled({ timeout: 30_000 });
  47  | }
  48  | 
  49  | for (const language of ["vi", "en"] as Language[]) {
  50  |   for (const scheme of ["light", "dark"] as Scheme[]) {
  51  |     test(`accessible study views in ${language} and ${scheme}`, async ({ page, request }) => {
  52  |       test.setTimeout(240_000);
  53  |       const l = labels[language];
  54  |       const settings = await (await request.get("/api/settings")).json() as {
  55  |         default_ingest_model: string; default_chat_model: string;
  56  |       };
  57  |       expect((await request.patch("/api/settings", { data: {
  58  |         default_ingest_model: settings.default_ingest_model,
  59  |         default_chat_model: settings.default_chat_model,
  60  |         app_language: language,
  61  |       } })).ok()).toBeTruthy();
  62  |       await page.emulateMedia({ colorScheme: scheme });
  63  |       await page.goto("/");
  64  |       await expect(page.locator("html")).toHaveAttribute("lang", language);
  65  |       await expect(page.locator(".library-loading")).toHaveCount(0);
  66  |       await check(page, "library");
  67  | 
  68  |       const fixture = await (await request.get("/test-deconstruct-fixture.pdf")).body();
  69  |       const pdf = Buffer.concat([fixture, Buffer.from(`\n%accessibility-${language}-${scheme}-${Date.now()}\n`)]);
  70  |       await addFixture(page, pdf, `deconstruct-flow-accessibility-${language}-${scheme}.pdf`, l.start);
  71  |       await check(page, "add-book dialog");
  72  |       await page.getByRole("button", { name: l.start }).click();
  73  |       await expect(page.locator(".reader-stage")).toBeVisible();
  74  |       await check(page, "reader and chat");
  75  | 
  76  |       const settingsTrigger = page.getByRole("button", { name: l.settings });
  77  |       await settingsTrigger.click();
  78  |       await expect(page.getByRole("dialog", { name: l.settings })).toBeVisible();
  79  |       await check(page, "settings with reprocess");
  80  |       await page.getByRole("dialog", { name: l.settings }).getByRole("button", { name: l.estimate }).click();
  81  |       await expect(page.getByRole("dialog", { name: l.confirmReprocess })).toBeVisible();
  82  |       await check(page, "reprocess confirmation");
  83  |       await page.getByRole("dialog", { name: l.confirmReprocess }).getByRole("button", { name: l.back }).click();
  84  |       await expect.soft(page.getByRole("dialog", { name: l.settings }).getByRole("button", { name: l.estimate }), "settings confirmation returns focus to estimate").toBeFocused();
  85  |       await page.getByRole("dialog", { name: l.settings }).getByRole("button", { name: l.close }).click();
  86  |       await expect.soft(settingsTrigger, "settings returns focus to opener").toBeFocused();
  87  | 
  88  |       const editTrigger = page.getByRole("button", { name: l.editPages });
  89  |       await editTrigger.click();
  90  |       await expect(page.getByRole("dialog", { name: l.editPages })).toBeVisible();
  91  |       await expect(page.getByRole("dialog", { name: l.editPages }).locator(".thumbnail-item").first()).toBeVisible();
  92  |       await check(page, "edit-pages dialog");
  93  |       await page.getByRole("dialog", { name: l.editPages }).locator(".thumbnail-item:not(:disabled)").first().click();
  94  |       await page.getByRole("dialog", { name: l.editPages }).getByRole("button", { name: l.estimate }).click();
  95  |       await expect(page.getByRole("dialog", { name: l.confirmPages })).toBeVisible();
  96  |       await check(page, "edit-pages confirmation");
  97  |       await page.getByRole("dialog", { name: l.confirmPages }).getByRole("button", { name: l.back }).click();
  98  |       await expect.soft(page.getByRole("dialog", { name: l.editPages }).getByRole("button", { name: l.estimate }), "edit-pages confirmation returns focus to estimate").toBeFocused();
  99  |       await page.getByRole("dialog", { name: l.editPages }).getByRole("button", { name: l.close }).click();
  100 |       await expect.soft(editTrigger, "edit-pages returns focus to opener").toBeFocused();
  101 | 
  102 |       for (const [index, tab] of l.tabs.entries()) {
  103 |         await page.getByRole("tab", { name: tab, exact: true }).click();
  104 |         await check(page, `study tab ${index + 1}`);
  105 |       }
  106 |       await page.getByRole("tab", { name: l.tabs[2], exact: true }).click();
  107 |       const chapter = page.locator(".chapter-section").filter({ hasText: "Chapter One" }).first();
  108 |       await expect(chapter).toBeVisible({ timeout: 30_000 });
  109 |       if (await chapter.locator(".chapter-heading").getAttribute("aria-expanded") !== "true") {
  110 |         await chapter.locator(".chapter-heading").click();
  111 |       }
  112 |       await expect(chapter.getByRole("button", { name: l.recall })).toBeVisible({ timeout: 30_000 });
  113 |       await chapter.getByRole("button", { name: l.quiz }).click();
  114 |       await check(page, "comprehension check");
  115 |       await chapter.getByRole("button", { name: l.quizEstimate }).click();
  116 |       await chapter.getByRole("button", { name: l.quizConfirm }).click();
  117 |       await expect(chapter.locator(".quiz-question").first()).toBeVisible();
  118 |       await chapter.locator(".quiz-question").first().getByLabel(l.answer).fill("Alpha helps readers study.");
  119 |       await chapter.locator(".quiz-question").first().getByRole("button", { name: l.grade }).click();
  120 |       await expect(chapter.locator(".quiz-result").first()).toBeVisible();
  121 |       await check(page, "graded comprehension check");
  122 |       await page.getByRole("tab", { name: l.tabs[5], exact: true }).click();
  123 |       await expect(page.locator(".practice-row").first()).toBeVisible();
  124 |       await check(page, "practice list after grading");
  125 |       await page.getByRole("tab", { name: l.tabs[2], exact: true }).click();
  126 |       await chapter.locator(".quiz-question").first().getByRole("button", { name: l.saveAttempt }).click();
  127 |       await page.getByRole("tab", { name: l.tabs[4], exact: true }).click();
  128 |       await expect(page.locator(".notes-row").first()).toBeVisible();
  129 |       await check(page, "notes with a saved answer");
  130 |       await page.getByRole("tab", { name: l.tabs[2], exact: true }).click();
  131 | 
  132 |       await chapter.getByRole("button", { name: l.recall }).click();
  133 |       await expect(chapter.getByLabel(l.recallAnswer)).toBeVisible();
  134 |       await check(page, "free recall draft");
  135 |       await chapter.getByLabel(l.recallAnswer).fill("I remember Alpha.");
  136 |       await chapter.getByRole("button", { name: l.compare }).click();
  137 |       await expect(chapter.locator(".recall-result")).toBeVisible();
  138 |       await check(page, "free recall result");
```