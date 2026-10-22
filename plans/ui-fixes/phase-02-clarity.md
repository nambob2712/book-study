# Phase 2: Say why, in words, where a touch screen has no tooltip

Status: done 2026-10-21, applied to `main` (gate in [plan progress](plan.md#progress-2026-10-21)) · Depends on: [phase 1](phase-01-bugs.md) · Effort: about 1 hour

> Tóm tắt (VI): Ba điểm khó hiểu trong báo cáo (mục 6–8), sửa bằng cách thay chữ hoặc ẩn nút không dùng được,
> không thêm khối mới. Dấu "?" thành chữ "(chưa chắc)" đặt cạnh số trang in; nút "Tóm tắt chương này" chỉ hiện
> khi trang đang mở thuộc một chương; danh sách luyện trống còn một câu nói cách có mục.

## Goal

Nothing in the reader or study panel depends on hover to be understood, and the empty practice list tells a
new reader what to do.

## How to apply an edit in this plan

Same rules as [phase 1](phase-01-bugs.md#how-to-apply-an-edit-in-this-plan).

## Files

| File | Action |
|---|---|
| `frontend/src/components/PdfReader.tsx` | modify: reader page label (apply-block) |
| `frontend/src/components/ChatView.tsx` | modify: hide the chapter-summary question outside chapters |
| `frontend/src/components/PracticeView.tsx` | modify: one empty state |
| `frontend/src/locale.ts` | modify: two English entries |
| `frontend/src/styles.css` | modify: one rule |
| `frontend/tests/ui-declutter.spec.ts` | modify: one test's title and one added assertion |
| `frontend/tests/ui-fixes.spec.ts` | modify: append two tests |
| `plans/book-study-mvp/decisions.md` | modify: append five rows |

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

### Task 2.1 — Uncertain printed page number in words (report item 6)

- Goal: the reader line reads `Trang in 1 (chưa chắc) · PDF 1` instead of `Trang in 1 · PDF 1 ?`. The
  qualifier sits next to the printed number it qualifies; the PDF number is always exact. A page with no
  printed number shows no line, as before.
- Step 1. apply-block:
  `python3 plans/ui-fixes/snippets/apply-block.py frontend/src/components/PdfReader.tsx plans/ui-fixes/snippets/reader-label.tsx.txt --start-contains '{(label && label !== String(page)) || labelUncertain' --end-contains '<div className="reader-stage"'`
- Step 2. In `frontend/src/styles.css`, Find `.label-uncertain { cursor: help; font-weight: 600; }` and Replace
  with `.label-uncertain { cursor: help; }`
- Step 3. In `frontend/tests/ui-declutter.spec.ts`, Find
  `test("the reader marks an uncertain printed page number with a question mark", async ({ page, request }) => {`
  and Replace with
  `test("the reader marks an uncertain printed page number in words next to that number", async ({ page, request }) => {`
- Step 4. In `frontend/tests/ui-declutter.spec.ts`, Find
  `await expect(line).not.toContainText("Nhãn trang in chưa chắc");` and Replace with:

```ts
await expect(line).not.toContainText("Nhãn trang in chưa chắc");
  await expect(line).toContainText("Trang in 1 (chưa chắc) · PDF 1");
```

- Verify: `grep -c '(chưa chắc)' frontend/src/components/PdfReader.tsx` prints `1`,
  `grep -c ' ?<span' frontend/src/components/PdfReader.tsx` prints `0`, and
  `grep -c 'labelUncertain' frontend/src/components/PdfReader.tsx` still prints `5`.

### Task 2.2 — The chapter-summary question appears only inside a chapter (report item 7)

- Goal: on a page that belongs to no chapter (cover, contents), "Tóm tắt chương này" is not shown at all,
  instead of a greyed button whose reason exists only as a tooltip. While the study map is still loading
  (no chapters yet) the button keeps today's disabled state and the existing processing note.
- Step 1. In `frontend/src/components/ChatView.tsx`, Find `const canSummarize = Boolean(chapter?.summary);` and
  Replace with:

```tsx
const canSummarize = Boolean(chapter?.summary);
  const pageOutsideChapters = study.chapters.length > 0 && !chapter;
```

- Step 2. In `frontend/src/components/ChatView.tsx`, Find
  `<button disabled={!ready || sending || !canSummarize || !mapLanguageMatches}` and Replace with
  `{pageOutsideChapters ? null : <button disabled={!ready || sending || !canSummarize || !mapLanguageMatches}`
- Step 3. In `frontend/src/components/ChatView.tsx`, Find `{t('Tóm tắt chương này')}</button>` and Replace with
  `{t('Tóm tắt chương này')}</button>}`
- Verify: `grep -c 'pageOutsideChapters' frontend/src/components/ChatView.tsx` prints `2`, and
  `npm --prefix frontend run typecheck` exits 0.

### Task 2.3 — One empty state for an empty practice list (report item 8)

- Goal: when nothing is waiting, the practice tab shows one sentence that says where items come from, instead
  of two empty groups that each say "Chưa có mục nào". When either group has items, the view is unchanged.
- Step 1. In `frontend/src/components/PracticeView.tsx`, Find `{practice ? <>` and Replace with:

```tsx
{practice && !practice.not_solid.length && !practice.due.length && !practice.suppressed.length
      ? <p className="practice-empty" role="status">{t("Chưa có mục nào. Làm Kiểm tra mức hiểu ở tab Chương; câu chưa vững sẽ hiện ở đây.")}</p> : null}
    {practice && (practice.not_solid.length || practice.due.length || practice.suppressed.length) ? <>
```

- Step 2. In `frontend/src/locale.ts`, Find `"Book Keeper": "Book Keeper",` and Replace with:

```ts
"Book Keeper": "Book Keeper",
  " (chưa chắc)": " (uncertain)",
  "Chưa có mục nào. Làm Kiểm tra mức hiểu ở tab Chương; câu chưa vững sẽ hiện ở đây.": "Nothing to practise yet. Use Check understanding in the Chapter tab; answers that are not solid yet appear here.",
```

- Verify: `grep -c 'Làm Kiểm tra mức hiểu ở tab Chương' frontend/src/components/PracticeView.tsx frontend/src/locale.ts`
  prints `1` for each file, and `npm --prefix frontend run typecheck` exits 0.

### Task 2.4 — Tests and decision log

- Step 1. Run `cat plans/ui-fixes/snippets/ui-fixes.spec.phase2.ts.txt >> frontend/tests/ui-fixes.spec.ts`.
- Step 2. Run `cat plans/ui-fixes/snippets/decisions-rows.md.txt >> plans/book-study-mvp/decisions.md`.
- Verify: `grep -c '^test("' frontend/tests/ui-fixes.spec.ts` prints `8`, and
  `tail -1 plans/book-study-mvp/decisions.md` starts with `| Offer "Tóm tắt chương này" only on a page inside a chapter`.

### Task 2.5 — Final gate (whole plan)

Run in order, browser commands outside the sandbox (plan rule 5):

1. `npm --prefix frontend run typecheck` — exits 0.
2. `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` — output contains `316 passed` and no `failed`.
3. `npm --prefix frontend run build` — output contains `built in`.
4. `cd frontend && node_modules/.bin/playwright test tests/ui-fixes.spec.ts tests/ui-declutter.spec.ts --project=study-flows --no-deps` —
   output contains `18 passed` and does not contain `failed`.
5. `npm --prefix frontend run test:e2e` — output contains `41 passed` and `1 skipped` and does not contain `failed`.
6. `python3 scripts/webkit-smoke.py` — last line is `WebKit smoke passed`.
7. `git status --short` — lists only: the files named in the two phase tables, the new
   `frontend/src/components/PageWindowPager.tsx` and `frontend/tests/ui-fixes.spec.ts`, this plan folder
   `plans/ui-fixes/`, the uncommitted work that was already there before phase 1 (the files changed by
   [`plans/ui-declutter`](../ui-declutter/plan.md), that folder itself, `frontend/tests/ui-declutter.spec.ts` and
   `plans/reports/`), and the four entries of another task (`docs/video-script-hybrid-answering.md`,
   `docs/video-script-ja.md`, `plans/japanese-video/`, `video-japanese/`). Any other path is a failed check.

Report the last line of each output and the `git status --short` list. Do not commit.
