# Phase 1: Fix the reported bugs and the two found while planning

Status: done 2026-10-21, applied to `main` (gate in [plan progress](plan.md#progress-2026-10-21)) · Depends on: nothing · Effort: about 2 hours

> Tóm tắt (VI): Sửa năm lỗi trong báo cáo QA (mục 1–5) và hai lỗi tìm thấy khi lập kế hoạch (mục 10–11).
> Tên sách dài đọc được đủ; thông báo sách trùng nêu tên sách đã có; input chọn tệp ra khỏi cây trợ năng;
> hộp thêm sách bỏ thanh trượt trùng với ô số và vừa cửa sổ 1440 × 900; ô trang gõ được số nhiều chữ số;
> thumbnail trong hai hộp chọn trang không còn làm hộp thoại dự phòng chớp lên và lấy focus;
> thanh tab học ở điện thoại xuống hai hàng thay vì cuộn ngang.

## Goal

Each of the report's items 1–5 and 10–11 has a fix and a test that would fail without it. The page-review
field in both page dialogs accepts a typed page number of any length, and moving the thumbnail window keeps
one dialog and keeps focus where it was.

## How to apply an edit in this plan

- A **Find** is one line of text in backticks. It must occur exactly once in the named file; a count other
  than 1 is a failed Verify step.
- **Replace with** a code block means: replace exactly the Find text with the block's content. The block's
  first line starts at column 0 because it replaces text that begins after the line's own indentation; keep
  the indentation of every later line exactly as written.
- An **apply-block** step runs `python3 plans/ui-fixes/snippets/apply-block.py`. It replaces whole lines, from
  the only line containing the start text up to (not including) the first later line containing the end text,
  with the snippet file. It writes nothing and exits non-zero when either text is missing.
- **Delete the line** means remove that whole line, including its leading spaces and line break.

## Files

| File | Action |
|---|---|
| `frontend/src/components/Library.tsx` | modify: library heading class and tooltip |
| `frontend/src/components/Workspace.tsx` | modify: reader header tooltip |
| `backend/app/api_books.py` | modify: prepare returns `existing_title` |
| `backend/tests/test_api.py` | modify: three lines in the duplicate test |
| `frontend/src/types.ts` | modify: `PreparedBook.existing_title` |
| `frontend/src/components/AddBookDialog.tsx` | modify: pass the title on; remove sliders; new review header; delete the bottom note; thumbnails stop suspending |
| `frontend/src/App.tsx` | modify: notice names the book; file input hidden from assistive technology |
| `frontend/src/components/PageWindowPager.tsx` | create from `snippets/PageWindowPager.tsx.txt` |
| `frontend/src/components/EditPagesDialog.tsx` | modify: remove sliders; new review header; delete the bottom note; thumbnails stop suspending |
| `frontend/src/locale.ts` | modify: three English entries |
| `frontend/src/styles.css` | modify: delete the `.range-pair` rules; append one block |
| `frontend/tests/ui-fixes.spec.ts` | create from `snippets/ui-fixes.spec.phase1.ts.txt` |
| `frontend/tests/zz-accessibility.spec.ts` | modify: two tab-row assertions now expect the row to fit |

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

### Task 1.1 — Long book titles stay readable (report item 1)

- Goal: the library shows a long title on up to three lines and wraps names without spaces; both the library
  heading and the reader header carry the full title as a tooltip.
- Step 1. In `frontend/src/components/Library.tsx`, Find
  `<h2 className="truncate font-medium text-ink">{book.title}</h2>` and Replace with
  `<h2 className="book-title font-medium text-ink" title={book.title}>{book.title}</h2>`
- Step 2. In `frontend/src/components/Workspace.tsx`, Find
  `<h1 className="truncate font-semibold text-ink" ref={titleRef} tabIndex={-1}>` and Replace with
  `<h1 className="truncate font-semibold text-ink" ref={titleRef} tabIndex={-1} title={activeBook?.title}>`
- The `.book-title` style is added in Task 1.5.
- Verify: `grep -c 'className="book-title' frontend/src/components/Library.tsx` prints `1`, and
  `grep -c 'title={activeBook?.title}' frontend/src/components/Workspace.tsx` prints `1`.

### Task 1.2 — The duplicate-PDF notice names the book that opens (report item 2)

- Goal: when the chosen PDF has the same bytes as a stored book, the app keeps opening that book (unchanged
  behaviour) and the notice says which title it is stored under.
- Step 1. In `backend/app/api_books.py`, Find `book_id = file_sha256(destination)` and Replace with:

```python
book_id = file_sha256(destination)
        existing = db.get_book(book_id)
```

- Step 2. In `backend/app/api_books.py`, Find
  `"token": token, "existing_book_id": book_id if db.get_book(book_id) else None,` and Replace with:

```python
"token": token, "existing_book_id": book_id if existing else None,
            "existing_title": str(existing["title"]) if existing else None,
```

- Step 3. In `backend/tests/test_api.py`, Find `assert prepared["existing_book_id"] is None` and Replace with:

```python
assert prepared["existing_book_id"] is None
        assert prepared["existing_title"] is None
```

- Step 4. In `backend/tests/test_api.py`, Find `duplicate_prepared = _upload(client, pdf)` and Replace with
  `duplicate_prepared = _upload(client, pdf, "renamed-copy.pdf")`
- Step 5. In `backend/tests/test_api.py`, Find `assert duplicate_prepared["existing_book_id"] == book_id` and
  Replace with:

```python
assert duplicate_prepared["existing_book_id"] == book_id
        assert duplicate_prepared["existing_title"] == "test-book"
```

- Step 6. In `frontend/src/types.ts`, Find `existing_book_id?: string | null;` and Replace with:

```ts
existing_book_id?: string | null;
  existing_title?: string | null;
```

- Step 7. In `frontend/src/components/AddBookDialog.tsx`, Find `onExisting: (id: string) => void;` and Replace
  with `onExisting: (id: string, title?: string | null) => void;`
- Step 8. In `frontend/src/components/AddBookDialog.tsx`, Find `onExisting(result.existing_book_id);` and Replace
  with `onExisting(result.existing_book_id, result.existing_title);`
- Step 9. In `frontend/src/App.tsx`, Find `const onExisting = useCallback((id: string) => {` and Replace with
  `const onExisting = useCallback((id: string, title?: string | null) => {`
- Step 10. In `frontend/src/App.tsx`, Find `notify(t("Sách này đã có trong thư viện; mở lại lịch sử cũ."));` and
  Replace with:

```tsx
notify(title
      ? t("Sách này đã có trong thư viện với tên ") + "“" + title + "”" + t("; đã mở lại sách đó.")
      : t("Sách này đã có trong thư viện; mở lại lịch sử cũ."));
```

- Verify: `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests/test_api.py -k duplicate` prints
  `1 passed` and no `failed`. (The English entries and the typecheck come in Task 1.5.)

### Task 1.3 — The hidden file input leaves the accessibility tree (report item 3)

- Goal: axe no longer reports `region` for the file input. Measured on the current build: with
  `aria-hidden="true"` the `region` violation is gone, axe reports no `aria-hidden-focus` problem (the input
  keeps `tabIndex={-1}`), and the "Thêm PDF" button still opens the file chooser.
- Step 1. In `frontend/src/App.tsx`, Find `tabIndex={-1} aria-label={t("Chọn PDF")}` and Replace with
  `tabIndex={-1} aria-hidden="true"`
- Verify: `grep -c 'aria-hidden="true"' frontend/src/App.tsx` prints `2` (the drop overlay already has one).

### Task 1.4 — One page-range control and a page field that accepts typing (report items 4, 10, 11, part of 9)

- Goal: both page dialogs lose the range sliders that repeat the "Từ trang"/"Đến trang" fields; the
  "Xem quanh trang" field moves into the Trước/Sau row and applies on Enter or when it loses focus; the hint
  about grey pages moves under the section heading and drops the sentence the dialog description already
  says. Measured with this layout injected into the current build: the add-book dialog body no longer
  overflows at 1440 × 900 (was 30 px), and at 1280 × 800 the overflow falls from 120 px to about 21 px,
  which is bottom padding, not text. Why the field changes: today it snaps to the window start on every
  keystroke, so typing "30" on the 300-page fixture leaves the field at 1 (checked in the browser).
- Why the thumbnails get `suspense={false}` (found in the dry run): react-pdf 11 suspends by default, so
  every move of the thumbnail window suspends up to the `Suspense` around the dialog in `App.tsx`. On the
  current build, pressing "Sau" briefly mounts the fallback dialog ("Đang kiểm tra tệp…"), which moves focus
  to its "Đóng" button; with the new field, the same Enter press then lands on that "Đóng" and closes the
  dialog. The reader already sets `suspense={false}` for the same engine (commit `d031d5d`); the thumbnail
  documents keep their own `loading` placeholders. Checked in the dry run: after the change, "Sau" and Enter
  keep one dialog and keep focus where it was.
- Step 1. Run `cp plans/ui-fixes/snippets/PageWindowPager.tsx.txt frontend/src/components/PageWindowPager.tsx`.
- Step 2. In `frontend/src/components/AddBookDialog.tsx`, Find `import DialogShell from "./DialogShell";` and
  Replace with:

```tsx
import DialogShell from "./DialogShell";
import PageWindowPager from "./PageWindowPager";
```

- Step 3. apply-block:
  `python3 plans/ui-fixes/snippets/apply-block.py frontend/src/components/AddBookDialog.tsx plans/ui-fixes/snippets/add-book-review-header.tsx.txt --start-contains '<div className="range-pair" aria-label=' --end-contains '<Document file={file} className="thumbnail-strip"'`
- Step 4. In `frontend/src/components/AddBookDialog.tsx`, Delete the line
  `<p className="text-sm text-muted">{t('Trang xám sẽ không vào AI. Nhấp lại để giữ. Không có trang nào bị xóa khỏi PDF.')}</p>`
- Step 5. In `frontend/src/components/AddBookDialog.tsx`, Find `<Document file={file} className="thumbnail-strip"`
  and Replace with `<Document file={file} className="thumbnail-strip" suspense={false}`
- Step 6. In `frontend/src/components/EditPagesDialog.tsx`, Find `import DialogShell from "./DialogShell";` and
  Replace with:

```tsx
import DialogShell from "./DialogShell";
import PageWindowPager from "./PageWindowPager";
```

- Step 7. apply-block:
  `python3 plans/ui-fixes/snippets/apply-block.py frontend/src/components/EditPagesDialog.tsx plans/ui-fixes/snippets/edit-pages-review-header.tsx.txt --start-contains '<div className="range-pair">' --end-contains '<Document file={"/api/books/"'`
- Step 8. In `frontend/src/components/EditPagesDialog.tsx`, Delete the line
  `<p className="text-sm text-muted">{t("Trang xám không vào AI. Nhấp để đổi; PDF gốc không bị sửa.")}</p>`
- Step 9. In `frontend/src/components/EditPagesDialog.tsx`, Find
  `<Document file={"/api/books/" + encodeURIComponent(book.id) + "/pdf"} className="thumbnail-strip"` and Replace with
  `<Document file={"/api/books/" + encodeURIComponent(book.id) + "/pdf"} className="thumbnail-strip" suspense={false}`
- Step 10. In `frontend/src/styles.css`, Delete the five lines that start with `.range-pair` (they are
  consecutive, directly after the `.range-fields` rules).
- Verify, all of:
  - `grep -c 'thumbnail-strip" suspense={false}' frontend/src/components/AddBookDialog.tsx frontend/src/components/EditPagesDialog.tsx`
    prints `1` for each file;
  - `grep -c 'range-pair\|type="range"\|jump-page' frontend/src/components/AddBookDialog.tsx frontend/src/components/EditPagesDialog.tsx`
    prints `0` for each file, and `grep -c 'range-pair' frontend/src/styles.css` prints `0` (the two global
    `input[type="range"]` rules near the top of `styles.css` stay);
  - `grep -c '<PageWindowPager ' frontend/src/components/AddBookDialog.tsx frontend/src/components/EditPagesDialog.tsx`
    prints `1` for each file;
  - `grep -c 'Trang xám không vào AI. Nhấp để đổi.")' frontend/src/components/AddBookDialog.tsx frontend/src/components/EditPagesDialog.tsx`
    prints `1` for each file.

### Task 1.5 — Styles and English text for phase 1 (report items 1 and 5)

- Goal: the `.book-title` clamp; the study tabs wrap onto a second row whenever the study pane is too narrow
  for one row (a phone, or a study pane dragged narrow on a desktop), and at ≤ 480 px they form a 3 × 2 grid.
  A wide pane keeps one row, as today. Measured with this CSS injected: at 375 px all six tabs fit (two rows,
  89 px; was one 55 px row that scrolled 124 px sideways); at 600 and 760 px they stay one 45 px row; a
  90-character title without spaces shows in full on three lines at 375 px.
- Step 1. In `frontend/src/locale.ts`, Find `"Book Keeper": "Book Keeper",` and Replace with:

```ts
"Book Keeper": "Book Keeper",
  "Sách này đã có trong thư viện với tên ": "This book is already in your library as ",
  "; đã mở lại sách đó.": "; opening it.",
  "Trang xám không vào AI. Nhấp để đổi.": "Gray pages are excluded from AI. Click to change.",
```

- Step 2. Append at the very end of `frontend/src/styles.css`:

```css

/* UI fixes, phase 1 */
.book-title { display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; overflow-wrap: anywhere; }
.tab-list { flex-wrap: wrap; overflow-x: visible; }
.tab-list button { flex: 1 1 auto; }
@media (max-width: 760px) {
  .tab-list button { min-height: 44px; }
}
@media (max-width: 480px) {
  .tab-list { display: grid; grid-template-columns: repeat(3, 1fr); }
}
```

- Verify: `npm --prefix frontend run typecheck` exits 0, `tail -1 frontend/src/styles.css` prints `}`, and
  `grep -c 'UI fixes, phase 1' frontend/src/styles.css` prints `1`.

### Task 1.6 — Tests for phase 1

- Step 1. Run `cp plans/ui-fixes/snippets/ui-fixes.spec.phase1.ts.txt frontend/tests/ui-fixes.spec.ts`.
- Step 2. `frontend/tests/zz-accessibility.spec.ts` asserts, at 375 px and again with the study pane dragged
  narrow at 1100 px, that the tab row scrolls sideways. That was the old design; this plan replaces it with a
  row that wraps, so both assertions now check that the row fits. Find the line below, which occurs **exactly
  twice** in that file (a count other than 2 is a failed check), and replace **both** occurrences:
  Find `expect(await page.locator(".tab-list").evaluate((element) => element.scrollWidth > element.clientWidth)).toBeTruthy();`
  Replace with `expect(await page.locator(".tab-list").evaluate((element) => element.scrollWidth <= element.clientWidth)).toBeTruthy();`
  (found by the dry run: without this edit the four `accessible study views` runs fail on line 153.)
- Verify: `grep -c '^test("' frontend/tests/ui-fixes.spec.ts` prints `6`, and
  `grep -c 'element.scrollWidth <= element.clientWidth)).toBeTruthy();' frontend/tests/zz-accessibility.spec.ts` prints `2`.

### Task 1.7 — Phase 1 gate

Run in order. Browser commands run outside the sandbox (plan rule 5).

1. `npm --prefix frontend run typecheck` — exits 0.
2. `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` — output contains `316 passed` and no `failed`.
3. `npm --prefix frontend run build` — output contains `built in`.
4. `cd frontend && node_modules/.bin/playwright test tests/ui-fixes.spec.ts --project=study-flows --no-deps` —
   output contains `6 passed` and does not contain `failed`.
5. `npm --prefix frontend run test:e2e` — output contains `39 passed` and `1 skipped` and does not contain `failed`.
6. `python3 scripts/webkit-smoke.py` — last line is `WebKit smoke passed`.

Report the last line of each output. Do not start phase 2 until all six pass.
