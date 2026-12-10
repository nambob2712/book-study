import { expect, test } from "@playwright/test";
import { join } from "node:path";
import { screenshotDirectory } from "./screenshot-directory";

test("Book Study brand stays local in both languages and color schemes", async ({ page, request }, testInfo) => {
  test.setTimeout(120_000);
  const screenshotDir = screenshotDirectory(testInfo, "../test-results/evidence/brand-theme/");

  const browserRequests: string[] = [];
  page.on("request", (browserRequest) => browserRequests.push(browserRequest.url()));

  const initialSettings = await (await request.get("/api/settings")).json() as {
    default_ingest_model: string;
    default_chat_model: string;
  };
  const setLanguage = async (language: "vi" | "en") => {
    const response = await request.patch("/api/settings", { data: {
      default_ingest_model: initialSettings.default_ingest_model,
      default_chat_model: initialSettings.default_chat_model,
      app_language: language,
    } });
    expect(response.ok()).toBeTruthy();
  };

  await setLanguage("vi");
  await page.goto("/");
  const fixture = await request.get("/test-fixture.pdf");
  expect(fixture.ok()).toBeTruthy();
  await page.locator('input[type="file"]').setInputFiles({
    name: "brand-fixture.pdf", mimeType: "application/pdf", buffer: await fixture.body(),
  });
  const startReading = page.getByRole("button", { name: "Bắt đầu đọc" });
  await expect(startReading).toBeEnabled({ timeout: 30_000 });
  await startReading.click();
  await expect(page.getByRole("heading", { name: "brand-fixture" })).toBeVisible();
  const bookId = decodeURIComponent(new URL(page.url()).hash.slice("#/book/".length));
  expect(bookId).toBeTruthy();

  for (const language of ["vi", "en"] as const) {
    await setLanguage(language);
    for (const scheme of ["light", "dark"] as const) {
      await page.emulateMedia({ colorScheme: scheme });
      await page.goto("/");
      await expect(page.locator("html")).toHaveAttribute("lang", language);
      await expect(page.getByRole("heading", { name: "Book Study" })).toBeVisible();
      await expect(page.locator(".book-card").filter({ hasText: "brand-fixture" })).toBeVisible();
      await expect(page).toHaveTitle("Book Study");

      const expectedCanvas = scheme === "light" ? "#FBFAF4" : "#0D0D0D";
      // Phase 0 settle animation: measure after it completes so the rect is not sampled mid-flight (deliberate update; contract 44 unchanged).
      const presentation = await page.locator(".library-brand").evaluate(async (heading) => {
        const badge = heading.querySelector("img")!;
        await Promise.allSettled([...badge.getAnimations()].map((animation) => animation.finished));
        return {
          canvas: getComputedStyle(document.documentElement).getPropertyValue("--app-canvas").trim(),
          font: getComputedStyle(heading).fontFamily,
          badgeWidth: badge.getBoundingClientRect().width,
          badgeLoaded: badge.complete && badge.naturalWidth > 0,
          badgePath: new URL(badge.src).pathname,
        };
      });
      expect(presentation.canvas.toUpperCase()).toBe(expectedCanvas);
      expect(presentation.font).toContain("Dancing Script");
      expect(presentation.badgeWidth).toBe(44);
      expect(presentation.badgeLoaded).toBeTruthy();
      expect(presentation.badgePath).toMatch(/^\/assets\/.*\.svg$/);
      await page.evaluate(() => document.fonts.ready);
      expect(await page.evaluate(() => document.fonts.check('700 32px "Dancing Script"'))).toBeTruthy();

      if (language === "vi" && scheme === "light") {
        const favicon = await page.evaluate(async () => {
          const icon = document.querySelector<HTMLLinkElement>('link[rel="icon"]');
          if (!icon) throw new Error("Missing favicon link");
          const response = await fetch(icon.href);
          return {
            path: new URL(icon.href).pathname,
            status: response.status,
            type: response.headers.get("content-type"),
            body: await response.text(),
          };
        });
        expect(favicon.path).toMatch(/^\/assets\/.*\.svg$/);
        expect(favicon.status).toBe(200);
        expect(favicon.type).toMatch(/^image\/svg\+xml/);
        expect(favicon.body).toContain("<svg");
      }

      await page.screenshot({ path: join(screenshotDir, `library-${scheme}-${language}.png`), fullPage: true, animations: "disabled" });

      await page.goto(`/#/book/${encodeURIComponent(bookId)}`);
      await expect(page.locator("html")).toHaveAttribute("lang", language);
      await expect(page.getByRole("heading", { name: "brand-fixture" })).toBeVisible();
      await expect(page.locator(".reader-document .react-pdf__Page")).toBeVisible({ timeout: 30_000 });
      const workspaceBadge = await page.locator(".workspace-brand").evaluate((badge: HTMLImageElement) => ({
        width: badge.getBoundingClientRect().width,
        loaded: badge.complete && badge.naturalWidth > 0,
        path: new URL(badge.src).pathname,
      }));
      expect(workspaceBadge.width).toBe(24);
      expect(workspaceBadge.loaded).toBeTruthy();
      expect(workspaceBadge.path).toMatch(/^\/assets\/.*\.svg$/);
      await page.screenshot({ path: join(screenshotDir, `workspace-${scheme}-${language}.png`), fullPage: true, animations: "disabled" });
    }
  }

  await page.getByLabel("PDF page").fill("2");
  await page.getByLabel("PDF page").press("Enter");
  await page.getByRole("tab", { name: "Chapter" }).click();
  await expect(page.locator(".chapter-current")).toBeVisible({ timeout: 30_000 });
  await expect(page.locator(".chapter-location-hint")).toBeVisible();
  for (const scheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: scheme });
    const chapterColors = await page.locator(".chapter-current").evaluate((chapter) => {
      const hint = document.querySelector<HTMLElement>(".chapter-location-hint")!;
      const resolve = (name: string) => {
        const probe = document.createElement("span");
        probe.style.color = `var(${name})`;
        document.body.append(probe);
        const color = getComputedStyle(probe).color;
        probe.remove();
        return color;
      };
      const label = chapter.querySelector<HTMLElement>(".chapter-now")!;
      const surface = (() => {
        const probe = document.createElement("div");
        probe.style.backgroundColor = "var(--app-surface)";
        document.body.append(probe);
        const color = getComputedStyle(probe).backgroundColor;
        probe.remove();
        return color;
      })();
      return {
        background: getComputedStyle(chapter).backgroundColor,
        border: getComputedStyle(chapter).borderLeftColor,
        hintBackground: getComputedStyle(hint).backgroundColor,
        labelBackground: getComputedStyle(label).backgroundColor,
        labelDot: getComputedStyle(label, "::before").backgroundColor,
        highlightStrong: (() => {
          const probe = document.createElement("div");
          probe.style.backgroundColor = "var(--app-highlight-strong)";
          document.body.append(probe);
          const color = getComputedStyle(probe).backgroundColor;
          probe.remove();
          return color;
        })(),
        surface,
        highlight: (() => {
          const probe = document.createElement("div");
          probe.style.backgroundColor = "var(--app-highlight)";
          document.body.append(probe);
          const color = getComputedStyle(probe).backgroundColor;
          probe.remove();
          return color;
        })(),
        accent: resolve("--app-accent"),
      };
    });
    // The current chapter keeps its accent bar; only the small "reading now" label carries the highlight.
    expect(chapterColors.background).toBe(chapterColors.surface);
    expect(chapterColors.border).toBe(chapterColors.accent);
    expect(chapterColors.hintBackground).toBe("rgba(0, 0, 0, 0)");
    // The "reading now" label is quiet text with a yellow dot; the dot is the only reading-position marker in the card.
    expect(chapterColors.labelBackground).toBe("rgba(0, 0, 0, 0)");
    expect(chapterColors.labelDot).toBe(chapterColors.highlightStrong);
    await page.screenshot({ path: join(screenshotDir, `chapters-${scheme}-en.png`), fullPage: true, animations: "disabled" });
  }

  await page.setViewportSize({ width: 375, height: 812 });
  await setLanguage("vi");
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("/");
  await expect(page.locator("html")).toHaveAttribute("lang", "vi");
  await expect(page.getByRole("heading", { name: "Book Study" })).toBeInViewport();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy();
  await page.screenshot({ path: join(screenshotDir, "library-light-vi-mobile.png"), fullPage: true, animations: "disabled" });

  await setLanguage("en");
  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto(`/#/book/${encodeURIComponent(bookId)}`);
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(page.locator(".workspace-brand")).toBeInViewport();
  await expect(page.locator(".workspace-title h1")).toBeInViewport();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy();
  await page.screenshot({ path: join(screenshotDir, "workspace-dark-en-mobile.png"), fullPage: true, animations: "disabled" });

  const fontRequests = browserRequests.filter((url) => /\.(?:woff2?|ttf)(?:\?|$)/.test(new URL(url).pathname));
  expect(fontRequests.length).toBeGreaterThan(0);
  for (const url of fontRequests) expect(new URL(url).pathname).toMatch(/^\/assets\//);
  const badgeRequests = browserRequests.filter((url) => /^\/assets\/book-study-badge-.*\.svg$/.test(new URL(url).pathname));
  expect(badgeRequests.length).toBeGreaterThan(0);
  expect(browserRequests.length).toBeGreaterThan(0);
  for (const url of browserRequests) expect(new URL(url).hostname, `Unexpected request: ${url}`).toBe("127.0.0.1");
});
