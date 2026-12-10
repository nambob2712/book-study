import type { Book } from "./types";

export function statusText(book: Book): string {
  const names: Record<string, string> = {
    ready: "Ready",
    completed: "Ready",
    processing: "Analyzing",
    indexing: "Indexing",
    parsing: "Reading PDF",
    summarizing: "Creating study map",
    paused: "Paused · Continue",
    error: "Error · Retry",
    failed: "Error · Retry",
    partial: "Partly complete · Continue",
    needs_page_check: "Pages need review",
  };
  return names[book.status] ?? book.status;
}
