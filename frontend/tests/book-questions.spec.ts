import { expect, test } from "@playwright/test";

const labels = {
  vi: {
    chapter: "Chương", bookQuestions: "Câu hỏi của sách (1)", answer: "Câu trả lời của bạn",
    grade: "Chấm câu trả lời", again: "Trả lời lại", save: "Lưu bài làm vào Ghi chú",
    notes: "Ghi chú", saved: "Bài câu hỏi sách đã lưu", practice: "Cần luyện lại",
    pdfPage: "Trang PDF", start: "Bắt đầu đọc", feedback: "Câu trả lời mới nêu một phần ý chính.",
  },
  en: {
    chapter: "Chapter", bookQuestions: "The book's questions (1)", answer: "Your answer",
    grade: "Grade answer", again: "Answer again", save: "Save response to Notes",
    notes: "Notes", saved: "Saved book-question answers", practice: "Practise again",
    pdfPage: "PDF page", start: "Start reading", feedback: "The answer addresses part of the idea.",
  },
} as const;

test("printed questions are graded and revisited in Vietnamese and English", async ({ page, request }) => {
  test.setTimeout(180_000);
  const defaults = await (await request.get("/api/settings")).json() as {
    default_ingest_model: string; default_chat_model: string;
  };
  const pdf = await (await request.get("/test-book-questions.pdf")).body();

  for (const language of ["vi", "en"] as const) {
    const l = labels[language];
    const settings = await request.patch("/api/settings", { data: {
      default_ingest_model: defaults.default_ingest_model,
      default_chat_model: defaults.default_chat_model,
      app_language: language,
    } });
    expect(settings.ok()).toBeTruthy();
    await page.goto("/");
    await page.locator('input[type="file"]').setInputFiles({
      name: `book-questions-${language}.pdf`, mimeType: "application/pdf",
      buffer: Buffer.concat([pdf, Buffer.from(`\n%book-questions-${language}\n`)]),
    });
    await page.getByRole("button", { name: l.start }).click();
    await expect(page.getByRole("heading", { name: `book-questions-${language}` })).toBeVisible();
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
    await page.getByLabel(l.pdfPage).fill("2");
    await page.getByLabel(l.pdfPage).press("Enter");
    await expect(page.getByLabel(l.pdfPage)).toHaveValue("2");
    await page.getByRole("tab", { name: l.chapter, exact: true }).click();
    const chapter = page.locator(".chapter-section").filter({ hasText: "Chapter One" }).first();
    await expect(chapter).toBeVisible();
    await expect(chapter.locator(".chapter-heading")).toHaveAttribute("aria-expanded", "true");
    await chapter.getByRole("button", { name: l.bookQuestions }).click();
    const question = chapter.locator(".book-question");
    await expect(question).toHaveCount(1);
    await expect(question.locator("h4")).toHaveText("What does Alpha help with?");
    await expect(question.locator(".quiz-reference")).toHaveCount(0);
    await question.locator(":scope > .citation-chip").click();
    await expect(page.getByLabel(l.pdfPage)).toHaveValue("2");

    await question.getByLabel(l.answer).fill("It is a useful method.");
    await question.getByRole("button", { name: l.grade }).click();
    await expect(page.getByLabel(l.pdfPage)).toHaveValue("2");
    await expect(chapter.locator(".chapter-heading")).toHaveAttribute("aria-expanded", "true");
    await expect(question).toBeVisible();
    await expect(question.locator(".quiz-attempt")).toHaveCount(1);
    await expect(question.locator(".quiz-attempt")).toContainText(l.feedback);
    await expect(question.locator(".quiz-reference")).toContainText("Alpha helps readers study books carefully.");
    await expect(question.getByRole("button", { name: l.save })).toBeVisible();
    await question.locator(".quiz-source .citation-chip").click();
    await expect(page.getByLabel(l.pdfPage)).toHaveValue("4");
    await expect(page.locator('[data-citation-highlight="true"]').first()).toBeVisible();
    await expect(page.getByRole("tab", { name: l.chapter, exact: true })).toHaveAttribute("data-state", "active");
    await expect(chapter.locator(".chapter-heading")).toHaveAttribute("aria-expanded", "true");
    await expect(question).toBeVisible();
    await expect(question.locator(".quiz-attempt")).toContainText(l.feedback);
    await expect(question.locator(".quiz-reference")).toContainText("Alpha helps readers study books carefully.");
    await expect(question.getByRole("button", { name: l.save })).toBeVisible();
    const graded = await (await request.get(`/api/books/${bookId}/chapters/${chapterIndex}/book-questions`)).json() as {
      questions: Array<{ id: number; attempts: Array<{ id: number; grade: string }> }>;
    };
    expect(graded.questions[0].attempts).toHaveLength(1);
    expect(graded.questions[0].attempts[0].grade).toBe("partly");
    await question.getByRole("button", { name: l.save }).click();
    await page.getByRole("tab", { name: l.notes }).click();
    await expect(page.locator(".notes-row").filter({ hasText: l.saved })).toHaveCount(1);
    await page.getByRole("tab", { name: l.chapter, exact: true }).click();
    if (await chapter.locator(".chapter-heading").getAttribute("aria-expanded") !== "true") {
      await chapter.locator(".chapter-heading").click();
    }
    if (await chapter.getByRole("button", { name: l.bookQuestions }).getAttribute("aria-expanded") !== "true") {
      await chapter.getByRole("button", { name: l.bookQuestions }).click();
    }
    await question.getByRole("button", { name: l.again }).click();
    await expect(question.locator(".quiz-reference")).toHaveCount(0);
    await question.getByLabel(l.answer).fill("SOLID: Alpha helps readers study books carefully.");
    await question.getByRole("button", { name: l.grade }).click();
    await expect(question.locator(".quiz-history-dot")).toHaveCount(2);
    await question.locator(".quiz-history-dot").first().click();
    await expect(question.locator(".quiz-attempt-answer")).toHaveText("It is a useful method.");
    const repeated = await (await request.get(`/api/books/${bookId}/chapters/${chapterIndex}/book-questions`)).json() as {
      questions: Array<{ attempts: Array<{ grade: string }> }>;
    };
    expect(repeated.questions[0].attempts.map((attempt) => attempt.grade)).toEqual(["partly", "correct"]);
    await page.getByRole("tab", { name: l.practice }).click();
    const afterPractice = await (await request.get(`/api/books/${bookId}/practice`)).json() as { total_count: number };
    expect(afterPractice.total_count).toBe(0);
  }
});
