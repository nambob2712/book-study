# Phase 3: Narrow screens and the reader toolbar

Status: completed (gate passed 2026-10-21: spec 10/10, full suite 33 passed and 1 skipped, WebKit smoke passed) · Depends on: [phase 2](phase-02-chapter-settings-quiz.md) gate passed · Effort: about 1 hour

> Tóm tắt (VI): Thanh công cụ PDF ghi tên chương đang đọc thay cho chữ "PDF gốc". Ở cửa sổ hẹp (≤ 760 px)
> đầu trang gọn còn hai dòng và thanh công cụ còn một dòng, nên trang PDF bắt đầu cao hơn khoảng 80 px.

## Goal

The reader always tells you which chapter you are in, and at phone width the page starts within the
top third of the screen without any horizontal scrolling.

## How to apply an edit in this plan

Same rules as phase 1: each **Find** is one line in backticks that occurs exactly once; code blocks
start at column 0.

## Files

| File | Action |
|---|---|
| `frontend/src/components/PdfReader.tsx` | modify: current chapter in the toolbar, zoom label class |
| `frontend/src/styles.css` | modify: append one block |
| `frontend/tests/ui-declutter.spec.ts` | modify: append two tests |
| `plans/book-study-mvp/decisions.md` | modify: append three rows (the only file outside this plan folder under `plans/` that this plan touches) |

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

A Find text that is not found exactly once counts as a failed Verify step.

---

### Task 3.1 — Current chapter in the reader toolbar

- Goal: the toolbar label next to "Mục lục" shows the title of the chapter that contains the open page,
  truncated with a tooltip; outside any chapter it still reads "PDF gốc".
- Target file: `frontend/src/components/PdfReader.tsx`.
- Step 1. Find `const labelUncertain = labelUncertainPages?.includes(page) ?? false;` and Replace with:

```tsx
const labelUncertain = labelUncertainPages?.includes(page) ?? false;
  const readerChapter = chapters.find((chapter) => page >= chapter.page_start && page <= chapter.page_end);
```

- Step 2. Find `<span className="font-medium text-ink">{t('PDF gốc')}</span>` and Replace with
  `<span className="reader-chapter font-medium text-ink" title={readerChapter?.title}>{readerChapter?.title ?? t('PDF gốc')}</span>`
- Step 3. Find `<span className="w-12 text-center text-sm text-muted">{Math.round(zoom * 100)}%</span>` and Replace with
  `<span className="reader-zoom-value w-12 text-center text-sm text-muted">{Math.round(zoom * 100)}%</span>`
- Verify: `grep -c 'reader-chapter\|reader-zoom-value' frontend/src/components/PdfReader.tsx` prints `2`, and
  `npm --prefix frontend run typecheck` exits 0.

### Task 3.2 — Styles for phase 3

- Goal: the chapter label truncates; at ≤ 760 px the header drops its divider (the BK logo stays: the
  brand test requires it) and keeps its
  actions on one scrollable row, the model button shows only the model name, and the reader toolbar
  keeps one row by hiding the chapter label, its divider and the zoom percentage (the − and + buttons
  stay). Measured on the current build with this CSS injected: the first PDF page moves from y = 333
  to y = 252 at 375 × 812, with no horizontal overflow.
- Target file: `frontend/src/styles.css`. Append at the very end:

```css

/* UI declutter, phase 3 */
.reader-chapter { max-width: 18rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
@media (max-width: 760px) {
  .header-divider { display: none; }
  .workspace-actions { flex-wrap: nowrap; overflow-x: auto; gap: .35rem; }
  .workspace-actions > * { flex: none; }
  .workspace-actions .button-subtle, .workspace-actions .button-secondary { white-space: nowrap; font-size: .82rem; padding: .25rem .5rem; }
  .model-trigger-caption { display: none; }
  .reader-toolbar { flex-wrap: nowrap; }
  .reader-chapter, .reader-divider, .reader-zoom-value { display: none; }
}
```

- Verify: `tail -1 frontend/src/styles.css` prints `}`, and
  `grep -c 'UI declutter, phase 3' frontend/src/styles.css` prints `1`.

### Task 3.3 — Tests and decision log

- Step 1. Run `cat plans/ui-declutter/snippets/ui-declutter.spec.phase3.ts.txt >> frontend/tests/ui-declutter.spec.ts`.
- Step 2. Run `cat plans/ui-declutter/snippets/decisions-rows.md.txt >> plans/book-study-mvp/decisions.md`.
- Verify: `grep -c '^test("' frontend/tests/ui-declutter.spec.ts` prints `10`, and
  `tail -1 plans/book-study-mvp/decisions.md` starts with `| Keep provider status, engine effort levels and prices`.

### Task 3.4 — Final gate (whole plan)

Run in order, browser commands outside the sandbox (plan rule 5):

1. `npm --prefix frontend run typecheck` — exits 0.
2. `npm --prefix frontend run build` — output contains `built in`.
3. `cd frontend && node_modules/.bin/playwright test tests/ui-declutter.spec.ts --project=study-flows --no-deps` — output contains `10 passed` and does not contain `failed`.
4. `npm --prefix frontend run test:e2e` — output contains `33 passed` and `1 skipped` and does not contain `failed`.
5. `python3 scripts/webkit-smoke.py` — last line is `WebKit smoke passed`.
6. `git status --short` — lists only: the files named in the three phase tables, the new
   `frontend/tests/ui-declutter.spec.ts`, this plan folder `plans/ui-declutter/` (untracked until Claude
   commits it), and the four pre-existing entries of another task
   (`docs/video-script-hybrid-answering.md`, `docs/video-script-ja.md`, `plans/japanese-video/`,
   `video-japanese/`). Any other path is a failed check.

Report the last line of each output and the `git status --short` list. Do not commit.
