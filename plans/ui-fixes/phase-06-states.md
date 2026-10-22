# Phase 6: States — a broken PDF, the end of a chapter, a 1200-page book

Status: done 2026-10-21 except Task 6.3, whose prepare time (16.4 s measured, limit 15 s) is waiting for a decision · Depends on: [phase 5](phase-05-mac-shell-and-keys.md) gate passed · Effort: about 3
hours · Raises: area 4 (3 → 5) — see [the scorecard](reader-scorecard.md); ends with the final re-score

> Tóm tắt (VI): PDF hỏng được báo "Không đọc được PDF này." kèm nút "Chọn tệp khác" thay cho "(400)" và
> "Thử lại"; trang cuối của một chương có một dòng "Hết {chương}" mở thẻ chương; sách 1200 trang được đo
> thời gian chuẩn bị, nhảy trang và số trang trong DOM. Cuối phase: chấm lại cả tám vùng.

## How to work in this phase

Same method as [phase 3](phase-03-reading-mode-and-progress.md#how-to-work-in-this-phase). Task 6.3 adds a test
fixture route to `frontend/tests/test_server.py`, a test file; no other backend file changes.

## Failure Protocol
If any Verify step does not meet its stated pass condition, STOP this phase.
Do not improvise a fix, retry blindly, or reason around the failure.
Spawn the `kongming` subagent for next-step counsel and pass:
- the phase and task id,
- what you attempted (the steps you ran),
- the exact command and its full output,
- the pass condition it failed to meet.
Apply kongming's guidance, then re-run the Verify step.
If `kongming` cannot be spawned in this environment, STOP and report the same
failure evidence to the user. Never continue by self-reasoning.

A measured threshold that is missed (Task 6.3) is a failed check: report the number; do not raise the threshold.

---

### Task 6.1 — A broken PDF says what happened and what to do (check 4d)

- Cause, from the audit: the server answers 400 with "Could not read this PDF: {parser detail}". In
  `localizeServerText` (`locale.ts:692-695`), an unknown detail returns the caller's fallback, and `api.ts:36-42`
  passes the generic "Yêu cầu chưa hoàn tất (400)." as that fallback.
- Behaviour:
  - Any server text that starts with "Could not read this PDF: " becomes "Không đọc được PDF này." (English
    "Could not read this PDF."), whatever the detail, unless the detail has its own translation as today.
  - The error thrown by the API client keeps the HTTP status (for example a `status` property on the error) so
    the dialog can tell a 400 from a network error or a 5xx.
  - In the add-book dialog, when preparing fails: the "Đang kiểm tra tệp…" line under the file name is not shown;
    for a 400 the action is "Chọn tệp khác", which opens the file chooser through the same path as "+ Thêm sách";
    for a network error or 5xx the action stays "Thử lại".
- Files: `frontend/src/locale.ts`, `frontend/src/api.ts`, `frontend/src/components/AddBookDialog.tsx`,
  `frontend/src/App.tsx` (pass an "open file chooser" callback into the dialog), `frontend/tests/ui-fixes.spec.ts`.
- Tests to write first:
  1. Upload the bytes `%PDF-1.4 not really a pdf` as `broken.pdf`: the dialog contains "Không đọc được PDF này",
     does not contain "(400)" or "Đang kiểm tra tệp"; "Chọn tệp khác" fires a `filechooser` event.
  2. The same in English: "Could not read this PDF.", button "Choose another file".
  3. With `page.route("**/api/books/prepare", (route) => route.fulfill({ status: 503, body: "{}" }))`, a valid PDF
     shows "Thử lại", and "Thử lại" sends a second prepare request.
- Verify: the three tests pass; `book-flow.spec.ts` still passes (it covers other prepare errors).

### Task 6.2 — The end of a chapter says so (check 4e)

- Behaviour: when the open page equals a chapter's `page_end` and the book is processed, one line appears under
  the page, inside the reader stage after the page: "Hết {chapter title}." followed by a button "Ôn chương này"
  (English "End of {title}." and "Review this chapter"). The button leaves reading mode if it is on, switches the
  study panel to the "Chương" tab, and moves focus to that chapter's `.chapter-actions` row. The chapter card
  is already expanded for the chapter of the open page (`StudyPanel.tsx:232`), so no new chapter state is
  needed. On every other page the line is absent. It is the only element this phase adds; it appears on one
  page per chapter.
- Files: `frontend/src/components/PdfReader.tsx` (it has `chapters` and `page`; add an `onReviewChapter`
  prop), `frontend/src/components/Workspace.tsx` (wire it to the tab and reading-mode state),
  `frontend/src/components/StudyPanel.tsx` (focus the actions row when asked), `frontend/src/styles.css`,
  `frontend/src/locale.ts`.
- Tests to write first, on the 4-page fixture after it is ready: read `GET /api/books/{id}/study`, pick the first
  chapter, `PATCH` `last_page` to its `page_end`, open the book: the line contains "Hết" and the chapter title;
  `PATCH` to a page inside the chapter that is not its end (if the chapter has one page, use the next chapter's
  first page instead): the line is absent; on the end page, in reading mode, "Ôn chương này" turns reading mode
  off, selects the "Chương" tab, and focus is inside that chapter's `.chapter-actions`.
- Verify: the tests pass; `retrieval-practice.spec.ts` still passes.

### Task 6.3 — A 1200-page book (check 4f)

- Change to the test server only: let `large_fixture_pdf` in `frontend/tests/test_server.py:82` take a page
  count (default 300, so `/test-fixture-300.pdf` is byte-for-byte unchanged), with one outline entry every 30
  pages as today, and add `/test-fixture-1200.pdf` built once at startup like `large_pdf` (`test_server.py:225`).
- Test to write first (with `test.setTimeout(180_000)`): upload the 1200-page fixture with unique bytes through
  the file input and time from `setInputFiles` to "Bắt đầu đọc" being enabled; start reading; when the book is
  ready, open it, type 1100 in the page field and press Enter, and time until the stage's `aria-label` contains
  "1100/"; count `.reader-document .react-pdf__Page`.
- Pass: prepare under 15 000 ms, jump under 500 ms, exactly one page in the DOM, and the chapter ribbon from
  phase 3 has 40 ticks (one per outline entry; use the study API's chapter count if the fake model groups them
  differently). Log the three numbers with `console.log` so they appear in the gate output, as
  `book-flow.spec.ts` does for the 300-page book.
- Verify: the test passes. If a threshold is missed, stop and report the number (Failure Protocol).

### Task 6.4 — Decision log

Append these rows to `plans/book-study-mvp/decisions.md`, after the rows phase 2 added:

| Decision | Reason | How to reverse |
|---|---|---|
| Add a reading mode (toolbar toggle, ⌘\, Esc) that hides the header, study pane and page-label row. | The reader is the main task; chrome took 19 % of a 1440 × 900 window and 56 % at 200 % zoom, and the study pane could not be hidden. | Remove the `reading-mode` class and its toggle. |
| Show reading progress as a ribbon with chapter ticks under the reader toolbar, in the current-chapter yellow. | Progress and chapter boundaries become visible in every layout without a new colour. | Remove the ribbon element and its CSS. |
| Dim the PDF canvas in dark mode (`brightness(.85)`) instead of inverting it. | A white page was the brightest area at night; inverting would turn figures into negatives. | Remove the dark-mode canvas filter. |
| Keep zoom per book and apply app-wide zoom in the Mac app with ⌘+/⌘−/⌘0. | Readers who need larger text had no way to get it in the Mac app. | Remove the View menu items and the `book-study:zoom:` key. |
| Leave out ⌘F search and VoiceOver testing. | User decision, 2026-10-21. | — |

Copy the rows without the header line (the file already has one).

### Task 6.5 — Final gate and re-score

1. Swift type-check (Task 5.1) — exits 0.
2. `npm --prefix frontend run typecheck` — exits 0.
3. `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` — `316 passed`.
4. `npm --prefix frontend run build` — contains `built in`.
5. `npm --prefix frontend run test:e2e` — `1 skipped`, no `failed`; report the passed count.
6. `python3 scripts/webkit-smoke.py` — `WebKit smoke passed`.
7. Re-run `node plans/ui-fixes/evidence/reader-audit.mjs "$PWD" "$TMPDIR/reader-audit-after"` (outside the
   sandbox; it starts its own test server on port 8801) and copy `$TMPDIR/reader-audit-after/reader-audit.json` to
   `plans/ui-fixes/evidence/reader-audit-after.json`. If a selector in the script no longer matches after phases
   3–6, fix the selector in the script, not the app.
8. Fill every "After" cell in [the scorecard](reader-scorecard.md) and its summary table. The plan is done when
   every area scores 5, except rows still waiting for the user's hand checks in the Mac app (Task 5.1), which
   are listed by name in the report.
9. `git status --short` — only the files named in phases 1–6, this plan folder, the earlier uncommitted
   ui-declutter work, and the other task's four paths. Do not commit.
