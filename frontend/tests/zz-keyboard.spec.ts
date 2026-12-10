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

  // Fixture injection precedes the keyboard-only study flow; no native file picker is needed.
  const fixture = await (await request.get("/test-deconstruct-fixture.pdf")).body();
  const name = `deconstruct-flow-keyboard-study-${Date.now()}`;
  await page.goto("/");
  await page.locator('input[type="file"]').setInputFiles({
    name: `${name}.pdf`, mimeType: "application/pdf",
    buffer: Buffer.concat([fixture, Buffer.from(`\n%${name}\n`)]),
  });
  await page.getByRole("button", { name: "Start reading" }).click();
  await page.getByRole("tab", { name: "Chapter" }).click();
  const chapter = page.locator(".chapter-section").filter({ hasText: "Chapter One" }).first();
  await expect(chapter).toBeVisible({ timeout: 30_000 });
  await expect(chapter.locator(".chapter-status")).toHaveCount(0, { timeout: 30_000 });
  if (await chapter.locator(".chapter-heading").getAttribute("aria-expanded") !== "true") {
    await activate(page, chapter.locator(".chapter-heading"));
  }
  await expect(chapter.getByRole("button", { name: "Free recall" })).toBeVisible({ timeout: 30_000 });
  await page.goto("/");
  await expect(page.locator(".library-loading")).toHaveCount(0);

  const book = page.locator(".book-card").filter({ hasText: name });
  await activate(page, book.getByRole("button", { name: "Open " + name }));
  await expect(page.getByRole("heading", { name })).toBeVisible();
  const readerPage = page.getByRole("spinbutton", { name: "PDF page" });
  const initialPage = await readerPage.inputValue();
  const divider = page.getByRole("separator", { name: "Resize panes" });
  const initialSplit = await divider.getAttribute("aria-valuenow");
  if (initialSplit === null) throw new Error("The pane divider has no value");
  const tabs = ["Chat", "Chapter", "Notes", "Practice"];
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
  for (const name of tabs.slice(1, 2)) {
    await page.keyboard.press("ArrowRight");
    await expectOnlyTabChanged(name);
  }
  if (await chapter.locator(".chapter-heading").getAttribute("aria-expanded") !== "true") {
    await activate(page, chapter.locator(".chapter-heading"));
  }
  await activate(page, chapter.getByRole("button", { name: "Check understanding" }));
  await activate(page, chapter.getByRole("button", { name: "Review question generation estimate" }));
  await activate(page, chapter.getByRole("button", { name: "Confirm generation" }));
  const first = chapter.locator(".quiz-question").first();
  await expect(first).toBeVisible();
  await tabUntil(page, first.getByLabel("Your answer"));
  await page.keyboard.type("Alpha helps readers study books.");
  await activate(page, first.getByRole("button", { name: "Grade answer" }));
  await expect(first.locator(".quiz-result")).toBeVisible();
  await expect(chapter.locator('.quiz-view > [role="status"]').filter({ hasText: "Answer graded." })).toHaveCount(1);

  await activate(page, chapter.getByRole("button", { name: "Free recall" }), "Shift+Tab");
  await expect(chapter.getByLabel("What do you remember?")).toBeVisible();
  await tabUntil(page, chapter.getByLabel("What do you remember?"));
  await page.keyboard.type("I remember Alpha.");
  await activate(page, chapter.getByRole("button", { name: "Compare with key points" }));
  await expect(chapter.getByRole("heading", { name: "Key point comparison" })).toBeVisible();

  await activate(page, chapter.getByRole("button", { name: "Deconstruct an example" }), "Shift+Tab");
  const deconstruct = chapter.locator(".deconstruct-view");
  await activate(page, deconstruct.locator(".deconstruct-row").first());
  await activate(page, deconstruct.getByRole("button", { name: "Review deconstruction estimate" }));
  await activate(page, deconstruct.getByRole("button", { name: "Confirm session generation" }));
  await expect(deconstruct.getByText("Step 1/4")).toBeVisible();
  for (let step = 1; step <= 4; step++) {
    await tabUntil(page, deconstruct.locator(".deconstruct-session .quiz-answer-form textarea"));
    await page.keyboard.type("Alpha is a method from the source.");
    await activate(page, deconstruct.getByRole("button", { name: "Grade answer" }));
    await expect(deconstruct.locator(".deconstruct-step-nav")).toContainText(`Step ${step}/4`);
    await expect(deconstruct.locator(".deconstruct-session .quiz-reference")).toBeVisible();
    if (step < 4) {
      await activate(page, deconstruct.getByRole("button", { name: "Next step" }), "Shift+Tab");
      await expect(deconstruct.locator(".deconstruct-step-nav")).toContainText(`Step ${step + 1}/4`);
    }
  }
  await expect(deconstruct.getByRole("heading", { name: "Basis concepts to revisit" })).toBeVisible();
});
