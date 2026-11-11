---
title: "UI fixes: the bugs and unclear spots from the 2026-10-21 QA report"
description: "Fix QA report items 1–8 and 10–11 in two dry-run phases, then raise the eight reader-scorecard areas to 5 in four specified phases (no ⌘F, no VoiceOver)."
status: in-progress
priority: P2
effort: 3h + 13h
branch: main
tags: [frontend, bugfix, accessibility]
blockedBy: []
blocks: []
created: 2026-10-21
---

# Plan: UI fixes

> Tóm tắt (VI): Kế hoạch sửa các mục 1–8 trong [báo cáo QA](../reports/qa-261021-1003-ui-ux-findings.md)
> và hai lỗi tìm thấy khi lập kế hoạch (mục 10–11: ô "Xem quanh trang" không gõ được số hai chữ số; đổi trang
> thumbnail làm hộp thoại dự phòng chớp lên và lấy focus). Phase 1 sửa lỗi thật (mục 1–5, 10, 11), phase 2
> sửa các chỗ khó hiểu trên màn hình cảm ứng (mục 6–8). Mỗi cách sửa đã được đo trên bản build hiện tại trước khi viết
> vào đây. Nguyên tắc giữ nguyên từ đợt declutter: **bớt trước khi thêm**, không thêm khối giao diện mới.

## Outcome

Every item 1–8 of the QA report, and items 10–11 added to it while planning, has a fix and a browser test. The interface ends with
fewer controls than it has today: two range sliders and one form row are removed, and two empty states become
one. No study data, citation rule, chat contract or schema changes.

## Rules for the executor (read before phase 1)

1. Do the phases in order: [phase 1](phase-01-bugs.md), [phase 2](phase-02-clarity.md), then
   phases [3](phase-03-reading-mode-and-progress.md), [4](phase-04-reading-surface.md),
   [5](phase-05-mac-shell-and-keys.md) and [6](phase-06-states.md). Inside a phase, do the tasks in order.
   Phases 1–2 are mechanical and were dry-run. Phases 3–6 are specifications from the reader audit and were
   not: for each task, write its tests first, see them fail, then change the code. Phases 3–6 exist to raise
   the eight areas of [the reader scorecard](reader-scorecard.md) to 5; each phase ends by filling its "After"
   column.
2. Change only the files a task names. Never edit `prompts/`, `eval/`, `data/`, `backend/.env`, or any file under
   `plans/` other than this folder and the one decision-log append in Task 2.4. `macos/` is off limits in phases
   1–4 and 6; phase 5 may edit `macos/BookStudyAssistantApp.swift` only, and must not run
   `scripts/install-mac-apps.sh`, which replaces the user's installed app.
3. Use the exact code given. A Find that is not found exactly once is a failed check: follow the Failure
   Protocol.
4. Work from the repository root: `/Users/nambob/Projects/portfolio/03-book-study-assistant`.
5. Browser checks need Chrome and WebKit, which cannot start inside the Claude Code sandbox. Run every
   `playwright`, `test:e2e` and `webkit-smoke` command with the sandbox disabled. A `SIGABRT` or
   `MachPortRendezvous` error means the sandbox was on; rerun outside it. It is not a test failure.
6. The user's Book Keeper app runs on port 8765 and serves `frontend/web-out` from this checkout. A build
   changes what that app shows after a reload. Do not stop it, do not use port 8765.
7. Do not commit, push, install packages, or change test files beyond the edits a task lists.
8. Each phase file contains a Failure Protocol. It applies to every Verify step.

## Design rules for this work

- Remove before adding. Where a fix needs words, they replace a symbol, a tooltip-only reason or a duplicate
  sentence; no new panel, badge, banner or colour.
- No new fonts, icon sets, shadows or dependencies. Use the existing CSS variables.
- Keep: the milk-yellow current-chapter fill and "you are in" hint (`plans/brand-theme/plan.md`), the BK logo
  at narrow widths, every accessible name the tests use, one chat per book, physical-PDF-page citations.

## Phases

