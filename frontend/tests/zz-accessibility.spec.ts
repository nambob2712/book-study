import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

type Scheme = "light" | "dark";

const l = {
  start: "Start reading", bookMenu: "Book options", settings: "Settings", editPages: "Edit pages AI reads",
  estimate: "Review estimate and confirm", confirmPages: "Confirm new page selection",
  confirmReprocess: "Confirm reprocessing", back: "Back", close: "Close dialog",
  tabs: ["Chat", "Chapter", "Notes", "Practice"],
  quiz: "Check understanding", quizEstimate: "Review question generation estimate", quizConfirm: "Confirm generation",
  answer: "Your answer", grade: "Grade answer", recall: "Free recall",
  recallAnswer: "What do you remember?", compare: "Compare with key points",
  deconstruct: "Deconstruct an example", deconstructEstimate: "Review deconstruction estimate", deconstructConfirm: "Confirm session generation",
  bookQuestions: "The book's questions", studyPane: "Study with this book", saveAttempt: "Save response to Notes",
} as const;

async function check(page: Page, label: string): Promise<void> {
  const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  const serious = result.violations.filter((violation) => violation.impact === "serious" || violation.impact === "critical")
    .map((violation) => ({ id: violation.id, impact: violation.impact,
      nodes: violation.nodes.map((node) => node.target.join(" ")) }));
  expect.soft(serious, label).toEqual([]);
}

async function addFixture(page: Page, pdf: Buffer, name: string, start: string): Promise<void> {
  await page.goto("/");
  await expect(page.locator(".library-loading")).toHaveCount(0);
  await page.locator('input[type="file"]').setInputFiles({ name, mimeType: "application/pdf", buffer: pdf });
  await expect(page.getByRole("dialog")).toBeVisible();
  await expect(page.getByRole("button", { name: start })).toBeEnabled({ timeout: 30_000 });
}

