# Plan: reader-save (a page jump followed by a quick reload loses the saved page)

Status: NOT_STARTED · 2026-10-12 · Author: Claude · Implementer: Codex

> Tóm tắt (VI): Nếu nhảy trang rồi tải lại hoặc đóng app trong vài mili-giây, vị trí "trang đang đọc" có
> thể không được lưu. Lỗi tranh chấp này làm một bài test cũ chập chờn. Sửa để lần lưu cuối luôn tới
> được server, và bỏ lần lưu trùng.

## Facts (measured by Claude on 2026-10-12, `main` at `d031d5d`)

- `pageChange` in `frontend/src/hooks/useWorkspaceState.ts` saves the page with `PATCH /api/books/{id}/reader`,
  one request at a time; a newer page waits in `pending` until the running request returns.
- The page field in `frontend/src/components/PdfReader.tsx` commits on Enter and again on blur, so
  "type 3, Enter, click elsewhere" sends the save of page 3 twice.
- `frontend/tests/book-flow.spec.ts:34` types 3, presses Enter, clicks a citation chip for page 2,
  checks the field shows 2, reloads and expects 2. The click blurs the field (second save of 3 starts),
  then page 2 waits behind it; the reload drops it. Result: fails with "3" in 6 of 8 runs alone and
  1 of 3 full-suite runs on `d031d5d`; 0 of 8 on the commit before it (`78d9f16`).
- `plans/webkit-reader/save-race-probe.mjs` (page 3 by field, previous-page button, reload; ten
  rounds): 2 of 10 saves lost on `d031d5d`, 0 of 10 before.
- The saving code itself did not change in `d031d5d`; the race was already there and is now lost more
  often. Details: `plans/webkit-reader/review-claude.md`, "Round 3".

## Changes

1. **The last requested page always reaches the server**, including when the document is hidden or
   unloaded right after the request (reload, closing the window, quitting the Mac app's web view).
   Requests that may outlive the page must be sent so that the browser completes them after unload.
   Works in Chrome and in WebKit (the Mac app is a `WKWebView`).
2. **No duplicate save**: committing the page that is already current sends nothing.
3. **Order**: whatever the interleaving, the server ends with the most recently requested page.
4. Keep the existing error notice when a save fails while the page is still open.

## Constraints

- Existing tests pass unmodified. No backend change unless you can show the endpoint cannot support
  change 1 as it is; say so before changing it.
- No new dependency. Do not touch the real `data/`, `backend/.env`, port 8765 or `~/Applications`.
  No commit or push.
- You cannot start a browser in your sandbox. Claude runs the browser checks.

## Acceptance

| # | Evidence |
|---|---|
| V1 | A browser test: jump to another page and reload at once, repeated at least ten times in one test, the saved page is always the last requested one. It must fail on `d031d5d` (explain why you expect that) |
| V2 | A browser or unit test: Enter followed by blur on the page field sends one save |
| V3 | Claude: `plans/webkit-reader/save-race-probe.mjs` loses 0 of 10; `book-flow.spec.ts:34` passes 10 of 10 alone; full suite green three times |
| V4 | Claude: `python3 scripts/webkit-smoke.py` still passes |
| V5 | Typecheck and build pass |