| Phase | Report items | What changes | Gate |
|---|---|---|---|
| [1 · Bugs](phase-01-bugs.md) | 1, 2, 3, 4, 5, 10, 11 (and part of 9) | Full long titles; the duplicate notice names the stored book; file input hidden from assistive technology; one page-range control and a page field that accepts typing, shared by both page dialogs; dialog thumbnails stop suspending; study tabs wrap at phone width | backend 316 passed; new spec 6/6; full suite 39 passed, 1 skipped; WebKit smoke |
| [2 · Clarity](phase-02-clarity.md) | 6, 7, 8 | "(chưa chắc)" beside the printed page number; "Tóm tắt chương này" only inside a chapter; one empty state for practice; five decision-log rows | new spec 8/8 with the declutter spec 18 passed; full suite 41 passed, 1 skipped; WebKit smoke |
| [3 · Reading mode and progress](phase-03-reading-mode-and-progress.md) | scorecard areas 3, 8; 5d, 5f | Reading mode (toggle, ⌘\, Esc); library progress "trang X/N (P%)"; the chapter ribbon in the current-chapter yellow | areas 3 and 8 reach 5 |
| [4 · Reading surface](phase-04-reading-surface.md) | areas 1, 2; 7a, 7b | Prose 16 px and 60–75 characters; zoom kept per book; dimmed PDF page in dark mode; field edges 3:1; Reduce Motion; Increase Contrast | areas 1 and 2 reach 5 |
| [5 · Mac shell and keys](phase-05-mac-shell-and-keys.md) | areas 5, 6; 7c | ⌘W, ⌘+/⌘−/⌘0 (kept), ⌃⌘F, 700 × 500 minimum; ⌘O on the library; Page Up/Down, Home, End; layout at 200 % | areas 5 and 6 reach 5, Mac hand checks by the user |
| [6 · States](phase-06-states.md) | area 4, then all | A broken PDF that says so; end-of-chapter line; a 1200-page book measured; decision rows; final re-score | every area 5, or the waiting hand checks named |

## Progress (2026-10-21)

| Phase | Status | Gate evidence (run on `main`) |
|---|---|---|
| [1 · Bugs](phase-01-bugs.md) | done | Typecheck 0; backend 316 passed; the phase 1 tests pass inside the counts below |
| [2 · Clarity](phase-02-clarity.md) | done | Full suite 41 passed, 1 skipped; WebKit smoke passed (run once, after phase 2) |
| [3 · Reading mode and progress](phase-03-reading-mode-and-progress.md) | done, plus the back button you asked for | Six tests written first and seen failing; full suite 47 passed, 1 skipped |
| [4 · Reading surface](phase-04-reading-surface.md) | done | Six tests written first and seen failing, then passing; full suite 53 passed, 1 skipped; typecheck 0; WebKit smoke passed |
| [5 · Mac shell and keys](phase-05-mac-shell-and-keys.md) | done for the web part and the Swift type-check; Mac hand checks open | Three tests written first (⌘O, Page keys; the 200 % layout test passed on its first run, so it guards behaviour rather than changing it); full suite 56 passed, 1 skipped; `swiftc -typecheck` exits 0; WebKit smoke passed |
| [6 · States](phase-06-states.md) | done except Task 6.3 | Four tests written first; the 503 retry test passed on its first run and guards the existing behaviour; full suite 60 passed, 1 failed (the 1200-page prepare threshold), 1 skipped; WebKit smoke passed; backend 316 passed |

Scores after phase 6 (see [the scorecard](reader-scorecard.md)): areas 1, 2, 3 and 8 at 5; area 4 at 4 (check 4f fails);
area 5 at 4 and area 7 at 4 (capped while their Mac hand checks are open); area 6 at 3 (6a and 6b wait for hand checks).

Open items, in order:

