import type { TestInfo } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { fileURLToPath } from "node:url";

export function screenshotDirectory(testInfo: TestInfo, evidenceUrl: string): string {
  const saveEvidence = process.env.EVIDENCE_SCREENSHOTS === "1" || process.env.BRAND_SCREENSHOTS === "1";
  const directory = saveEvidence
    ? fileURLToPath(new URL(evidenceUrl, import.meta.url))
    : testInfo.outputPath("screenshots");
  mkdirSync(directory, { recursive: true });
  return directory;
}
