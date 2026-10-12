# Plan: webkit-reader (the Mac app cannot open a book)

Status: COMPLETE_WITH_CONCERNS · 2026-10-12 · Author: Claude · Implementer: Codex

> Tóm tắt (VI): App Mac "Book Keeper" mở được thư viện nhưng mở sách nào cũng báo "Không mở được sách".
> Nguyên nhân: bộ máy WebKit của macOS không hỗ trợ một tính năng mà thư viện đọc PDF dùng, còn Chrome
> thì có, nên mọi bài test (chỉ chạy Chrome) đều qua. Sửa lỗi, chặn để một lỗi ở khung PDF không làm
> sập cả màn hình, và thêm bài kiểm tra chạy trên chính WebKit.

## Facts (measured by Claude on 2026-10-12, main at `e320018`)

- The installed app (a `WKWebView`, system WebKit, user agent `AppleWebKit/605.1.15`) shows the library
  correctly. Opening the user's book shows "Không mở được sách." every time. Every API request and every
  script chunk returns 200.
- The same URL in a Chromium browser opens the book and all six study tabs without a console error.
- A small off-screen `WKWebView` runner ([probe.swift](probe.swift)) captured one error:
  `undefined is not a function (near '...e of t...')` in `getTextContent` of the PDF library chunk.
  `pdfjs-dist/build/pdf.mjs` line 16040 is `for await (const value of readableStream)`.
- In this WebKit, `ReadableStream.prototype[Symbol.asyncIterator]` is undefined. With the same runner
  injecting an async-iterator polyfill at document start, the book opens and the page text renders, with
  no error. That proves the cause.
- The error reaches the workspace-level error boundary, so one failing text layer replaces the whole
  workspace.
- The browser suite runs only in Chrome, so it cannot see this.

## Changes

1. **Make stream iteration work where it is missing.** Before any PDF code loads, add the async
   iterator to `ReadableStream.prototype` when it is absent (read with a reader, release the lock in
   `finally`). Feature-detect; do nothing where it exists.
2. **Check the PDF worker.** It runs in its own scope, where a page-level polyfill does not apply. Read
   the worker build for the same construct on streams. If it needs it, either load the worker through a
   small wrapper that installs the same polyfill first or switch both sides to the library's legacy
   build; choose by size and risk and say which.
3. **Contain reader failures.** A failure while rendering a PDF page or its text layer shows the
   reader's own error notice inside the reader pane; the header and the study panel stay usable.
4. **Dates.** `formatDate` in `frontend/src/locale.ts` throws on an unparseable value. WebKit rejects
   `YYYY-MM-DD HH:MM:SS`, which is how the database stores several timestamps. Parse that form as UTC,
   and return the raw text instead of throwing when a value cannot be parsed.
5. **Test in Chrome by removing the feature.** Add a browser test that deletes
   `ReadableStream.prototype[Symbol.asyncIterator]` in an init script before the app loads, opens a book
   and asserts the page text is present and no error notice is shown. Add a second test that forces a
   text-layer failure and asserts the study panel is still usable.
6. **Test in the real engine.** Turn [probe.swift](probe.swift) into `scripts/webkit-smoke.swift` with a
   wrapper script: start the frontend test server on a free test port with a temporary data directory,
   add its fixture book, load the library and the book in an off-screen `WKWebView`, and exit non-zero
   if a JavaScript error is captured, the error notice appears, or the text layer is empty. Document it
   under "Kiểm tra" in `README.md`. You probably cannot run it in your sandbox; Claude runs it.

## Constraints

- No new runtime dependency unless step 2 requires the legacy build already shipped in `pdfjs-dist`.
- Do not touch the real `data/`, `backend/.env`, port 8765 (the user's app is running there) or
  `~/Applications`. No real model call. No commit or push.
- Existing tests pass unmodified. Do not put plan labels in code, comments, test names or file names.

## Acceptance

| # | Evidence |
|---|---|
| W1 | The polyfill module and where it is loaded; what you found in the worker and what you did about it |
| W2 | The two new browser tests exist and typecheck; state whether a browser started here |
| W3 | `scripts/webkit-smoke.swift` compiles with `swiftc`; the wrapper's exact command for Claude |
| W4 | `formatDate` behaviour for an ISO value, a space-separated value and garbage, shown by a small test or script |
| W5 | Typecheck, build and backend suite pass; counts stated |