1. **Check 4f: decided 2026-11-11, limit raised to 20 s** (the user chose this over turning table detection off). Last measured prepare 16.4–17.1 s; jump 8–11 ms; 41 ticks. Original text follows.
   **Check 4f needs your decision.** A 1200-page book prepares in 16.4 s; the limit in the plan is 15 s. The server's
   parse takes 15.8 to 16.2 s on its own (`evidence/prepare-breakdown.mjs`), so the browser adds little. The jump to page
   1100 takes 9 ms, the page count in the DOM is 1, and the ribbon has 41 ticks, equal to the chapter count from the API.
   A profile of `parse_pdf` on the 1200-page PDF (`evidence/profile-parse-1200.py`, run without changing the backend):
   about 14.6 s of the 29 s profiled time is `pymupdf4llm`'s table detection, run once per page (`find_tables`). The
   markdown from that pass is what the app keeps for each page, and tables in it are not changed by the app.
   Options: (a) set the limit to a measured value, about 20 s; (b) keep 15 s and turn table detection off, which
   changes what the app stores for pages with tables, so it needs your approval and a check of the frozen evaluation
   sets, and it is a backend change this plan does not allow; (c) drop the prepare check and keep the other three.
   I did not change the limit, as the plan requires.
2. **Mac hand checks (Task 5.1 step 3).** Install the app yourself with `scripts/install-mac-apps.sh`, then check: ⌘+ three
   times makes text larger and the zoom survives a relaunch; ⌘0 resets it; ⌃⌘F enters and leaves full screen; the window
   will not shrink below 700 × 500; ⌘W closes it; ⌘O on the library opens the file chooser (this one is tested only in
   Chromium so far). Until you confirm these, checks 5g, 6a, 6b and 7c count as fails, and areas 5, 6 and 7 stay capped.

Deviations from the phase files:

- Phase 3 back button: added on your decision (option b). In reading mode a "←" sits at the left of the toolbar, and the
  words "← Thư viện" show from 760 px up. Its accessible name is always "← Thư viện".
- Phone widths (≤ 760 px): the reading toggle shows "Đọc" and keeps "Chế độ đọc" as its accessible name, and the toolbar
  is tighter (28 px minimum buttons, a 56 px page field, a 0.1 rem gap). Measured at 375 px in reading mode: the toolbar
  is 375 px wide and every control is visible. Phases that change toolbar items must measure it again at 375 px.
- Phase 4 prose width: `max-width: 68ch` measured 89 characters per line for Vietnamese at 16 px, which fails the
  60 to 75 check. The value is now `50ch` (about 66 characters). The decision log has the row.
- Phase 5 zoom key: ⌘= in the menu, not ⌘+; on a US keyboard ⌘+ needs Shift, and ⌘= is the usual Mac key for zoom in.
  The full-screen item is in the View menu; I did not add `.fullScreenPrimary`, because the window is resizable and
  already has the green full-screen button.
- Phase 6 chapter end: the review button moves focus to the first activity button of the current chapter card.

## What was measured before writing this plan

All on an isolated test server (temporary data, fake models), Chrome, the current uncommitted `main`:

| Check | Before | With the planned change injected |
|---|---|---|
| Add-book dialog body overflow, 1440 × 900 | 30 px | 0 px |
| Add-book dialog body overflow, 1280 × 800 | 120 px | about 21 px (bottom padding only) |
| axe `region` on the library | 1 node (`input[type=file]`) | 0 nodes, no `aria-hidden-focus` |
| File chooser opens from "Thêm PDF" with `aria-hidden` | opens | opens |
| Study tabs at 375 px | 499 px of tabs in 375 px, scrolls sideways | 2 rows, 89 px tall, no sideways scroll |
| Study tabs at 600 and 760 px | one 55 px row | one 45 px row |
| 90-character title without spaces, library at 375 px | one truncated line | three lines, nothing cut |
| Typing "30" in "Xem quanh trang", 300-page fixture | field shows 1, window stays at page 1 | (fixed by `PageWindowPager`; checked by the new test) |
| Pressing "Sau" in the add-book dialog | a second dialog (the `Suspense` fallback) mounts for a moment and takes focus | one dialog; focus stays on "Sau" (dry run, `suspense={false}`) |
| Enter in the new page field (dry run, before `suspense={false}`) | the Enter press lands on the fallback's "Đóng" and closes the dialog | field shows 25, one dialog, focus stays in the field |

Correction to the report: item 2 says the app opens the stored book "without telling you". It does show a
6-second toast, "Sách này đã có trong thư viện; mở lại lịch sử cũ.", covered by `book-flow.spec.ts`; the audit
script took its screenshot after the toast had closed. The real gap is that the toast does not say which title
opened. The report now carries this correction.

