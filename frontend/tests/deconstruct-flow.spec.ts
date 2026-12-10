import { expect, test } from "@playwright/test";
import { join } from "node:path";
import { screenshotDirectory } from "./screenshot-directory";

test("deconstruct from selection and suggested example with persistent sessions and PDF citations", async ({ page, request }, testInfo) => {
  test.setTimeout(120_000);
  const screenshotDir = screenshotDirectory(testInfo, "../test-results/evidence/deconstruct/");
  await page.emulateMedia({ colorScheme: "light" });
  const fixture = await (await request.get("/test-deconstruct-fixture.pdf")).body();
  const pdf = Buffer.concat([fixture, Buffer.from("\n%deconstruct-flow\n")]);
  await page.goto("/");
  await page.locator('input[type="file"]').setInputFiles({
    name: "deconstruct-flow.pdf", mimeType: "application/pdf", buffer: pdf,
  });
  await page.getByRole("button", { name: "Start reading" }).click();
  await expect(page.getByRole("heading", { name: "deconstruct-flow" })).toBeVisible();
  await page.getByLabel("PDF page").fill("2");
  await page.getByLabel("PDF page").press("Enter");
  const needle = "Alpha is a practical method for studying books.";
  await expect(page.locator(".reader-document .react-pdf__Page__textContent span").filter({ hasText: needle }).first()).toBeVisible();
  await page.evaluate((value) => {
    const span = Array.from(document.querySelectorAll<HTMLElement>(".reader-document .react-pdf__Page__textContent span"))
      .find((item) => item.textContent?.includes(value));
    const node = span?.firstChild;
    if (!node?.textContent) throw new Error("PDF text was not rendered");
    const start = node.textContent.indexOf(value);
    const range = document.createRange();
    range.setStart(node, start);
    range.setEnd(node, start + value.length);
    window.getSelection()?.removeAllRanges();
    window.getSelection()?.addRange(range);
    document.querySelector(".reader-stage")?.dispatchEvent(new MouseEvent("mouseup", { bubbles: true }));
  }, needle);
  await page.getByRole("toolbar", { name: "Selected text actions" }).getByRole("button", { name: "Deconstruct" }).click();
  await expect(page.getByRole("tab", { name: "Chapter" })).toHaveAttribute("data-state", "active");
  const chapter = page.locator(".chapter-section").filter({ hasText: "Chapter One" }).first();
  const view = page.locator(".deconstruct-view");
  await expect(view.getByText("Selected example")).toBeVisible();
  const callsBefore = (await (await request.get("/test-fake-calls")).json() as { tasks: string[] }).tasks
    .filter((task) => task === "deconstruct_generate").length;
  await view.getByRole("button", { name: "Review deconstruction estimate" }).click();
  const estimate = view.getByRole("group", { name: "Confirm deconstruction cost" });
  await expect(estimate).toContainText("claude-sonnet-5-5");
  await expect(estimate).toContainText("Typical cost (estimate):");
  await expect(estimate).toContainText("Conservative cost bound:");
  expect((await (await request.get("/test-fake-calls")).json() as { tasks: string[] }).tasks
    .filter((task) => task === "deconstruct_generate").length).toBe(callsBefore);
  await view.getByRole("button", { name: "Confirm session generation" }).click();
  await expect(view.getByText("Step 1/4")).toBeVisible();
  await view.getByLabel("Your answer").fill("Alpha is a method in the book.");
  await view.getByRole("button", { name: "Grade answer" }).click();
  await expect(view.getByText("Source passage in the book")).toBeVisible();
  await page.getByLabel("PDF page").fill("3");
  await page.getByLabel("PDF page").press("Enter");
  await expect(page.getByLabel("PDF page")).toHaveValue("3");
  await expect(chapter.locator(".chapter-heading")).toHaveAttribute("aria-expanded", "true");
  await expect(view.getByText("Step 1/4")).toBeVisible();
  await expect(view.getByText("Source passage in the book")).toBeVisible();
  await view.locator(".quiz-source .citation-chip").click();
  await expect(page.getByLabel("PDF page")).toHaveValue("2");
  await expect(page.locator(".citation-highlight").first()).toBeVisible();
  await expect(chapter.locator(".chapter-heading")).toHaveAttribute("aria-expanded", "true");
  await expect(view.getByText("Step 1/4")).toBeVisible();
  await expect(view.getByText("Source passage in the book")).toBeVisible();
  await page.screenshot({ path: join(screenshotDir, "step-light-en.png"), fullPage: true, animations: "disabled" });
  await view.getByLabel("Try answering again").fill("It is the Alpha method.");
  await view.getByRole("button", { name: "Grade answer" }).click();
  await expect(view.getByText("Attempt 2")).toBeVisible();
  for (let index = 2; index <= 4; index++) {
    await view.getByRole("button", { name: "Next step" }).click();
    await expect(view.getByText("Step " + index + "/4")).toBeVisible();
    await view.getByLabel("Your answer").fill("This idea is explained in the source passage.");
    await view.getByRole("button", { name: "Grade answer" }).click();
  }
  await expect(view.getByRole("heading", { name: "Basis concepts to revisit" })).toBeVisible();
  await expect(view.locator(".deconstruct-trail .citation-chip")).toHaveCount(1);
  await page.screenshot({ path: join(screenshotDir, "trail-light-en.png"), fullPage: true, animations: "disabled" });
  const callsAfterFirst = (await (await request.get("/test-fake-calls")).json() as { tasks: string[] }).tasks
    .filter((task) => task === "deconstruct_generate").length;
  expect(callsAfterFirst).toBe(callsBefore + 1);
  await page.reload();
  await page.getByRole("tab", { name: "Chapter" }).click();
  if (await chapter.locator(".chapter-heading").getAttribute("aria-expanded") !== "true") {
    await chapter.locator(".chapter-heading").click();
  }
  await chapter.getByRole("button", { name: "Deconstruct an example" }).click();
  await expect(chapter.locator(".deconstruct-trail")).toBeVisible();
  expect((await (await request.get("/test-fake-calls")).json() as { tasks: string[] }).tasks
    .filter((task) => task === "deconstruct_generate").length).toBe(callsAfterFirst);

  await view.getByRole("button", { name: "Examples and sessions" }).click();
  await expect(view.getByText("Suggested examples in this chapter")).toBeVisible();
  await view.locator(".deconstruct-list .deconstruct-row").first().click();
  await view.getByRole("button", { name: "Review deconstruction estimate" }).click();
  const secondEstimate = view.getByRole("group", { name: "Confirm deconstruction cost" });
  await expect(secondEstimate).toContainText("Typical cost (estimate):");
  await expect(secondEstimate).toContainText("Conservative cost bound:");
  await view.getByRole("button", { name: "Confirm session generation" }).click();
  await expect(view.getByText("Step 1/4")).toBeVisible();
  await page.emulateMedia({ colorScheme: "dark" });
  await view.getByLabel("Your answer").fill("The example uses Alpha.");
  await view.getByRole("button", { name: "Grade answer" }).click();
  await expect(view.getByText("Source passage in the book")).toBeVisible();
  const pdfPage = page.getByLabel("PDF page");
  await pdfPage.fill("3");
  await pdfPage.press("Enter");
  await expect(pdfPage).toHaveValue("3");
  await expect(chapter.locator(".chapter-heading")).toHaveAttribute("aria-expanded", "true");
  await view.locator(".quiz-source .citation-chip").click();
  await expect(pdfPage).toHaveValue("2");
  await expect(view.getByText("Step 1/4")).toBeVisible();
  await page.screenshot({ path: join(screenshotDir, "step-dark-en.png"), fullPage: true, animations: "disabled" });
  for (let index = 2; index <= 4; index++) {
    await view.getByRole("button", { name: "Next step" }).click();
    await view.getByLabel("Your answer").fill("The source explains the Alpha method.");
    await view.getByRole("button", { name: "Grade answer" }).click();
  }
  await expect(view.getByRole("heading", { name: "Basis concepts to revisit" })).toBeVisible();
  await page.screenshot({ path: join(screenshotDir, "trail-dark-en.png"), fullPage: true, animations: "disabled" });
  expect((await (await request.get("/test-fake-calls")).json() as { tasks: string[] }).tasks
    .filter((task) => task === "deconstruct_generate").length).toBe(callsAfterFirst + 1);
});
