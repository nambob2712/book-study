# Phase 4: The reading surface — type, zoom, dark page, edges, motion

Status: done 2026-10-21 (tests first; gate in [plan progress](plan.md#progress-2026-10-21)) · Depends on: [phase 3](phase-03-reading-mode-and-progress.md) gate passed · Effort:
about 3 hours · Raises: area 1 (3 → 5), area 2 (3 → 5), checks 7a and 7b of area 7 — see
[the scorecard](reader-scorecard.md)

> Tóm tắt (VI): Chữ của app (chat, nội dung chương) lên 16 px và tối đa 70 ký tự mỗi dòng; zoom được nhớ cho
> từng sách; trang PDF được làm tối nhẹ trong chế độ tối; viền ô nhập đủ 3:1; Reduce Motion tắt hiệu ứng
> nhấp nháy; Increase Contrast làm rõ đường kẻ. Không thêm màu hay font mới.

## How to work in this phase

Same method as [phase 3](phase-03-reading-mode-and-progress.md#how-to-work-in-this-phase): tests first in
`frontend/tests/ui-fixes.spec.ts`, see them fail, change only the listed files, then pass. Every CSS change goes
in one "UI fixes, phase 4" block appended to `frontend/src/styles.css`, except where a task says to change an
existing rule.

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

A test that passes before its change is made is also a failed check.

---

### Task 4.1 — Prose at 16 px and 60–75 characters (checks 1a, 1c)

- Behaviour: `.message-body` and `.chapter-body p` are 16 px with line height 1.6 and `max-width: 68ch`. Only
  these two; the rest of the interface keeps 15.5 px. `68ch` is measured in the element's own font, so it
  stays inside 60–75 real characters for Vietnamese text (the audit's method gave 77–78 at about 575 px).
- Files: `frontend/src/styles.css`.
- Measuring method for the tests: in the page, create a hidden `span` with the element's computed `font` and
  the sample sentence used by `evidence/reader-audit.mjs` (`typography()`), take width per character, and divide
  the element's content width by it.
- Tests to write first: with one chat answer and one open chapter (the fake model gives both), at 1440 × 900 at
  the default split and again after pressing `Home` on the separator (split 35 %, the widest study pane):
  computed `font-size` is `16px`, line height ÷ font size is 1.5–1.7, and characters per line are 60–75 for both
  elements.
- Verify: the tests pass; `zz-accessibility.spec.ts` still passes.

### Task 4.2 — Zoom kept per book (check 1e)

- Behaviour: the reader's zoom is saved under `book-study:zoom:{bookId}` in `localStorage`, next to the
  existing `book-study:tab:` and `book-study:split:` keys (`useWorkspaceState.ts:88-117`), and read when the book
  opens. Values outside 0.6–1.8 or not a number fall back to 1. Storage errors are ignored. Zoom stays relative
  to the stage width, so 100 % still means "fit width" (`PdfReader.tsx:373`).
- Files: `frontend/src/components/PdfReader.tsx` (it has `bookId` and `zoom`), or the workspace hook if the
  zoom state moves there; keep it in one place.
- Tests to write first: open book A, press "Phóng to" four times (label 140 %), reload: the label still reads
  140 %; open book B: 100 %; write `"9"` into book A's key and reload: 100 %.
- Verify: the tests pass.

### Task 4.3 — A dimmed PDF page in dark mode (check 2c)

- Behaviour: in dark mode only, `.reader-document canvas { filter: brightness(.85); }`. The canvas is dimmed;
  the text layer, highlights and the selection are not. Page white becomes about 217 per channel; black text on
  it stays above 14:1. Thumbnails in the page dialogs are not affected (they are not inside `.reader-document`).
  No invert mode: it would make figures and photos into negatives. Put the rule inside a
  `@media (prefers-color-scheme: dark)` block.
- Files: `frontend/src/styles.css`.
- Tests to write first: with `colorScheme: "dark"`, the computed `filter` of the first `.reader-document canvas`
  is `brightness(0.85)` and the computed `filter` of `.reader-document .textLayer` is `none`; with
  `colorScheme: "light"` the canvas filter is `none`. (0.85 × 255 = 217, inside the scorecard's 210–225; no
  pixel decoding is needed.)
- Verify: the tests pass; `reader-compatibility.spec.ts` and the selection tests in `book-flow.spec.ts` still
  pass.

### Task 4.4 — Field edges at 3:1 (check 2d)

- Behaviour: text fields, number fields, selects, text areas and the reader page field draw their border in
  `--app-muted` (6.0:1 light, 8.2:1 dark against the surface). Change the existing rule
  `input:not([type="range"]):not([type="file"]), textarea, select { … }` at `styles.css:90` and any later rule that
  sets these controls' `border-color` to `--app-border`. Decorative dividers keep `--app-border`.
- Files: `frontend/src/styles.css`.
- Tests to write first: in light and dark, for the chat `textarea`, `.reader-page-input`, the Settings `select`
  and the add-book number fields, the computed `border-top-color` has a contrast of at least 3:1 against the
  computed background of `--app-surface` (compute the ratio in the test with the WCAG formula used in
  `reader-scorecard.md`).
- Verify: the tests pass; `brand-theme.spec.ts` still passes.

### Task 4.5 — Reduce Motion and Increase Contrast (checks 7a, 7b)

- Behaviour:
  - `@media (prefers-reduced-motion: reduce)`: `.annotation-flash` has `animation: none` and instead a static
    `outline: 3px solid var(--app-focus); outline-offset: 2px;` that the existing code removes when it removes the
    class; every `transition` in the reader and study panes is `none`; smooth `scrollIntoView` calls (search with
    `rg 'behavior: "smooth"' frontend/src`) use `"auto"` when `matchMedia("(prefers-reduced-motion: reduce)")`
    matches. The ribbon from phase 3 already follows this.
  - `@media (prefers-contrast: more)`: `--app-border` takes the value of `--app-muted` in both schemes, so
    every divider and edge is at least 3:1.
- Files: `frontend/src/styles.css`, and the components that call smooth scrolling if any exist.
- Tests to write first: with `reducedMotion: "reduce"`, an element with class `annotation-flash` has computed
  `animation-name: none` and `outline-width: 3px`; with `contrast: "more"` (`browser.newContext({ contrast:
  "more" })`), the computed border colour of `.reader-toolbar` equals the computed `--app-muted`.
- Verify: the tests pass; the highlight-flash test in `book-flow.spec.ts` (if one asserts the animation) still
  passes or is updated only to accept the reduced-motion variant when that context is used.

### Task 4.6 — Phase 4 gate

1. `npm --prefix frontend run typecheck` — exits 0.
2. `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` — `316 passed`.
3. `npm --prefix frontend run build` — contains `built in`.
4. The ui-fixes spec — no `failed`.
5. `npm --prefix frontend run test:e2e` — `1 skipped`, no `failed`, passed count up by the tests added.
6. `python3 scripts/webkit-smoke.py` — `WebKit smoke passed`.
7. Fill "After" for areas 1 and 2 and rows 7a and 7b in [the scorecard](reader-scorecard.md). Areas 1 and 2 must
   reach 5.