## Decisions taken in this plan (the user can redirect any of them)

- **Item 2: keep opening the stored book, and name it.** The alternative, asking before adding, adds a step
  for the common case of re-adding a file by mistake, and a second copy of identical bytes would split one
  book's study map and chat in two. Reversible: one response field and one notice string.
- **Item 4: remove the range sliders in both page dialogs.** They repeat the two number fields. Without them
  and with the page field merged into the Trước/Sau row, the dialog fits 1440 × 900.
- **Item 5: wrap the tabs, not a scroll hint.** A fade or arrow is one more element and only hints; wrapping
  shows all six tabs, on a phone and in a study pane dragged narrow on a desktop. Cost: 34 px more tab height
  at phone width in the study pane only (the reader pane, and the declutter plan's 252 px first-page position,
  are unaffected). Two assertions in `zz-accessibility.spec.ts` that required the old sideways scroll change
  to require a fitting row (Task 1.6).
- **Item 7: hide the button instead of adding a reason line.** On a cover or contents page a chapter summary
  does not apply; the button returns as soon as the open page is inside a chapter.

## Acceptance (whole plan)

Phases 1–2 (phases 3–6 are done when [the scorecard](reader-scorecard.md) reads 5 in every area, as Task 6.5 states):

- `npm --prefix frontend run typecheck` exits 0.
- `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` prints `316 passed`.
- `npm --prefix frontend run test:e2e` prints `41 passed` and `1 skipped` and no `failed`.
- `python3 scripts/webkit-smoke.py` prints `WebKit smoke passed`.
- `git status --short` lists only the paths named in Task 2.5.

## Deliberately left out

- **⌘F search inside the book and VoiceOver testing** (user decision, 2026-10-21). The scorecard has no check
  for either, so the target of 5 per area does not depend on them.
- **Several windows at once**: one local server and one chat per book, by design.

- **Rest of item 9** (the add-book dialog still shows range fields, the page grid and the estimate at once):
  reviewing pages is the dialog's job (kept in the declutter plan too). This plan removes the duplicated
  controls only.
- The edit-pages dialog still shows "Nhãn in chưa chắc" on thumbnails and a token count in its confirm step.
  The declutter plan removed both from the add-book dialog only. Not reported as a bug; a candidate for a
  later pass.
- Unused translation entries for the two removed grey-page sentences stay in `locale.ts`; they are harmless
  and removing them is unrelated to the fixes.
- No screen-reader pass and no English-UI pass; the same limits as the QA report.

## Dry run (2026-10-21)

Both phases were applied, step by step, to throwaway worktrees of `aa3fef5` carrying the same uncommitted
`ui-declutter` changes, with a script that stops when a Find text is not found exactly once. The final run, on
a fresh worktree with the plan as written now: phase 1 gave typecheck 0, backend 316 passed, the new spec 6
passed, the full suite 39 passed and 1 skipped, WebKit smoke passed; phase 2 gave backend 316 passed, the two
UI specs 18 passed, the full suite 41 passed and 1 skipped, WebKit smoke passed. `git status` listed only the
expected paths.

Earlier dry runs changed the plan three times:

1. One Verify step counted the two global `input[type="range"]` rules in `styles.css`; it now checks
   `range-pair` only.
2. The new page field closed the add-book dialog on Enter. The cause was react-pdf suspense in the dialog
   thumbnails (report item 11); Task 1.4 now sets `suspense={false}`, and the page-field test checks that one
   dialog stays open and focus stays in the field.
3. `zz-accessibility.spec.ts` required the tab row to scroll sideways at 375 px and in a narrow study pane.
   The tab rules now wrap whenever the row does not fit, not only below 760 px, and Task 1.6 changes those two
   assertions to require a row that fits.

Not checked: a screen reader, the English interface beyond the existing tests, the user's real library, and
whether each new test fails on the code before its fix (only the page-field test was seen failing).

## Handoff

The phases are written so a smaller model can execute them step by step; stopping on a failed check is the
intended behaviour. When both phases pass, report the final command outputs and `git status --short`; Claude
reviews and commits only when the user asks.
