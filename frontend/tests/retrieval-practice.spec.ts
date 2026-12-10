import { expect, test } from "@playwright/test";
import { join } from "node:path";
import { screenshotDirectory } from "./screenshot-directory";

test.afterEach(async ({ request }) => {
  await request.post("/test-clock", { data: { days_from_now: null } });
});

test("repeat answers, free recall and three-day practice work end-to-end", async ({ page, request }, testInfo) => {
  test.setTimeout(120_000);
  const screenshotDir = screenshotDirectory(testInfo, "../test-results/evidence/active-recall/");
  const pdf = await (await request.get("/test-fixture.pdf")).body();

  await request.post("/test-clock", { data: { days_from_now: null } });
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("/");
  await page.locator('input[type="file"]').setInputFiles({
    name: "recall-en.pdf", mimeType: "application/pdf",
    buffer: Buffer.concat([pdf, Buffer.from("\n%retrieval-en\n")]),
  });
  await page.getByRole("button", { name: "Start reading" }).click();
  await expect(page.getByRole("heading", { name: "recall-en" })).toBeVisible();
  const bookId = decodeURIComponent(new URL(page.url()).hash.slice("#/book/".length));
  await page.getByRole("tab", { name: "Chapter", exact: true }).click();
  const chapter = page.locator(".chapter-section").filter({ hasText: "Chapter One" }).first();
  await expect(chapter).toBeVisible();
  if (await chapter.locator(".chapter-heading").getAttribute("aria-expanded") !== "true") {
    await chapter.locator(".chapter-heading").click();
  }
  await expect(chapter.getByRole("button", { name: "Free recall" })).toBeVisible({ timeout: 30_000 });
  await chapter.getByRole("button", { name: "Check understanding" }).click();
  await chapter.getByRole("button", { name: "Review question generation estimate" }).click();
  await chapter.getByRole("button", { name: "Confirm generation" }).click();
  await expect(chapter.locator(".quiz-question")).toHaveCount(3);

  const first = chapter.locator(".quiz-question").first();
  await first.getByLabel("Your answer").fill("I recall part of Alpha.");
  await first.getByRole("button", { name: "Grade answer" }).click();
  await expect(first.locator(".quiz-attempt")).toHaveCount(1);
  await first.getByRole("button", { name: "Answer again" }).click();
  await expect(first.getByText("I recall part of Alpha.")).toBeHidden();
  await first.getByLabel("Your answer").fill("I remember another part of Alpha.");
  await first.getByRole("button", { name: "Grade answer" }).click();
  await expect(first.locator(".quiz-attempt")).toContainText("another part of Alpha");
  await expect(first.locator(".quiz-history")).toBeVisible();
  await expect(first.locator(".quiz-history-dot").first()).toContainText("1 ·");
  await first.locator(".quiz-history-dot").first().click();
  await first.getByLabel(/Follow-up question:/).fill("SOLID the method can be checked.");
  await first.getByRole("button", { name: "Answer the follow-up once" }).click();
  await expect(first.locator(".quiz-result")).toContainText("SOLID the method can be checked.");
  const chapterIndex = Number((await (await request.get(`/api/books/${bookId}/study`)).json() as {
    chapters: Array<{ idx: number; title: string }>;
  }).chapters.find((item) => item.title.includes("Chapter One"))?.idx);
  const quiz = (await (await request.get(`/api/books/${bookId}/chapters/${chapterIndex}/quiz`)).json() as {
    generation: { questions: Array<{ id: number; question: string;
      attempts: Array<{ id: number; answer: string; parent_attempt_id: number | null }> }> };
  }).generation;
  expect(quiz.questions[0].attempts.map((attempt) => attempt.answer)).toEqual([
    "I recall part of Alpha.", "I remember another part of Alpha.", "SOLID the method can be checked.",
  ]);
  expect(quiz.questions[0].attempts[2].parent_attempt_id).toBe(quiz.questions[0].attempts[0].id);
  const second = chapter.locator(".quiz-question").nth(1);
  await second.getByLabel("Your answer").fill("Still learning Beta.");
  await second.getByRole("button", { name: "Grade answer" }).click();
  await expect(second.locator(".quiz-attempt")).toHaveCount(1);
  await page.reload();
  await page.getByRole("tab", { name: "Chapter", exact: true }).click();
  if (await chapter.locator(".chapter-heading").getAttribute("aria-expanded") !== "true") {
    await chapter.locator(".chapter-heading").click();
  }
  await chapter.getByRole("button", { name: "Check understanding" }).click();
  await expect(first.locator(".quiz-result")).toContainText("SOLID the method can be checked.");
  await expect(first.locator(".quiz-history-dot").first()).toHaveAttribute("aria-pressed", "true");
  const nowQueue = await (await request.get(`/api/books/${bookId}/practice`)).json() as {
    not_solid: Array<{ question_id: number }>;
  };
  expect(nowQueue.not_solid.map((item) => item.question_id)).toEqual([quiz.questions[1].id]);

  for (const scheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: scheme });
    await page.screenshot({ path: join(screenshotDir, `quiz-${scheme}.png`), fullPage: true, animations: "disabled" });
  }
  await page.emulateMedia({ colorScheme: "light" });

  await chapter.getByRole("button", { name: "Free recall" }).click();
  await expect(chapter.getByRole("heading", { name: "Summary" })).toBeHidden();
  await expect(chapter.getByRole("heading", { name: "Key points" })).toBeHidden();
  await chapter.getByLabel("What do you remember?").fill("I only remember Alpha.");
  await chapter.getByRole("button", { name: "Compare with key points" }).click();
  await expect(chapter.getByRole("heading", { name: "Key point comparison" })).toBeVisible();
  await expect(chapter.locator(".recall-points li")).toHaveCount(1);
  await expect(chapter.locator(".recall-points .citation-chip")).toBeVisible();
  const pdfPage = page.getByLabel("PDF page");
  await pdfPage.fill("3");
  await pdfPage.press("Enter");
  await expect(pdfPage).toHaveValue("3");
  await expect(chapter.locator(".chapter-heading")).toHaveAttribute("aria-expanded", "true");
  await expect(chapter.getByRole("heading", { name: "Key point comparison" })).toBeVisible();
  await chapter.locator(".recall-points .citation-chip").first().click();
  await expect(pdfPage).toHaveValue("2");
  await expect(chapter.locator(".chapter-heading")).toHaveAttribute("aria-expanded", "true");
  await expect(chapter.getByRole("heading", { name: "Key point comparison" })).toBeVisible();
  await expect(chapter.locator(".recall-points li")).toHaveCount(1);
  for (const scheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: scheme });
    await page.screenshot({ path: join(screenshotDir, `recall-${scheme}.png`), fullPage: true, animations: "disabled" });
  }
  await page.emulateMedia({ colorScheme: "light" });
  await chapter.getByRole("button", { name: "Recall again" }).click();
  await chapter.getByLabel("What do you remember?").fill("SOLID I remember Alpha.");
  await chapter.getByRole("button", { name: "Compare with key points" }).click();
  await expect(chapter.locator(".recall-recalled")).toBeVisible();

  await page.getByRole("tab", { name: "Practice" }).click();
  const weak = page.locator(".practice-group").first();
  const due = page.locator(".practice-group").nth(1);
  await expect(weak.getByRole("heading", { name: /Not solid yet/ })).toBeVisible();
  await expect(due.getByRole("heading", { name: /Due for review/ })).toBeVisible();
  await expect(weak.locator(".practice-go")).toBeVisible();
  await expect(weak.locator(".practice-row")).toHaveCount(1);
  await expect(due.locator(":scope > .practice-list > .practice-row")).toHaveCount(0);
  expect((await (await request.get(`/api/books/${bookId}/practice`)).json() as { total_count: number }).total_count).toBe(1);
  expect((await request.post("/test-clock", { data: { days_from_now: 4 } })).ok()).toBeTruthy();
  await page.reload();
  await page.getByRole("tab", { name: "Practice" }).click();
  await expect(weak.locator(".practice-row")).toHaveCount(1);
  await expect(due.locator(":scope > .practice-list > .practice-row")).toHaveCount(2);
  for (const scheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: scheme });
    await page.screenshot({ path: join(screenshotDir, `practice-${scheme}.png`), fullPage: true, animations: "disabled" });
  }
  await page.emulateMedia({ colorScheme: "light" });
  await weak.locator(".practice-open").click();
  await expect(page.getByRole("tab", { name: "Chapter", exact: true })).toHaveAttribute("data-state", "active");
  await expect(chapter.locator(".quiz-question").nth(1).locator("h4")).toHaveText(quiz.questions[1].question);
  await page.getByRole("tab", { name: "Practice" }).click();
  await due.locator(":scope > .practice-list > .practice-row").filter({ hasText: "Chapter One" })
    .locator(".practice-open").click();
  await expect(page.getByRole("tab", { name: "Chapter", exact: true })).toHaveAttribute("data-state", "active");
  await expect(chapter.getByLabel("What do you remember?")).toBeVisible();
  await page.getByRole("tab", { name: "Practice" }).click();
  const dueQuestion = due.locator(":scope > .practice-list > .practice-row").filter({ hasText: quiz.questions[0].question });
  const reminder = dueQuestion.getByRole("button", { name: "Solid, stop reminding" });
  await reminder.click();
  await expect(due.locator(":scope > .practice-list > .practice-row")).toHaveCount(1);
  await page.getByRole("button", { name: "Turn reminders back on" }).first().click();
  await expect(due.locator(":scope > .practice-list > .practice-row")).toHaveCount(2);
  await page.goto("/");
  await expect(page.locator(".book-card").filter({ hasText: "recall-en" })).toContainText("3 to review");
  expect((await (await request.get(`/api/books/${bookId}`)).json() as { practice_count: number }).practice_count).toBe(3);
});