for (const scheme of ["light", "dark"] as Scheme[]) {
  test(`accessible study views in ${scheme} mode`, async ({ page, request }) => {
    test.setTimeout(240_000);
    await page.emulateMedia({ colorScheme: scheme });
    await page.goto("/");
    await expect(page.locator("html")).toHaveAttribute("lang", "en");
    await expect(page.locator(".library-loading")).toHaveCount(0);
    await check(page, "library");

    const fixture = await (await request.get("/test-deconstruct-fixture.pdf")).body();
    const pdf = Buffer.concat([fixture, Buffer.from(`\n%accessibility-${scheme}-${Date.now()}\n`)]);
    await addFixture(page, pdf, `deconstruct-flow-accessibility-${scheme}.pdf`, l.start);
    await check(page, "add-book dialog");
    await page.getByRole("button", { name: l.start }).click();
    await expect(page.locator(".reader-stage")).toBeVisible();
    await check(page, "reader and chat");

    const bookMenu = page.getByRole("button", { name: l.bookMenu });
    await bookMenu.click();
    await page.getByRole("menuitem", { name: l.settings }).click();
    await expect(page.getByRole("dialog", { name: l.settings })).toBeVisible();
    await page.getByRole("dialog", { name: l.settings }).locator("details.settings-advanced > summary").click();
    await check(page, "settings with reprocess");
    await page.getByRole("dialog", { name: l.settings }).getByRole("button", { name: l.estimate }).click();
    await expect(page.getByRole("dialog", { name: l.confirmReprocess })).toBeVisible();
    await check(page, "reprocess confirmation");
    await page.getByRole("dialog", { name: l.confirmReprocess }).getByRole("button", { name: l.back }).click();
    await expect.soft(page.getByRole("dialog", { name: l.settings }).getByRole("button", { name: l.estimate }), "settings confirmation returns focus to estimate").toBeFocused();
    await page.getByRole("dialog", { name: l.settings }).getByRole("button", { name: l.close }).click();
    await expect.soft(bookMenu, "settings returns focus to opener").toBeFocused();

    await bookMenu.click();
    await page.getByRole("menuitem", { name: l.editPages }).click();
    await expect(page.getByRole("dialog", { name: l.editPages })).toBeVisible();
    await expect(page.getByRole("dialog", { name: l.editPages }).locator(".thumbnail-item").first()).toBeVisible();
    await check(page, "edit-pages dialog");
    await page.getByRole("dialog", { name: l.editPages }).locator(".thumbnail-item:not(:disabled)").first().click();
    await page.getByRole("dialog", { name: l.editPages }).getByRole("button", { name: l.estimate }).click();
    await expect(page.getByRole("dialog", { name: l.confirmPages })).toBeVisible();
    await check(page, "edit-pages confirmation");
    await page.getByRole("dialog", { name: l.confirmPages }).getByRole("button", { name: l.back }).click();
    await expect.soft(page.getByRole("dialog", { name: l.editPages }).getByRole("button", { name: l.estimate }), "edit-pages confirmation returns focus to estimate").toBeFocused();
    await page.getByRole("dialog", { name: l.editPages }).getByRole("button", { name: l.close }).click();
    await expect.soft(bookMenu, "edit-pages returns focus to opener").toBeFocused();

    for (const [index, tab] of l.tabs.entries()) {
      await page.getByRole("tab", { name: tab, exact: true }).click();
      await check(page, `study tab ${index + 1}`);
    }
    await page.getByRole("tab", { name: l.tabs[1], exact: true }).click();
    await page.locator(".terms-block > summary").click();
    await check(page, "terms inside the chapter tab");
    await page.getByRole("tab", { name: l.tabs[1], exact: true }).click();
    const chapter = page.locator(".chapter-section").filter({ hasText: "Chapter One" }).first();
    await expect(chapter).toBeVisible({ timeout: 30_000 });
    if (await chapter.locator(".chapter-heading").getAttribute("aria-expanded") !== "true") {
      await chapter.locator(".chapter-heading").click();
    }
    await expect(chapter.getByRole("button", { name: l.recall })).toBeVisible({ timeout: 30_000 });
    await chapter.getByRole("button", { name: l.quiz }).click();
    await check(page, "comprehension check");
    await chapter.getByRole("button", { name: l.quizEstimate }).click();
    await chapter.getByRole("button", { name: l.quizConfirm }).click();
    await expect(chapter.locator(".quiz-question").first()).toBeVisible();
    await chapter.locator(".quiz-question").first().getByLabel(l.answer).fill("Alpha helps readers study.");
    await chapter.locator(".quiz-question").first().getByRole("button", { name: l.grade }).click();
    await expect(chapter.locator(".quiz-result").first()).toBeVisible();
    await check(page, "graded comprehension check");
    await page.getByRole("tab", { name: l.tabs[3], exact: true }).click();
    await expect(page.locator(".practice-row").first()).toBeVisible();
    await check(page, "practice list after grading");
    await page.getByRole("tab", { name: l.tabs[1], exact: true }).click();
    await chapter.locator(".quiz-question").first().getByRole("button", { name: l.saveAttempt }).click();
    await page.getByRole("tab", { name: l.tabs[2], exact: true }).click();
    await expect(page.locator(".notes-row").first()).toBeVisible();
    await check(page, "notes with a saved answer");
    await page.getByRole("tab", { name: l.tabs[1], exact: true }).click();

    await chapter.getByRole("button", { name: l.recall }).click();
    await expect(chapter.getByLabel(l.recallAnswer)).toBeVisible();
    await check(page, "free recall draft");
    await chapter.getByLabel(l.recallAnswer).fill("I remember Alpha.");
    await chapter.getByRole("button", { name: l.compare }).click();
    await expect(chapter.locator(".recall-result")).toBeVisible();
    await check(page, "free recall result");

    await chapter.getByRole("button", { name: l.deconstruct }).click();
    const deconstruct = chapter.locator(".deconstruct-view");
    await expect(deconstruct.locator(".deconstruct-row").first()).toBeVisible();
    await check(page, "deconstruct list");
    await deconstruct.locator(".deconstruct-row").first().click();
    await deconstruct.getByRole("button", { name: l.deconstructEstimate }).click();
    await deconstruct.getByRole("button", { name: l.deconstructConfirm }).click();
    await expect(deconstruct.locator(".deconstruct-session")).toBeVisible();
    await check(page, "deconstruct session");

    await page.setViewportSize({ width: 375, height: 812 });
    await page.getByRole("button", { name: l.studyPane }).click();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBeTruthy();
    expect(await page.locator(".tab-list").evaluate((element) => element.scrollWidth <= element.clientWidth)).toBeTruthy();
    await check(page, "narrow study panel");
    await page.setViewportSize({ width: 1100, height: 800 });
    await page.getByRole("separator").press("End");
    expect(await page.locator(".tab-list").evaluate((element) => element.scrollWidth <= element.clientWidth)).toBeTruthy();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBeTruthy();

    const questionsPdf = await (await request.get("/test-book-questions.pdf")).body();
    const questions = Buffer.concat([questionsPdf, Buffer.from(`\n%accessibility-questions-${scheme}-${Date.now()}\n`)]);
    await addFixture(page, questions, `accessibility-questions-${scheme}.pdf`, l.start);
    await check(page, "add-book dialog with an existing library");
    await page.getByRole("button", { name: l.start }).click();
    await page.getByRole("tab", { name: l.tabs[1], exact: true }).click();
    const questionChapter = page.locator(".chapter-section").filter({ hasText: "Chapter One" }).first();
    await expect(questionChapter).toBeVisible({ timeout: 30_000 });
    if (await questionChapter.locator(".chapter-heading").getAttribute("aria-expanded") !== "true") {
      await questionChapter.locator(".chapter-heading").click();
    }
    await expect(questionChapter.getByRole("button", { name: new RegExp(l.bookQuestions) })).toBeVisible({ timeout: 30_000 });
    await questionChapter.getByRole("button", { name: new RegExp(l.bookQuestions) }).click();
    await expect(questionChapter.locator(".book-question")).toBeVisible();
    await check(page, "book questions");
    await questionChapter.locator(".book-question").getByLabel(l.answer).fill("Alpha helps with studying.");
    await questionChapter.locator(".book-question").getByRole("button", { name: l.grade }).click();
    await expect(questionChapter.locator(".book-question .quiz-result")).toBeVisible();
    await check(page, "graded book question");
  });
}
