# Phase 3: Reading mode, progress and the chapter ribbon

Status: done 2026-10-21 (tests first, then implementation; gate in [plan progress](plan.md#progress-2026-10-21)) · Depends on: [phase 2](phase-02-clarity.md) · Effort: about 4 hours ·
Raises: area 3 (3 → 5), area 8 (2 → 5), checks 5d and 5f of area 5 — see [the scorecard](reader-scorecard.md)

> Tóm tắt (VI): Thêm chế độ đọc (ẩn khung học, đầu trang và dòng số trang in; bật/tắt bằng nút trên thanh
> công cụ, ⌘\ hoặc Esc), cho thư viện hiện "trang X/N (P%)", và thêm dải tiến độ màu vàng sữa có vạch đầu
> chương ở mép dưới thanh công cụ. Viết test trước, thấy test fail, rồi mới sửa mã.

## How to work in this phase

This phase was written from an audit, not from a dry run, so it gives the behaviour, the files and the checks,
not literal Find/Replace text. For every task:

1. Add the task's tests to `frontend/tests/ui-fixes.spec.ts` (reuse its helpers: `addBook`, `fixtureBytes`,
   `waitUntilReady`, `setLanguage`), run them, and confirm they **fail** for the stated reason.
2. Make the change in the listed files only, following the surrounding code: `t()` for every string with an
   English entry in `locale.ts`, existing CSS variables only, no new dependency.
3. Run the task's tests until they pass, then `npm --prefix frontend run typecheck`.

Design rules from [the plan](plan.md#design-rules-for-this-work) apply: remove before adding, no new colours or
fonts, keep every accessible name the existing tests use.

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

A test that passes before its change is made is also a failed check: the test does not test the change.

---

### Task 3.1 — Reading mode (checks 3a, 5d, 5f)

- Behaviour:
  - A toggle button "Chế độ đọc" (English "Reading mode") sits at the right end of the reader toolbar, before
    the zoom buttons, with `aria-pressed`. The same toggle runs on ⌘\ (Meta+Backslash; Ctrl+Backslash off
    macOS) anywhere in the workspace except inside a text field.
  - In reading mode the workspace header, the study pane, the split handle, the page-label row
    (`.reader-label`) and the phone pane switch (`.mobile-switch`) are not shown, and the reader takes the full
    window width. The toolbar keeps the chapter outline, the chapter name, page navigation, zoom and the toggle.
  - Esc leaves reading mode, but only when nothing else claims Esc first: an open selection popover, an open
    annotation or the outline close first (today's behaviour in `PdfReader.tsx:189-199`). After leaving, focus
    goes to the toggle.
  - Leaving restores the split percentage the reader had before. The mode itself is kept in `sessionStorage`
    under `book-study:reading-mode` (one key for the window, not per book), beside the existing
    `book-study:` keys in `useWorkspaceState.ts:88-117`; wrap the storage calls in `try`/`catch` like a
    missing value.
- Files: `frontend/src/hooks/useWorkspaceState.ts` (state, ⌘\ handler next to the existing "/" handler at
  lines 140-150), `frontend/src/components/Workspace.tsx` (a `reading-mode` class on `main.workspace`; skip the
  header and study pane), `frontend/src/components/PdfReader.tsx` (the toggle, and Esc when nothing else is
  open), `frontend/src/styles.css` (one "UI fixes, phase 3" block), `frontend/src/locale.ts`.
- Tests to write first:
  1. At 1440 × 900, open the 4-page fixture, click "Chế độ đọc": the first `.reader-document .react-pdf__Page`
     has `boundingBox().y ≤ 80`, `.workspace-study` has no box, and the reader stage is at least 1400 px wide.
  2. At 720 × 450, the same: page y ≤ 80.
  3. From the reader stage, Meta+Backslash turns it on and again off; Escape with nothing open turns it off
     and focus is on the toggle; Escape with the selection popover open closes the popover and keeps reading
     mode on.
  4. Move the split away from its default (press `End` on the separator, as `zz-accessibility.spec.ts:156`
     does, which sets it to 75), read `aria-valuenow`, enter and leave reading mode: `aria-valuenow` is the same.
  5. Reload while on: still on; the existing "/" shortcut still opens chat after leaving.
- Verify: the five tests pass; `npm --prefix frontend run typecheck` exits 0.

### Task 3.2 — Progress in the library row (check 3c)

- Behaviour: a library row reads "300 trang · Đang ở trang 150/300 (50%)". The per cent is
  `Math.round(last_page / page_count × 100)`; it is shown only when `last_page > 1`, as the position is today.
  English: " · On page 150/300 (50%)". The row's existing text remains otherwise.
- Files: `frontend/src/components/Library.tsx` (the `book.last_page` line, `Library.tsx:56`),
  `frontend/src/locale.ts`, and the one assertion in `frontend/tests/ui-declutter.spec.ts` that expects
  "Đang ở trang 2" (it still matches as a substring; check, do not edit, unless it fails).
- Test to write first: add the 300-page fixture with unique bytes, `PATCH /api/books/{id}/reader` with
  `last_page: 150`, open the library: the row contains "Đang ở trang 150/300 (50%)".
- Verify: the test passes; the ui-declutter spec still passes.

### Task 3.3 — The chapter ribbon (checks 8b, 8c; keeps 3b in reading mode)

- Behaviour:
  - A 3 px bar along the bottom edge of the reader toolbar, in every layout including reading mode. It fills
    from the left in `--app-highlight-strong` up to `page / pageCount`; the unfilled part is `--app-border`.
  - One tick per chapter at `(chapter.page_start − 1) / pageCount`. Each tick is a `button` with the accessible
    name "Đến {chapter title}" (English "Go to {chapter title}"), a `title` with the chapter title, and a hit
    area of at least 24 × 24 px (a transparent box centred on the 1 px line); activating it calls the reader's
    existing page change with `chapter.page_start`.
  - The ribbon is decoration for sighted readers plus a set of chapter buttons; the page status for assistive
    technology stays the existing `role="status"` text. Give the bar itself `aria-hidden="true"` and keep the
    tick buttons outside that hidden element.
  - Under `prefers-reduced-motion: reduce` the fill changes without a transition; otherwise a transition of
    at most 150 ms on `width`.
- Files: `frontend/src/components/PdfReader.tsx` (it already has `chapters`, `page` and `actualCount`),
  `frontend/src/styles.css`, `frontend/src/locale.ts`.
- Tests to write first:
  1. On page 150 of the 300-page fixture, the fill's width is 50 % ± 1 % of the bar's width.
  2. The number of tick buttons equals the number of chapters in `GET /api/books/{id}/study` (the 300-page
     fixture has an outline of 10 chapters; use the API's count, not a constant).
  3. Clicking the tick named "Đến Chapter 3" (or the third chapter's title from the API) moves the page field to
     that chapter's `page_start`.
  4. Each tick's `boundingBox()` is at least 24 px wide and 24 px high.
  5. In reading mode the bar is still visible.
- Verify: the five tests pass; axe in `zz-accessibility.spec.ts` still reports nothing.

### Task 3.4 — Phase 3 gate

Browser commands run outside the sandbox (plan rule 5).

1. `npm --prefix frontend run typecheck` — exits 0.
2. `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` — `316 passed`, no `failed`.
3. `npm --prefix frontend run build` — contains `built in`.
4. `cd frontend && node_modules/.bin/playwright test tests/ui-fixes.spec.ts --project=study-flows --no-deps` —
   no `failed`; the count is phase 2's 8 plus the tests added here.
5. `npm --prefix frontend run test:e2e` — `1 skipped`, no `failed`; the passed count is 41 plus the tests added
   in this phase.
6. `python3 scripts/webkit-smoke.py` — `WebKit smoke passed`.
7. Fill the "After" column of areas 3 and 8 and rows 5d and 5f in [the scorecard](reader-scorecard.md), with
   the test names as evidence. Area 3 and area 8 must reach 5; if a check still fails, stop and report.
