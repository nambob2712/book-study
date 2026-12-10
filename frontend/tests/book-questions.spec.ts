import { expect, test } from "@playwright/test";

test("printed questions are graded and revisited", async ({ page, request }) => {
  test.setTimeout(120_000);
  const pdf = await (await request.get("/test-book-questions.pdf")).body();

  await page.goto("/");
  await page.locator('input[type="file"]').setInputFiles({
    name: "book-questions-en.pdf", mimeType: "application/pdf",
    buffer: Buffer.concat([pdf, Buffer.from("\n%book-questions-en\n")]),
  });
  await page.getByRole("button", { name: "Start reading" }).click();
  await expect(page.getByRole("heading", { name: "book-questions-en" })).toBeVisible();
  const bookId = decodeURIComponent(new URL(page.url()).hash.slice("#/book/".length));
  const study = await (await request.get(`/api/books/${bookId}/study`)).json() as {
    chapters: Array<{ idx: number; title: string }>;
  };
  const chapterIndex = study.chapters.find((item) => item.title.includes("Chapter One"))?.idx;
  expect(chapterIndex).toBeDefined();
  await expect.poll(async () => {
    const response = await request.get(`/api/books/${bookId}/chapters/${chapterIndex}/book-questions`);
    return (await response.json() as { questions: unknown[] }).questions.length;
  }, { timeout: 30_000 }).toBe(1);
  await page.getByLabel("PDF page").fill("2");
  await page.getByLabel("PDF page").press("Enter");
  await expect(page.getByLabel("PDF page")).toHaveValue("2");
  await page.getByRole("tab", { name: "Chapter", exact: true }).click();
  const chapter = page.locator(".chapter-section").filter({ hasText: "Chapter One" }).first();
  await expect(chapter).toBeVisible();
  await expect(chapter.locator(".chapter-heading")).toHaveAttribute("aria-expanded", "true");
  await chapter.getByRole("button", { name: "The book's questions (1)" }).click();
  const question = chapter.locator(".book-question");
  await expect(question).toHaveCount(1);
  await expect(question.locator("h4")).toHaveText("What does Alpha help with?");
  await expect(question.locator(".quiz-reference")).toHaveCount(0);
  await question.locator(":scope > .citation-chip").click();
  await expect(page.getByLabel("PDF page")).toHaveValue("2");

  await question.getByLabel("Your answer").fill("It is a useful method.");
  await question.getByRole("button", { name: "Grade answer" }).click();
  await expect(page.getByLabel("PDF page")).toHaveValue("2");
  await expect(chapter.locator(".chapter-heading")).toHaveAttribute("aria-expanded", "true");
  await expect(question).toBeVisible();
  await expect(question.locator(".quiz-attempt")).toHaveCount(1);
  await expect(question.locator(".quiz-attempt")).toContainText("The answer addresses part of the idea.");
  await expect(question.locator(".quiz-reference")).toContainText("Alpha helps readers study books carefully.");
  await expect(question.getByRole("button", { name: "Save response to Notes" })).toBeVisible();
  await question.locator(".quiz-source .citation-chip").click();
  await expect(page.getByLabel("PDF page")).toHaveValue("4");
  await expect(page.locator('[data-citation-highlight="true"]').first()).toBeVisible();
  await expect(page.getByRole("tab", { name: "Chapter", exact: true })).toHaveAttribute("data-state", "active");
  await expect(chapter.locator(".chapter-heading")).toHaveAttribute("aria-expanded", "true");
  await expect(question).toBeVisible();
  await expect(question.locator(".quiz-attempt")).toContainText("The answer addresses part of the idea.");
  await expect(question.locator(".quiz-reference")).toContainText("Alpha helps readers study books carefully.");
  await expect(question.getByRole("button", { name: "Save response to Notes" })).toBeVisible();
  const graded = await (await request.get(`/api/books/${bookId}/chapters/${chapterIndex}/book-questions`)).json() as {
    questions: Array<{ id: number; attempts: Array<{ id: number; grade: string }> }>;
  };
  expect(graded.questions[0].attempts).toHaveLength(1);
  expect(graded.questions[0].attempts[0].grade).toBe("partly");
  await question.getByRole("button", { name: "Save response to Notes" }).click();
  await page.getByRole("tab", { name: "Notes" }).click();
  await expect(page.locator(".notes-row").filter({ hasText: "Saved book-question answers" })).toHaveCount(1);
  await page.getByRole("tab", { name: "Chapter", exact: true }).click();
  if (await chapter.locator(".chapter-heading").getAttribute("aria-expanded") !== "true") {
    await chapter.locator(".chapter-heading").click();
  }
  if (await chapter.getByRole("button", { name: "The book's questions (1)" }).getAttribute("aria-expanded") !== "true") {
    await chapter.getByRole("button", { name: "The book's questions (1)" }).click();
  }
  await question.getByRole("button", { name: "Answer again" }).click();
  await expect(question.locator(".quiz-reference")).toHaveCount(0);
  await question.getByLabel("Your answer").fill("SOLID: Alpha helps readers study books carefully.");
  await question.getByRole("button", { name: "Grade answer" }).click();
  await expect(question.locator(".quiz-history-dot")).toHaveCount(2);
  await question.locator(".quiz-history-dot").first().click();
  await expect(question.locator(".quiz-attempt-answer")).toHaveText("It is a useful method.");
  const repeated = await (await request.get(`/api/books/${bookId}/chapters/${chapterIndex}/book-questions`)).json() as {
    questions: Array<{ attempts: Array<{ grade: string }> }>;
  };
  expect(repeated.questions[0].attempts.map((attempt) => attempt.grade)).toEqual(["partly", "correct"]);
  await page.getByRole("tab", { name: "Practice" }).click();
  const afterPractice = await (await request.get(`/api/books/${bookId}/practice`)).json() as { total_count: number };
  expect(afterPractice.total_count).toBe(0);
});
