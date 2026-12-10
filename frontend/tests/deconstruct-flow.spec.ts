import { expect, test } from "@playwright/test";
import { join } from "node:path";
import { screenshotDirectory } from "./screenshot-directory";

test("mổ xẻ từ đoạn chọn và ví dụ chương, giữ phiên VI/EN cùng nguồn PDF", async ({ page, request }, testInfo) => {
  test.setTimeout(120_000);
  const screenshotDir = screenshotDirectory(testInfo, "../test-results/evidence/deconstruct/");
  await page.emulateMedia({ colorScheme: "light" });
  const settings = await (await request.get("/api/settings")).json() as {
    default_ingest_model: string; default_chat_model: string;
  };
  await request.patch("/api/settings", { data: { ...settings, app_language: "vi" } });
  const fixture = await (await request.get("/test-deconstruct-fixture.pdf")).body();
  const pdf = Buffer.concat([fixture, Buffer.from("\n%deconstruct-flow\n")]);
  await page.goto("/");
  await page.locator('input[type="file"]').setInputFiles({
    name: "deconstruct-flow.pdf", mimeType: "application/pdf", buffer: pdf,
  });
  await page.getByRole("button", { name: "Bắt đầu đọc" }).click();
  await expect(page.getByRole("heading", { name: "deconstruct-flow" })).toBeVisible();
  const bookId = decodeURIComponent(new URL(page.url()).hash.slice("#/book/".length));
  await page.getByLabel("Trang PDF").fill("2");
  await page.getByLabel("Trang PDF").press("Enter");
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
  await page.getByRole("toolbar", { name: "Hành động với đoạn đã chọn" }).getByRole("button", { name: "Mổ xẻ" }).click();
  await expect(page.getByRole("tab", { name: "Chương" })).toHaveAttribute("data-state", "active");
  const chapter = page.locator(".chapter-section").filter({ hasText: "Chapter One" }).first();
  const view = page.locator(".deconstruct-view");
  await expect(view.getByText("Ví dụ đã chọn")).toBeVisible();
  const callsBefore = (await (await request.get("/test-fake-calls")).json() as { tasks: string[] }).tasks
    .filter((task) => task === "deconstruct_generate").length;
  await view.getByRole("button", { name: "Xem ước tính mổ xẻ" }).click();
  const viEstimate = view.getByRole("group", { name: "Xác nhận chi phí mổ xẻ" });
  await expect(viEstimate).toContainText("claude-sonnet-5-5");
  await expect(viEstimate).toContainText("Chi phí thường gặp (ước tính):");
  await expect(viEstimate).toContainText("Trần chi phí dự phòng:");
  expect((await (await request.get("/test-fake-calls")).json() as { tasks: string[] }).tasks
    .filter((task) => task === "deconstruct_generate").length).toBe(callsBefore);
  await view.getByRole("button", { name: "Xác nhận tạo phiên" }).click();
  await expect(view.getByText("Bước 1/4")).toBeVisible();
  await view.getByLabel("Câu trả lời của bạn").fill("Alpha là một phương pháp trong sách.");
  await view.getByRole("button", { name: "Chấm câu trả lời" }).click();
  await expect(view.getByText("Đoạn nguồn trong sách")).toBeVisible();
  await page.getByLabel("Trang PDF").fill("3");
  await page.getByLabel("Trang PDF").press("Enter");
  await expect(page.getByLabel("Trang PDF")).toHaveValue("3");
  await expect(chapter.locator(".chapter-heading")).toHaveAttribute("aria-expanded", "true");
  await expect(view.getByText("Bước 1/4")).toBeVisible();
  await expect(view.getByText("Đoạn nguồn trong sách")).toBeVisible();
  await view.locator(".quiz-source .citation-chip").click();
  await expect(page.getByLabel("Trang PDF")).toHaveValue("2");
  await expect(page.locator(".citation-highlight").first()).toBeVisible();
  await expect(chapter.locator(".chapter-heading")).toHaveAttribute("aria-expanded", "true");
  await expect(view.getByText("Bước 1/4")).toBeVisible();
  await expect(view.getByText("Đoạn nguồn trong sách")).toBeVisible();
  await page.screenshot({ path: join(screenshotDir, "step-light-vi.png"), fullPage: true, animations: "disabled" });
  await view.getByLabel("Thử trả lời lại").fill("Đó là phương pháp Alpha.");
  await view.getByRole("button", { name: "Chấm câu trả lời" }).click();
  await expect(view.getByText("Lần trả lời 2")).toBeVisible();
  for (let index = 2; index <= 4; index++) {
    await view.getByRole("button", { name: "Bước tiếp" }).click();
    await expect(view.getByText("Bước " + index + "/4")).toBeVisible();
    await view.getByLabel("Câu trả lời của bạn").fill("Ý này được giải thích từ đoạn nguồn.");
    await view.getByRole("button", { name: "Chấm câu trả lời" }).click();
  }
  await expect(view.getByRole("heading", { name: "Khái niệm nền tảng cần xem lại" })).toBeVisible();
  await expect(view.locator(".deconstruct-trail .citation-chip")).toHaveCount(1);
  await page.screenshot({ path: join(screenshotDir, "trail-light-vi.png"), fullPage: true, animations: "disabled" });
  const callsAfterVi = (await (await request.get("/test-fake-calls")).json() as { tasks: string[] }).tasks
    .filter((task) => task === "deconstruct_generate").length;
  expect(callsAfterVi).toBe(callsBefore + 1);
  await page.reload();
  await page.getByRole("tab", { name: "Chương" }).click();
  if (await chapter.locator(".chapter-heading").getAttribute("aria-expanded") !== "true") {
    await chapter.locator(".chapter-heading").click();
  }
  await chapter.getByRole("button", { name: "Mổ xẻ một ví dụ" }).click();
  await expect(chapter.locator(".deconstruct-trail")).toBeVisible();
  expect((await (await request.get("/test-fake-calls")).json() as { tasks: string[] }).tasks
    .filter((task) => task === "deconstruct_generate").length).toBe(callsAfterVi);

  await request.patch("/api/settings", { data: { ...settings, app_language: "en" } });
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await page.getByRole("tab", { name: "Chapter" }).click();
  const englishChapter = page.locator(".chapter-section").filter({ hasText: "Chapter One" }).first();
  if (await englishChapter.locator(".chapter-heading").getAttribute("aria-expanded") !== "true") {
    await englishChapter.locator(".chapter-heading").click();
  }
  await englishChapter.getByRole("button", { name: "Deconstruct an example" }).click();
  const englishView = englishChapter.locator(".deconstruct-view");
  await expect(englishView.getByText("The app language changed.", { exact: false })).toBeVisible();
  await englishView.getByRole("button", { name: "Examples and sessions" }).click();
  await expect(englishView.getByText("Suggested examples in this chapter")).toBeVisible();
  await englishView.locator(".deconstruct-list .deconstruct-row").first().click();
  await englishView.getByRole("button", { name: "Review deconstruction estimate" }).click();
  const enEstimate = englishView.getByRole("group", { name: "Confirm deconstruction cost" });
  await expect(enEstimate).toContainText("Typical cost (estimate):");
  await expect(enEstimate).toContainText("Conservative cost bound:");
  await englishView.getByRole("button", { name: "Confirm session generation" }).click();
  await expect(englishView.getByText("Step 1/4")).toBeVisible();
  await page.emulateMedia({ colorScheme: "dark" });
  await englishView.getByLabel("Your answer").fill("The example uses Alpha.");
  await englishView.getByRole("button", { name: "Grade answer" }).click();
  await expect(englishView.getByText("Source passage in the book")).toBeVisible();
  const englishPage = page.getByLabel("PDF page");
  await englishPage.fill("3");
  await englishPage.press("Enter");
  await expect(englishPage).toHaveValue("3");
  await expect(englishChapter.locator(".chapter-heading")).toHaveAttribute("aria-expanded", "true");
  await englishView.locator(".quiz-source .citation-chip").click();
  await expect(englishPage).toHaveValue("2");
  await expect(englishView.getByText("Step 1/4")).toBeVisible();
  await page.screenshot({ path: join(screenshotDir, "step-dark-en.png"), fullPage: true, animations: "disabled" });
  for (let index = 2; index <= 4; index++) {
    await englishView.getByRole("button", { name: "Next step" }).click();
    await englishView.getByLabel("Your answer").fill("The source explains the Alpha method.");
    await englishView.getByRole("button", { name: "Grade answer" }).click();
  }
  await expect(englishView.getByRole("heading", { name: "Basis concepts to revisit" })).toBeVisible();
  await page.screenshot({ path: join(screenshotDir, "trail-dark-en.png"), fullPage: true, animations: "disabled" });
  expect((await (await request.get("/test-fake-calls")).json() as { tasks: string[] }).tasks
    .filter((task) => task === "deconstruct_generate").length).toBe(callsAfterVi + 1);
});
